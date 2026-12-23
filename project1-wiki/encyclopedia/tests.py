"""Tests for the encyclopedia app.

Entry content lives on disk, so these tests never touch the real ``entries/``
directory.  :class:`EntriesFixtureMixin` redirects
``encyclopedia.util.ENTRIES_DIR`` at a throwaway directory for the duration of
each test and restores it afterwards, which keeps the repository's sample
entries pristine no matter what a test writes.
"""

import re
import shutil
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from django.test import TestCase
from django.urls import NoReverseMatch, resolve, reverse
from django.urls.exceptions import Resolver404

from . import util


class EntriesFixtureMixin:
    """Point ``util.ENTRIES_DIR`` at a temporary directory for one test."""

    #: Files pre-created in the fake entries directory before each test.
    entries = {"Python.md": "# Python\n\nA *snake* of a language.\n"}

    def setUp(self):
        super().setUp()
        self._sandbox = Path(tempfile.mkdtemp(prefix="wiki-test-"))
        self._entries_dir = self._sandbox / "entries"
        self._entries_dir.mkdir()
        # Any write that escapes entries/ lands here instead of in the repo.
        self._outside = self._sandbox / "outside"
        self._outside.mkdir()

        for name, body in self.entries.items():
            (self._entries_dir / name).write_text(body, encoding="utf-8")

        patcher = patch.object(util, "ENTRIES_DIR", self._entries_dir)
        patcher.start()
        self.addCleanup(patcher.stop)
        # Re-assert the patch after Django's own cleanup hooks have run.
        self.addCleanup(shutil.rmtree, self._sandbox, ignore_errors=True)

    def outside_files(self):
        """Every file in the sandbox that is NOT inside the entries directory."""
        found = set()
        for path in self._sandbox.rglob("*"):
            if path.is_file() and self._entries_dir not in path.parents:
                found.add(path.resolve())
        return found


# --------------------------------------------------------------------- util


class SafeFilenameTests(TestCase):
    """The sanitiser must never return anything containing a path separator."""

    def test_strips_directory_components(self):
        self.assertEqual(util.safe_filename("../../secret"), "secret.md")
        self.assertEqual(util.safe_filename("../a/b"), "b.md")
        self.assertEqual(util.safe_filename("..\\..\\windows"), "windows.md")
        self.assertEqual(util.safe_filename("/etc/passwd"), "passwd.md")

    def test_keeps_ordinary_titles_intact(self):
        self.assertEqual(util.safe_filename("Alan Turing"), "Alan Turing.md")
        self.assertEqual(util.safe_filename("C++"), "C++.md")
        self.assertEqual(util.safe_filename("C#"), "C#.md")
        self.assertEqual(util.safe_filename("Python"), "Python.md")

    def test_replaces_unsafe_characters(self):
        self.assertEqual(util.safe_filename("a:b*c?"), "a-b-c.md")
        self.assertEqual(util.safe_filename("a|b<c>d"), "a-b-c-d.md")

    def test_does_not_double_the_extension(self):
        self.assertEqual(util.safe_filename("Python.md"), "Python.md")

    def test_rejects_titles_with_nothing_usable(self):
        for bad in ("", "   ", "/", "..", "...", None, "///", "??", ".md"):
            with self.subTest(title=bad):
                with self.assertRaises(util.InvalidTitle):
                    util.safe_filename(bad)

    def test_never_returns_a_separator(self):
        for candidate in ("../../secret", "a/b/c", "..\\..\\x", "/etc/passwd", "a//b"):
            with self.subTest(title=candidate):
                name = util.safe_filename(candidate)
                self.assertNotIn("/", name)
                self.assertNotIn("\\", name)


class EntryPathSafetyTests(TestCase):
    """``entry_path`` must refuse titles that try to leave ``entries/``."""

    def setUp(self):
        self.patcher = patch.object(util, "ENTRIES_DIR", Path(tempfile.mkdtemp()))
        self.patcher.start()
        self.addCleanup(self.patcher.stop)

    def test_rejects_traversal_titles(self):
        for bad in ("../../secret", "..\\..\\secret", "a/b", "..", ".", "/etc/passwd"):
            with self.subTest(title=bad):
                with self.assertRaises(util.InvalidTitle):
                    util.entry_path(bad)

    def test_accepts_normal_titles(self):
        path = util.entry_path("Alan Turing")
        self.assertEqual(path.parent, util.ENTRIES_DIR.resolve())
        self.assertEqual(path.name, "Alan Turing.md")

    def test_save_and_read_round_trip(self):
        util.save_entry("Round Trip", "# Hello\n")
        self.assertEqual(util.get_entry("Round Trip"), "# Hello\n")
        self.assertEqual(util.list_entries(), ["Round Trip"])


# -------------------------------------------------------------------- views


class EntryPageTests(EntriesFixtureMixin, TestCase):
    def test_existing_entry_renders_its_content(self):
        response = self.client.get(reverse("encyclopedia:entry", args=["Python"]))
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "<h1>Python</h1>")
        # Markdown was converted, not echoed back verbatim.
        self.assertContains(response, "<em>snake</em>")
        self.assertNotIn("<em>snake</em>".replace("<em>", "*"), response.content.decode())

    def test_page_title_includes_the_entry_name(self):
        response = self.client.get(reverse("encyclopedia:entry", args=["Python"]))
        self.assertContains(response, "<title>Python")

    def test_missing_entry_returns_404(self):
        response = self.client.get(reverse("encyclopedia:entry", args=["Nope"]))
        self.assertEqual(response.status_code, 404)
        self.assertContains(response, "Page not found", status_code=404)

    def test_entry_lookup_is_case_insensitive(self):
        response = self.client.get("/wiki/python")
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "<h1>Python</h1>")

    def test_edit_link_is_reachable_from_the_entry_page(self):
        response = self.client.get(reverse("encyclopedia:entry", args=["Python"]))
        self.assertContains(response, reverse("encyclopedia:edit", args=["Python"]))


class IndexTests(EntriesFixtureMixin, TestCase):
    entries = {"Python.md": "# Python\n", "Django.md": "# Django\n", "HTML.md": "# HTML\n"}

    def test_index_lists_every_entry_as_a_link(self):
        response = self.client.get(reverse("encyclopedia:index"))
        self.assertEqual(response.status_code, 200)
        for name in ("Python", "Django", "HTML"):
            with self.subTest(entry=name):
                self.assertContains(response, reverse("encyclopedia:entry", args=[name]))
                self.assertContains(response, f">{name}<")

    def test_index_lists_entries_alphabetically(self):
        response = self.client.get(reverse("encyclopedia:index"))
        self.assertEqual(response.context["entries"], ["Django", "HTML", "Python"])

    def test_root_redirects_to_the_index(self):
        response = self.client.get("/")
        self.assertEqual(response.status_code, 302)
        self.assertEqual(response["Location"], reverse("encyclopedia:index"))


class SearchTests(EntriesFixtureMixin, TestCase):
    entries = {"Python.md": "# Python\n", "Pythonish.md": "# Pythonish\n", "Django.md": "# Django\n"}

    def test_empty_query_shows_search_page(self):
        response = self.client.get(reverse("encyclopedia:search"))
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "Search results")

    def test_exact_match_redirects_to_the_entry(self):
        response = self.client.get(reverse("encyclopedia:search"), {"q": "Python"})
        self.assertEqual(response.status_code, 302)
        self.assertEqual(response["Location"], reverse("encyclopedia:entry", args=["Python"]))

    def test_exact_match_via_post_redirects_too(self):
        response = self.client.post(reverse("encyclopedia:search"), {"q": "Django"})
        self.assertEqual(response.status_code, 302)
        self.assertEqual(response["Location"], reverse("encyclopedia:entry", args=["Django"]))

    def test_exact_match_ignores_case(self):
        response = self.client.get(reverse("encyclopedia:search"), {"q": "python"})
        self.assertEqual(response.status_code, 302)
        self.assertEqual(response["Location"], reverse("encyclopedia:entry", args=["Python"]))

    def test_substring_query_lists_only_matching_entries(self):
        # The sidebar lists every entry on every page, so assert against the
        # view's context rather than the whole document.
        response = self.client.get(reverse("encyclopedia:search"), {"q": "ytho"})
        self.assertEqual(response.status_code, 200)
        self.assertEqual(sorted(response.context["entries"]), ["Python", "Pythonish"])

    def test_substring_matches_are_rendered_as_links(self):
        response = self.client.get(reverse("encyclopedia:search"), {"q": "ytho"})
        html = response.content.decode()
        results = html.split('class="entry-list"', 1)[1].split("</ul>", 1)[0]
        self.assertIn(reverse("encyclopedia:entry", args=["Python"]), results)
        self.assertIn(reverse("encyclopedia:entry", args=["Pythonish"]), results)
        self.assertNotIn(reverse("encyclopedia:entry", args=["Django"]), results)

    def test_query_with_no_matches_says_so(self):
        response = self.client.get(reverse("encyclopedia:search"), {"q": "zzzz"})
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.context["entries"], [])
        self.assertContains(response, "No encyclopedia entries contain")

    def test_search_is_case_insensitive(self):
        response = self.client.get(reverse("encyclopedia:search"), {"q": "PYTHO"})
        self.assertEqual(sorted(response.context["entries"]), ["Python", "Pythonish"])


class NewPageTests(EntriesFixtureMixin, TestCase):
    def test_get_renders_the_form(self):
        response = self.client.get(reverse("encyclopedia:new"))
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "<textarea")
        self.assertContains(response, 'name="title"')

    def test_post_creates_the_entry_and_shows_it(self):
        response = self.client.post(
            reverse("encyclopedia:new"),
            {"title": "Bletchley Park", "content": "# Bletchley Park\n\nHome of **the Bombe**.\n"},
        )
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "<h1>Bletchley Park</h1>")
        self.assertTrue((self._entries_dir / "Bletchley Park.md").is_file())
        self.assertEqual(
            util.get_entry("Bletchley Park"),
            "# Bletchley Park\n\nHome of **the Bombe**.\n",
        )

    def test_duplicate_title_is_rejected(self):
        response = self.client.post(
            reverse("encyclopedia:new"),
            {"title": "Python", "content": "# Overwritten\n"},
        )
        self.assertEqual(response.status_code, 400)
        self.assertContains(response, "already exists", status_code=400)
        # The original entry is untouched.
        self.assertEqual(util.get_entry("Python"), "# Python\n\nA *snake* of a language.\n")

    def test_duplicate_title_is_rejected_case_insensitively(self):
        response = self.client.post(
            reverse("encyclopedia:new"),
            {"title": "python", "content": "# Nope\n"},
        )
        self.assertEqual(response.status_code, 400)
        self.assertContains(response, "already exists", status_code=400)

    def test_blank_title_is_rejected(self):
        response = self.client.post(reverse("encyclopedia:new"), {"title": "   ", "content": "x"})
        self.assertEqual(response.status_code, 400)
        self.assertContains(response, "Please provide a title", status_code=400)
        self.assertEqual(util.list_entries(), ["Python"])

    def test_new_entry_appears_on_the_index(self):
        self.client.post(reverse("encyclopedia:new"), {"title": "Lambda", "content": "# Lambda\n"})
        response = self.client.get(reverse("encyclopedia:index"))
        self.assertContains(response, reverse("encyclopedia:entry", args=["Lambda"]))


class EditPageTests(EntriesFixtureMixin, TestCase):
    def test_textarea_is_prepopulated_with_existing_markdown(self):
        response = self.client.get(reverse("encyclopedia:edit", args=["Python"]))
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "A *snake* of a language.")

    def test_saving_updates_the_entry_and_redirects_to_it(self):
        response = self.client.post(
            reverse("encyclopedia:edit", args=["Python"]),
            {"content": "# Python\n\nNow with an edit.\n"},
        )
        self.assertEqual(response.status_code, 302)
        self.assertEqual(response["Location"], reverse("encyclopedia:entry", args=["Python"]))
        self.assertEqual(util.get_entry("Python"), "# Python\n\nNow with an edit.\n")

        follow = self.client.get(response["Location"])
        self.assertContains(follow, "Now with an edit.")

    def test_editing_a_missing_entry_returns_404(self):
        response = self.client.get(reverse("encyclopedia:edit", args=["Ghost"]))
        self.assertEqual(response.status_code, 404)

    def test_editing_does_not_create_a_second_file(self):
        self.client.post(
            reverse("encyclopedia:edit", args=["Python"]),
            {"content": "# Python\n\nEdited.\n"},
        )
        self.assertEqual(sorted(p.name for p in self._entries_dir.iterdir()), ["Python.md"])


class RandomPageTests(EntriesFixtureMixin, TestCase):
    entries = {"Python.md": "# Python\n", "Django.md": "# Django\n", "HTML.md": "# HTML\n"}
    entry_names = ("Python", "Django", "HTML")

    def test_random_redirects_to_an_existing_entry(self):
        response = self.client.get(reverse("encyclopedia:random"))
        self.assertEqual(response.status_code, 302)
        self.assertIn(
            response["Location"],
            [reverse("encyclopedia:entry", args=[name]) for name in self.entry_names],
        )
        self.assertEqual(self.client.get(response["Location"]).status_code, 200)

    def test_random_eventually_reaches_every_entry(self):
        seen = set()
        for _ in range(60):
            response = self.client.get(reverse("encyclopedia:random"))
            seen.add(response["Location"])
        self.assertEqual(
            seen,
            {reverse("encyclopedia:entry", args=[name]) for name in self.entry_names},
        )

    def test_random_with_no_entries_falls_back_to_the_index(self):
        for path in self._entries_dir.glob("*.md"):
            path.unlink()
        response = self.client.get(reverse("encyclopedia:random"))
        self.assertEqual(response.status_code, 302)
        self.assertEqual(response["Location"], reverse("encyclopedia:index"))


# ------------------------------------------------------------ path traversal


class PathTraversalTests(EntriesFixtureMixin, TestCase):
    """Titles come from the URL, so they must never escape ``entries/``."""

    def test_get_with_encoded_traversal_is_not_served(self):
        for url in (
            "/wiki/..%2F..%2Fsecret",
            "/wiki/%2e%2e%2f%2e%2e%2fsecret",
            "/wiki/..%5C..%5Csecret",
            "/wiki/....//secret",
        ):
            with self.subTest(url=url):
                response = self.client.get(url)
                self.assertIn(response.status_code, (400, 404))

    def test_encoded_traversal_cannot_read_a_file_outside_entries(self):
        secret = self._sandbox / "secret.txt"
        secret.write_text("TOP SECRET", encoding="utf-8")

        response = self.client.get("/wiki/..%2F..%2Fsecret")
        self.assertNotContains(response, "TOP SECRET", status_code=response.status_code)

        # Also try the raw helper the way a view would call it.
        self.assertIsNone(util.get_entry("../../secret"))
        self.assertIsNone(util.get_entry(secret.as_posix()))

    def test_saving_a_traversal_title_writes_inside_entries(self):
        response = self.client.post(
            reverse("encyclopedia:new"),
            {"title": "../../evil", "content": "# Evil\n"},
        )
        self.assertEqual(response.status_code, 200)

        written = sorted(p.name for p in self._entries_dir.glob("*.md"))
        # The directory part is discarded, so this lands next to the entries.
        self.assertIn("evil.md", written)
        for name in written:
            path = (self._entries_dir / name).resolve()
            self.assertEqual(path.parent, self._entries_dir.resolve())

        # Nothing was created outside entries/.
        self.assertEqual(self.outside_files(), set())
        self.assertFalse((self._sandbox / "evil.md").exists())

    def test_saving_a_traversal_title_does_not_overwrite_a_real_file(self):
        canary = self._sandbox / "canary.txt"
        canary.write_text("untouched", encoding="utf-8")

        self.client.post(
            reverse("encyclopedia:new"),
            {"title": "../../canary", "content": "# Hijacked\n"},
        )
        self.assertEqual(canary.read_text(encoding="utf-8"), "untouched")

    def test_edit_with_a_traversal_title_cannot_touch_files_outside(self):
        canary = self._sandbox / "canary.md"
        canary.write_text("# Original\n", encoding="utf-8")

        response = self.client.post(
            "/wiki/..%2F..%2Fcanary/edit",
            {"content": "# Rewritten\n"},
        )
        self.assertIn(response.status_code, (400, 404))
        self.assertEqual(canary.read_text(encoding="utf-8"), "# Original\n")
        self.assertEqual(self.outside_files(), {canary.resolve()})

    def test_save_entry_uses_only_the_basename(self):
        util.save_entry("../../escaped", "# nope\n")
        self.assertTrue((self._entries_dir / "escaped.md").is_file())
        self.assertEqual(self.outside_files(), set())

    def test_directory_references_do_not_create_stray_files(self):
        # A trailing-slash route like /wiki/../ is not an entry, and must not
        # cause a write.
        before = self.outside_files()
        self.client.get("/wiki/../")
        self.assertEqual(self.outside_files(), before)


class UrlResolutionTests(TestCase):
    """Every route the spec names must resolve, and no title may contain '/'. """

    def test_spec_routes_exist(self):
        from django.urls import get_resolver

        resolver = get_resolver()
        patterns = [str(p.pattern) for p in resolver.url_patterns]
        self.assertIn("admin/", patterns)
        self.assertIn("wiki/", patterns)

    def test_route_names_reverse(self):
        self.assertEqual(reverse("encyclopedia:index"), "/wiki/")
        self.assertEqual(reverse("encyclopedia:search"), "/wiki/search")
        self.assertEqual(reverse("encyclopedia:new"), "/wiki/new")
        self.assertEqual(reverse("encyclopedia:random"), "/wiki/random")
        self.assertEqual(reverse("encyclopedia:entry", args=["Python"]), "/wiki/Python")
        self.assertEqual(reverse("encyclopedia:edit", args=["Python"]), "/wiki/Python/edit")

    def test_entry_pattern_cannot_match_a_slash(self):
        # "/wiki/a/b" must never resolve to the entry view with title "a/b".
        with self.assertRaises(Resolver404):
            resolve("/wiki/a/b")

    def test_titles_with_spaces_reverse_and_resolve(self):
        url = reverse("encyclopedia:entry", args=["Alan Turing"])
        self.assertEqual(url, "/wiki/Alan%20Turing")
        self.assertEqual(resolve(url).url_name, "entry")

    def test_unknown_route_raises(self):
        with self.assertRaises(NoReverseMatch):
            reverse("encyclopedia:nonexistent")


class MarkdownRenderingTests(EntriesFixtureMixin, TestCase):
    entries = {
        "Features.md": (
            "# Features\n\n"
            "**bold**, *italic*, `code`\n\n"
            "- one\n- two\n\n"
            "[a link](https://example.com)\n\n"
            "| a | b |\n| --- | --- |\n| 1 | 2 |\n"
        )
    }

    def test_headings_bold_lists_and_links_become_html(self):
        response = self.client.get(reverse("encyclopedia:entry", args=["Features"]))
        html = response.content.decode()
        self.assertIn("<h1>Features</h1>", html)
        self.assertIn("<strong>bold</strong>", html)
        self.assertIn("<em>italic</em>", html)
        self.assertIn("<code>code</code>", html)
        self.assertIn("<ul>", html)
        self.assertIn('<a href="https://example.com">a link</a>', html)
        self.assertIn("<table>", html)

    def test_html_is_output_unescaped(self):
        response = self.client.get(reverse("encyclopedia:entry", args=["Features"]))
        html = response.content.decode()
        self.assertNotIn("&lt;h1&gt;", html)
        self.assertNotIn("&lt;ul&gt;", html)

    def test_raw_script_in_an_entry_is_not_emitted(self):
        (self._entries_dir / "Risky.md").write_text(
            "# Risky\n\n<script>alert('xss')</script>\n", encoding="utf-8"
        )
        response = self.client.get(reverse("encyclopedia:entry", args=["Risky"]))
        self.assertNotIn("<script>alert('xss')</script>", response.content.decode())


if __name__ == "__main__":  # pragma: no cover
    unittest.main()

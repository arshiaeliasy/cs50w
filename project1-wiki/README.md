# Wiki

A Wikipedia-style online encyclopedia built with Django, for **CS50W Project 1**.

Entries are written in [Markdown](https://help.github.com/en/github/writing-on-github/basic-writing-and-formatting-syntax)
and stored as individual `.md` files on disk. When you open an entry, the server
converts that Markdown to HTML and renders it.

---

## What it does

| Feature | Behaviour |
| --- | --- |
| **Entry page** | `/wiki/TITLE` shows the entry. A missing entry gets a friendly "Page not found" page (HTTP 404) that keeps the normal navigation. |
| **Index page** | `/wiki/` lists every entry as a link. |
| **Search** | The sidebar search box. An exact title match redirects straight to that entry; otherwise you get a results page listing every entry whose name contains the query as a substring (`ytho` finds `Python`). No matches shows a "no entries contain …" message with a link to create the page. |
| **New page** | `/wiki/new` is a form with a title field and a Markdown `textarea`. Saving writes the file and shows the new page. A duplicate title (case-insensitive) is rejected with an error. |
| **Edit page** | Every entry page has an "Edit this page" link to `/wiki/TITLE/edit`, where the `textarea` is pre-filled with the current Markdown. Saving updates the file and redirects back to the entry. |
| **Random page** | `/wiki/random` redirects to a uniformly random entry. |
| **Markdown → HTML** | Converted with `markdown2` in safe mode and rendered unescaped in the template. |

Navigation (All entries / Create new page / Random page / search) is present on
every page, including the 404 page.

---

## Setup

Requires Python 3.10+ (developed on 3.14 with Django 6.1.4).

```bash
python -m venv .venv
# Windows:  .venv\Scripts\activate
# macOS/Linux:  source .venv/bin/activate
pip install -r requirements.txt
python manage.py migrate
python manage.py runserver
```

Then open <http://127.0.0.1:8000/wiki/>.

`tzdata` is listed in `requirements.txt` because Windows ships without the IANA
time-zone database that Django's timezone support needs.

### Running the tests

```bash
python manage.py test
```

53 tests. They never touch the real `entries/` directory: a mixin repoints
`encyclopedia.util.ENTRIES_DIR` at a temporary directory for each test, so the
sample entries are safe no matter what a test writes.

---

## Layout

```
project1-wiki/
├── manage.py
├── requirements.txt
├── .gitignore
├── README.md
├── entries/                       # one Markdown file per entry (the "database")
│   ├── Alan Turing.md
│   ├── CS50W.md
│   ├── CSS.md
│   ├── Django.md
│   ├── Git.md
│   ├── HTML.md
│   ├── Markdown.md
│   └── Python.md
├── wiki/                          # Django project
│   ├── settings.py                # app + context processor registered here
│   └── urls.py                    # /wiki/ include, / redirect, custom handler404
└── encyclopedia/                  # the app
    ├── util.py                    # filesystem storage + title sanitising
    ├── urls.py                    # app URL routes
    ├── views.py                   # one view per spec feature
    ├── context_processors.py      # sidebar entry list on every page
    ├── tests.py                   # 53 tests
    ├── templates/encyclopedia/
    │   ├── layout.html            # base layout: sidebar + navigation
    │   ├── index.html
    │   ├── entry.html
    │   ├── search.html
    │   ├── new.html
    │   ├── edit.html
    │   └── not_found.html
    └── static/encyclopedia/styles.css
```

---

## Spec checklist

| # | Specification requirement | Where it is implemented |
| --- | --- | --- |
| 1 | **Entry page** — `/wiki/TITLE` renders the entry, and its title appears on the page | URL `encyclopedia:entry` (`wiki/(?P<title>[^/]+)$`) → `views.entry_page` → `templates/encyclopedia/entry.html`; content read via `util.get_entry` (`util.py`), converted by `views._to_html` |
| 1b | Missing entry shows an error page | `views.entry_page` raises `Http404`; `wiki/urls.py` sets `handler404 = "encyclopedia.views.not_found"` → `templates/encyclopedia/not_found.html` |
| 2 | **Index page** — every entry as a clickable link | URL `encyclopedia:index` (`/wiki/`) → `views.index` → `templates/encyclopedia/index.html`; list from `util.list_entries` |
| 3 | **Search** — exact match redirects to the entry | URL `encyclopedia:search` (`/wiki/search`) → `views.search`; exact hit resolved by `util.find_entry` then `redirect("encyclopedia:entry", ...)` |
| 3b | Substring matches listed as links | `util.search_entries` + `templates/encyclopedia/search.html` (each result is `{% url 'encyclopedia:entry' title=name %}`) |
| 3c | "No results" handled sensibly | `search.html` shows "No encyclopedia entries contain …" plus a link to create the page |
| 4 | **New page** — title + Markdown `textarea`, saving redirects to the new page | URL `encyclopedia:new` (`/wiki/new`) → `views.new_page` → `templates/encyclopedia/new.html`; saved by `util.save_entry`; `new_page` re-renders `entry.html` with a success notice |
| 4b | Duplicate title shows an error | `views.new_page` checks `util.entry_exists` (case-insensitive) and re-renders the form with an error, HTTP 400 |
| 5 | **Edit page** — `textarea` pre-populated with existing Markdown | URL `encyclopedia:edit` (`/wiki/TITLE/edit`) → `views.edit_page` → `templates/encyclopedia/edit.html` (`{{ content_value }}` inside `<textarea>`) |
| 5b | Saving updates the entry and redirects back | `views.edit_page` POST branch calls `util.save_entry` then `redirect("encyclopedia:entry", ...)` |
| 5c | Reachable from the entry page | "Edit this page" link in `templates/encyclopedia/entry.html` |
| 6 | **Random page** | URL `encyclopedia:random` (`/wiki/random`) → `views.random_page` using `secrets.choice(util.list_entries())`; link in `layout.html` |
| 7 | **Markdown to HTML** | `views._to_html` uses `markdown2.Markdown(safe_mode="escape", extras=[...])`; rendered with `{{ content\|safe }}` in `entry.html` |
| 8 | Base layout + navigation + CSS | `templates/encyclopedia/layout.html` (sidebar nav, search, entry list) and `static/encyclopedia/styles.css` |
| 9 | Entries stored as Markdown files in `entries/` | `util.ENTRIES_DIR`; sample entries in `entries/` |

---

## Security note: title sanitising

Entry titles arrive from the URL and from a form, so they are untrusted input
that would otherwise become a filesystem path. `encyclopedia/util.py` defends in
three layers:

1. **`safe_filename(title)`** keeps only the basename — `"../../secret"` becomes
   `"secret.md"`, `"../a/b"` becomes `"b.md"` — then replaces every character
   outside a conservative allowlist and rejects any title with no usable stem
   (including dotfiles such as `.md`, which would be hidden from `list_entries`).
   The result can never contain `/` or `\`.
2. **`entry_path(title, require_safe=True)`** is the lookup path and is stricter:
   any title containing a path separator or a `..` segment raises `InvalidTitle`
   rather than being silently rewritten, so `get_entry("../../secret")` returns
   `None` instead of reading a file.
3. **A final containment check** in `entry_path` and `save_entry` asserts
   `path.parent == entries/`; if sanitising ever regressed, the operation still
   refuses to touch anything outside the directory.

The URL pattern itself also cannot match a slash (`[^/]+`), so `/wiki/a/b` never
reaches the entry view.

Proven by `PathTraversalTests` in `encyclopedia/tests.py`: it POSTs `../../evil`
and `../../canary` to the new-page form and asserts the file lands inside
`entries/`, that a canary file outside the directory is byte-for-byte untouched,
that `util.get_entry("../../secret")` is `None`, and that every file in the test
sandbox outside `entries/` is exactly the set it started with.

---

## Design notes

- **No models.** The spec stores entries as files, so `models.py` is unused and
  the app is genuinely database-free for content.
- **Two ways to look a title up.** `find_entry()` (exact, then case-insensitive)
  is used for navigation, so `/wiki/python` resolves to `Python`; `entry_path()`
  with `require_safe=True` is used for security decisions.
- **Atomic writes.** `save_entry` writes a temp file in the same directory and
  `os.replace`s it, so an interrupted save cannot leave a half-written entry.
- **Silent rewrite vs. rejection.** Lookups reject hostile titles; saves rewrite
  them, because creating an entry called `../../evil` should sensibly produce the
  entry `evil` rather than a crash.
- **`markdown2` safe mode is a constructor argument**, not an extras flag —
  `Markdown(extras=["safe"])` silently does nothing. Raw HTML inside an entry is
  escaped before display, which matters because the rendered HTML is marked
  `safe` in the template.

---

## AI use disclosure

Generative AI was used extensively to produce this project. The application code and this documentation were written by an AI assistant working from the published CS50W Project 1 (Wiki) specification, then verified by running the checks recorded above. Any use of this work for course credit should cite that assistance, as CS50's academic honesty policy requires.

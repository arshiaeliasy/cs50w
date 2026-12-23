"""Views for the encyclopedia app.

Content lives on disk (see :mod:`encyclopedia.util`), so there are no models
here: every view reads or writes Markdown files through the util helpers.
"""

import secrets

from django.http import Http404, HttpResponseRedirect
from django.shortcuts import redirect, render
from django.urls import reverse
from markdown2 import Markdown

from . import util


def _to_html(markdown_text):
    """Convert Markdown to HTML with markdown2 running in safe mode.

    ``safe_mode="escape"`` is a *constructor* argument (it is not one of
    markdown2's "extras"), and it is what neutralises literal HTML in an entry:
    a ``<script>`` written into a page is escaped to ``&lt;script&gt;`` instead
    of being handed to the browser as live markup.  Since the result is
    deliberately rendered with ``|safe`` in the template, this is the only
    thing standing between an entry author and script injection.
    """
    return Markdown(
        safe_mode="escape",
        extras=["fenced-code-blocks", "tables", "break-on-newline", "strike"],
    ).convert(markdown_text or "")


def index(request):
    """``/wiki/`` -- every entry as a link to its page."""
    return render(
        request,
        "encyclopedia/index.html",
        {"entries": util.list_entries()},
    )


def entry_page(request, title):
    """``/wiki/<title>`` -- render one entry, or a 404 page when it is missing."""
    content = util.get_entry(title)
    if content is None:
        raise Http404(f"The entry '{title}' was not found.")

    return render(
        request,
        "encyclopedia/entry.html",
        {
            "title": util.find_entry(title),
            "requested_title": title,
            "content": _to_html(content),
            "markdown": content,
        },
    )


def search(request):
    """``/wiki/search`` -- redirect on an exact hit, else list substring hits.

    Accepts both GET (``?q=``) and POST (the sidebar form).
    """
    query = (request.POST.get("q") or request.GET.get("q") or "").strip()

    if not query:
        return render(
            request,
            "encyclopedia/search.html",
            {"query": query, "entries": [], "searched": False},
        )

    exact = util.find_entry(query)
    if exact is not None:
        return redirect("encyclopedia:entry", title=exact)

    return render(
        request,
        "encyclopedia/search.html",
        {
            "query": query,
            "entries": util.search_entries(query),
            "searched": True,
        },
    )


def new_page(request):
    """``/wiki/new`` -- form that creates an entry, rejecting duplicates."""
    if request.method == "POST":
        title = (request.POST.get("title") or "").strip()
        content = request.POST.get("content") or ""

        if not title:
            return render(
                request,
                "encyclopedia/new.html",
                {
                    "title_value": title,
                    "content_value": content,
                    "error": "Please provide a title for the new entry.",
                },
                status=400,
            )

        if util.entry_exists(title):
            return render(
                request,
                "encyclopedia/new.html",
                {
                    "title_value": title,
                    "content_value": content,
                    "error": f"An entry called '{title}' already exists. "
                    "Open it and use Edit instead.",
                },
                status=400,
            )

        util.save_entry(title, content)
        # Canonicalise before rendering: a title such as "../../evil" is stored
        # as "evil", and every link on the page must use that stored name.
        canonical = util.find_entry(title) or util.entry_name(util.entry_filename(title))

        # Render the brand-new entry directly so the success message survives
        # the round trip.
        return render(
            request,
            "encyclopedia/entry.html",
            {
                "title": canonical,
                "requested_title": title,
                "content": _to_html(content),
                "markdown": content,
                "notice": f"Created the entry '{canonical}'.",
            },
        )

    return render(
        request,
        "encyclopedia/new.html",
        {"title_value": "", "content_value": "", "error": None},
    )


def edit_page(request, title):
    """``/wiki/<title>/edit`` -- edit an entry's Markdown in a textarea."""
    canonical = util.find_entry(title)
    if canonical is None:
        raise Http404(f"The entry '{title}' was not found, so it cannot be edited.")

    if request.method == "POST":
        content = request.POST.get("content")
        if content is None:
            return render(
                request,
                "encyclopedia/edit.html",
                {
                    "title": canonical,
                    "content_value": util.get_entry(canonical) or "",
                    "error": "The form did not include any content.",
                },
                status=400,
            )

        util.save_entry(canonical, content)
        return redirect("encyclopedia:entry", title=canonical)

    return render(
        request,
        "encyclopedia/edit.html",
        {
            "title": canonical,
            "content_value": util.get_entry(canonical) or "",
            "error": None,
        },
    )


def random_page(request):
    """``/wiki/random`` -- redirect to a uniformly random existing entry."""
    entries = util.list_entries()
    if not entries:
        return HttpResponseRedirect(reverse("encyclopedia:index"))
    return redirect("encyclopedia:entry", title=secrets.choice(entries))


def not_found(request, exception=None):  # pragma: no cover - exercised via tests
    """Custom 404 renderer that keeps the site's layout and sidebar."""
    return render(request, "encyclopedia/not_found.html", status=404)

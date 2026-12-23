"""Template context processors."""

from . import util


def sidebar_entries(request):
    """Expose the entry list to every template.

    ``layout.html`` renders the sidebar on every page -- including error pages
    rendered outside a view that already supplies a context.
    """
    try:
        entries = util.list_entries()
    except OSError:  # pragma: no cover - only if entries/ is unreadable
        entries = []
    return {"sidebar_entries": entries}

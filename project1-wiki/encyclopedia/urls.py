"""URL routes for the encyclopedia app.

Every route lives under ``/wiki/``.  The order matters: the fixed-name routes
(search, new, random) are declared before the catch-all ``<str:title>`` route
so they are never mistaken for entry titles.
"""

from django.urls import path, re_path

from . import views

app_name = "encyclopedia"

urlpatterns = [
    path("", views.index, name="index"),
    path("search", views.search, name="search"),
    path("new", views.new_page, name="new"),
    path("random", views.random_page, name="random"),
    # ``re_path`` keeps titles containing spaces or slashes-free punctuation
    # working; anything with a ``/`` cannot reach here at all.
    re_path(r"^(?P<title>[^/]+)/edit$", views.edit_page, name="edit"),
    re_path(r"^(?P<title>[^/]+)$", views.entry_page, name="entry"),
]

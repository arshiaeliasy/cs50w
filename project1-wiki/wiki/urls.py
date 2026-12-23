"""Root URL configuration for the ``wiki`` project."""

from django.contrib import admin
from django.urls import include, path
from django.views.generic import RedirectView

urlpatterns = [
    path("admin/", admin.site.urls),
    path("wiki/", include("encyclopedia.urls")),
    # A bare visit to the site root lands on the index page.
    path("", RedirectView.as_view(pattern_name="encyclopedia:index", permanent=False)),
]

# Keep the site's chrome (sidebar, navigation) on 404s.
handler404 = "encyclopedia.views.not_found"

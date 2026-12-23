"""URL routes for the Mail application."""

from django.contrib.auth import views as auth_views
from django.urls import path, re_path

from . import views

app_name = "mail"

urlpatterns = [
    # The single page of the application.
    path("", views.index, name="index"),
    # --- Authentication -------------------------------------------------
    path(
        "login/",
        auth_views.LoginView.as_view(template_name="registration/login.html"),
        name="login",
    ),
    path("logout/", auth_views.LogoutView.as_view(), name="logout"),
    path("register/", views.register, name="register"),
    # --- JSON API -------------------------------------------------------
    # ``<mailbox>`` is an alphabetic word (inbox / sent / archive) while an
    # email id is a number, so the two routes can never shadow each other.
    # The mailbox pattern is deliberately wider than the three valid names so
    # that an unknown mailbox reaches the view and gets the documented
    # {"error": "Invalid mailbox."} JSON response instead of an HTML 404.
    re_path(
        r"^emails/(?P<mailbox>[A-Za-z_-]+)/?\Z",
        views.mailbox_view,
        name="mailbox",
    ),
    path("emails", views.send_email, name="send_email"),
    path("emails/<int:email_id>", views.email_detail, name="email_detail"),
]

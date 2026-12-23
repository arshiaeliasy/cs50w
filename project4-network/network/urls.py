"""URL configuration for the Network app."""

from django.urls import path

from . import views, views_api

app_name = "network"

urlpatterns = [
    # ------------------------------------------------------------------
    # JSON API
    # ------------------------------------------------------------------
    path("api/posts", views_api.posts_feed, name="api_posts"),
    path("api/posts/create", views_api.post_create, name="api_post_create"),
    path("api/posts/<int:post_id>", views_api.post_detail, name="api_post_detail"),
    path("api/posts/<int:post_id>/likes", views_api.post_likes, name="api_post_likes"),
    path(
        "api/posts/<int:post_id>/like",
        views_api.post_like_toggle,
        name="api_post_like",
    ),
    path("api/users/<str:username>/follow", views_api.follow_toggle, name="api_follow"),
    path("api/users/<str:username>", views_api.user_profile, name="api_user"),
    # ------------------------------------------------------------------
    # Pages
    # ------------------------------------------------------------------
    path("", views.index, name="index"),
    path("following", views.following, name="following"),
    path("users/<str:username>", views.profile, name="profile"),
    path("login", views.login_view, name="login"),
    path("logout", views.logout_view, name="logout"),
    path("register", views.register, name="register"),
]

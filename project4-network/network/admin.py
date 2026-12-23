"""Admin registrations for the Network app."""

from django.contrib import admin

from .models import Follow, Like, Post, User


@admin.register(User)
class UserAdmin(admin.ModelAdmin):
    list_display = ("username", "email", "is_staff", "is_active", "date_joined")
    search_fields = ("username", "email")


@admin.register(Post)
class PostAdmin(admin.ModelAdmin):
    list_display = ("id", "author", "short_content", "timestamp")
    list_filter = ("author",)
    search_fields = ("content", "author__username")

    @admin.display(description="content")
    def short_content(self, obj):
        return obj.content[:60]


@admin.register(Like)
class LikeAdmin(admin.ModelAdmin):
    list_display = ("id", "user", "post", "created_at")


@admin.register(Follow)
class FollowAdmin(admin.ModelAdmin):
    list_display = ("id", "follower", "following", "created_at")

"""Admin registration, handy for inspecting emails during development."""

from django.contrib import admin

from .models import Email


@admin.register(Email)
class EmailAdmin(admin.ModelAdmin):
    list_display = ("id", "sender", "subject", "timestamp", "read", "archived")
    list_filter = ("read", "archived")
    search_fields = ("subject", "body", "sender__email")
    filter_horizontal = ("recipients",)
    readonly_fields = ("timestamp",)

"""Django admin registration.

The admin is a convenience for inspecting data during development; the app's
own ownership rules are enforced in the views, not here.
"""

from django.contrib import admin

from .models import Ingredient, MealPlanEntry, Recipe, ShoppingItem, Step, Tag


class IngredientInline(admin.TabularInline):
    model = Ingredient
    extra = 0


class StepInline(admin.TabularInline):
    model = Step
    extra = 0


@admin.register(Recipe)
class RecipeAdmin(admin.ModelAdmin):
    list_display = ('title', 'owner', 'servings', 'prep_minutes', 'is_favourite', 'updated_at')
    list_filter = ('is_favourite', 'tags')
    search_fields = ('title', 'description', 'ingredients__name')
    inlines = [IngredientInline, StepInline]


@admin.register(Tag)
class TagAdmin(admin.ModelAdmin):
    list_display = ('name', 'owner')
    search_fields = ('name',)


@admin.register(MealPlanEntry)
class MealPlanEntryAdmin(admin.ModelAdmin):
    list_display = ('date', 'meal', 'recipe', 'owner', 'servings')
    list_filter = ('meal', 'date')
    search_fields = ('recipe__title',)


@admin.register(ShoppingItem)
class ShoppingItemAdmin(admin.ModelAdmin):
    list_display = ('name', 'quantity', 'unit', 'week_start', 'is_checked', 'owner')
    list_filter = ('is_checked', 'week_start')
    search_fields = ('name',)

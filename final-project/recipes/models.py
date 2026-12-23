"""Data model for Recipe Box + Meal Planner.

The model layer is deliberately relational rather than blob-based: a recipe's
ingredients and steps are first-class rows in their own tables, which is what
makes the shopping-list aggregation (see ``aggregate_shopping_list``) and the
"ordered steps" requirement possible in SQL/ORM terms instead of text parsing.

Ownership is anchored on ``Recipe.owner``. Every other user-owned object
(plan entry, shopping item) either points at a recipe or carries its own
``owner``, and every view filters on the requesting user before touching data.
"""

from __future__ import annotations

import datetime
from decimal import Decimal

from django.conf import settings
from django.core.validators import MinValueValidator
from django.db import models


class Tag(models.Model):
    """A keyword such as "vegetarian" or "quick".

    Tags are scoped to their owner: two different users may each have a
    "quick" tag, and neither can see the other's.
    """

    name = models.CharField(max_length=40)
    owner = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name='recipe_tags',
    )

    class Meta:
        ordering = ['name']
        constraints = [
            models.UniqueConstraint(
                fields=['owner', 'name'], name='unique_tag_per_owner'
            )
        ]

    def __str__(self) -> str:
        return self.name

    @classmethod
    def tags_from_text(cls, owner, raw_text):
        """Parse a free-text tag field into Tag rows owned by ``owner``.

        Accepts a comma-separated string ("vegan, one-pot") and de-duplicates
        case-insensitively, reusing any tag the owner already has.
        """
        names = []
        seen = set()
        for chunk in (raw_text or '').split(','):
            name = ' '.join(chunk.split())[:40]
            if not name:
                continue
            key = name.casefold()
            if key in seen:
                continue
            seen.add(key)
            names.append(name)

        tags = []
        for name in names:
            tag, _ = cls.objects.get_or_create(owner=owner, name=name)
            tags.append(tag)
        return tags


class Recipe(models.Model):
    """A single recipe owned by exactly one user."""

    owner = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name='recipes',
    )
    title = models.CharField(max_length=140)
    description = models.TextField(blank=True)
    servings = models.PositiveIntegerField(
        default=2,
        validators=[MinValueValidator(1, 'Servings must be at least 1.')],
    )
    prep_minutes = models.PositiveIntegerField(
        default=10,
        help_text='Total preparation time in minutes.',
    )
    image = models.ImageField(upload_to='recipe_images/', blank=True, null=True)
    tags = models.ManyToManyField(Tag, blank=True, related_name='recipes')
    is_favourite = models.BooleanField(default=False)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ['-updated_at', 'title']
        indexes = [models.Index(fields=['owner', '-updated_at'])]

    def __str__(self) -> str:
        return self.title

    @property
    def total_minutes(self) -> int:
        """Prep time, kept as a property so templates never do arithmetic."""
        return self.prep_minutes

    @property
    def prep_display(self) -> str:
        hours, minutes = divmod(self.prep_minutes, 60)
        if hours and minutes:
            return f'{hours} h {minutes} min'
        if hours:
            return f'{hours} h'
        return f'{minutes} min'


class Ingredient(models.Model):
    """One ingredient line on a recipe: name, quantity and unit are separate
    columns precisely so the shopping list can sum quantities per unit."""

    recipe = models.ForeignKey(
        Recipe, on_delete=models.CASCADE, related_name='ingredients'
    )
    name = models.CharField(max_length=120)
    quantity = models.DecimalField(
        max_digits=8,
        decimal_places=2,
        validators=[MinValueValidator(Decimal('0.01'), 'Quantity must be greater than zero.')],
    )
    unit = models.CharField(
        max_length=24,
        blank=True,
        help_text='e.g. g, ml, tbsp. Leave blank for countable items.',
    )
    position = models.PositiveIntegerField(default=0)

    class Meta:
        ordering = ['position', 'id']

    def __str__(self) -> str:
        return f'{self.quantity} {self.unit} {self.name}'.strip()

    @property
    def display_quantity(self) -> str:
        """Render 2.00 as "2" and 1.50 as "1.5"."""
        value = Decimal(self.quantity)
        text = format(value.normalize(), 'f')
        return text

    @property
    def display(self) -> str:
        return ' '.join(
            part for part in (self.display_quantity, self.unit, self.name) if part
        )


class Step(models.Model):
    """An ordered preparation step. Order is an explicit integer column so it
    survives edits and is stable in the UI."""

    recipe = models.ForeignKey(
        Recipe, on_delete=models.CASCADE, related_name='steps'
    )
    text = models.TextField()
    position = models.PositiveIntegerField(default=0)

    class Meta:
        ordering = ['position', 'id']

    def __str__(self) -> str:
        return f'{self.position + 1}. {self.text[:60]}'


class MealPlanEntry(models.Model):
    """A recipe scheduled into one (date, meal slot) cell of the weekly grid."""

    BREAKFAST = 'breakfast'
    LUNCH = 'lunch'
    DINNER = 'dinner'
    SNACK = 'snack'

    MEAL_CHOICES = [
        (BREAKFAST, 'Breakfast'),
        (LUNCH, 'Lunch'),
        (DINNER, 'Dinner'),
        (SNACK, 'Snack'),
    ]

    owner = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name='meal_plan_entries',
    )
    recipe = models.ForeignKey(
        Recipe, on_delete=models.CASCADE, related_name='plan_entries'
    )
    date = models.DateField()
    meal = models.CharField(max_length=16, choices=MEAL_CHOICES)
    servings = models.PositiveIntegerField(
        default=1,
        validators=[MinValueValidator(1, 'Servings must be at least 1.')],
    )
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['date', 'meal']
        constraints = [
            # One recipe per slot per day for a given user. Moving a meal is
            # an update of `date`/`meal`, so the constraint also prevents a
            # drag-and-drop from silently stacking two recipes in one cell.
            models.UniqueConstraint(
                fields=['owner', 'date', 'meal'],
                name='unique_meal_slot_per_owner',
            )
        ]
        indexes = [models.Index(fields=['owner', 'date'])]

    def __str__(self) -> str:
        return f'{self.date} {self.meal}: {self.recipe.title}'


class ShoppingItem(models.Model):
    """A persisted, tickable line on a generated shopping list.

    Items are created by ``aggregate_shopping_list`` keyed on
    (owner, week_start, name, unit): same ingredient **and** same unit are
    summed, while different units stay on separate lines.
    """

    owner = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name='shopping_items',
    )
    week_start = models.DateField(help_text='Monday of the planned week.')
    name = models.CharField(max_length=120)
    unit = models.CharField(max_length=24, blank=True)
    quantity = models.DecimalField(max_digits=10, decimal_places=2, default=0)
    is_checked = models.BooleanField(default=False)
    is_manual = models.BooleanField(
        default=False,
        help_text='True for lines the user typed in by hand; these survive '
        'regeneration of the list.',
    )
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['name', 'unit']
        constraints = [
            models.UniqueConstraint(
                fields=['owner', 'week_start', 'name', 'unit'],
                name='unique_shopping_line_per_week',
            )
        ]

    def __str__(self) -> str:
        return f'{self.quantity} {self.unit} {self.name}'.strip()

    @property
    def display_quantity(self) -> str:
        return format(Decimal(self.quantity).normalize(), 'f')


def week_start_for(day: datetime.date) -> datetime.date:
    """Return the Monday of the week containing ``day``.

    Using an explicit helper (rather than date arithmetic scattered through
    views) keeps the planner, the API and the shopping list agreeing on what
    "this week" means.
    """
    return day - datetime.timedelta(days=day.weekday())


def week_days(week_start: datetime.date):
    """The seven consecutive dates starting at ``week_start``.

    Returns dicts so the template can show both an ISO date and a friendly
    label without template arithmetic.
    """
    days = []
    for offset in range(7):
        day = week_start + datetime.timedelta(days=offset)
        days.append(
            {
                'date': day,
                'iso': day.isoformat(),
                'name': day.strftime('%A'),
                'short': day.strftime('%a'),
                'label': day.strftime('%d %b'),
                'is_today': day == datetime.date.today(),
            }
        )
    return days


def aggregate_shopping_list(user, week_start: datetime.date):
    """Build the shopping list rows for ``user``'s week beginning ``week_start``.

    Aggregation rules, implemented with a database GROUP BY:

    * lines are grouped by (ingredient name, unit) so "200 g flour" and
      "300 g flour" become one 500 g line;
    * a different unit is a different line: "2 tbsp olive oil" and "30 ml
      olive oil" never merge, because no conversion table is assumed;
    * quantities are scaled by ``planned servings / recipe servings`` so a
      recipe planned for 4 when it serves 2 counts twice.

    Any previously generated items for that week are replaced, but items whose
    (name, unit) still exist keep their tick state, and user-created extras are
    preserved.
    """
    entries = (
        MealPlanEntry.objects.filter(
            owner=user, date__gte=week_start, date__lt=week_start + datetime.timedelta(days=7)
        )
        .select_related('recipe')
        .prefetch_related('recipe__ingredients')
    )

    # group key -> Decimal total. Aggregating in Python keeps the serving
    # scaling readable while still doing exactly one prefetch query per recipe.
    totals = {}
    for entry in entries:
        recipe_servings = entry.recipe.servings or 1
        factor = Decimal(entry.servings) / Decimal(recipe_servings)
        for ingredient in entry.recipe.ingredients.all():
            key = (ingredient.name.strip(), ingredient.unit.strip())
            totals.setdefault(key, Decimal('0'))
            totals[key] += Decimal(ingredient.quantity) * factor

    existing = {
        (item.name, item.unit): item
        for item in ShoppingItem.objects.filter(owner=user, week_start=week_start)
    }

    for (name, unit), quantity in totals.items():
        item = existing.get((name, unit))
        if item is None:
            item = ShoppingItem(
                owner=user, week_start=week_start, name=name, unit=unit
            )
        item.quantity = quantity.quantize(Decimal('0.01'))
        item.save()

    # Drop generated lines whose recipe left the plan; keep lines the user
    # typed in manually, and keep tick state for lines that are still planned.
    keep = models.Q()
    for name, unit in totals:
        keep |= models.Q(name=name, unit=unit)
    stale = ShoppingItem.objects.filter(
        owner=user, week_start=week_start, is_manual=False
    )
    if totals:
        stale = stale.exclude(keep)
    stale.delete()

    return (
        ShoppingItem.objects.filter(owner=user, week_start=week_start)
        .order_by('name', 'unit')
    )

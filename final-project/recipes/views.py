"""Views for Recipe Box + Meal Planner.

Two families of views live here:

* HTML views that render full pages (dashboard, recipe CRUD, planner,
  shopping list, auth screens).
* JSON API views under ``/api/`` that the front-end JavaScript calls with
  ``fetch``. They are the only place the SPA-ish interactions are allowed to
  mutate data, and they return real HTTP status codes.

Ownership rule, applied without exception: every queryset that can reach a
recipe, a plan entry or a shopping item is filtered by ``owner=request.user``
(or by ``recipe__owner=request.user``). A user cannot read or mutate another
user's data even by guessing a primary key -- a foreign object 404s rather
than 403s so the API does not confirm that the id exists.
"""

from __future__ import annotations

import datetime
import json
from decimal import Decimal, InvalidOperation

from django.contrib import messages
from django.contrib.auth import login
from django.contrib.auth.decorators import login_required
from django.contrib.auth.forms import UserCreationForm
from django.core.paginator import EmptyPage, PageNotAnInteger, Paginator
from django.db import transaction
from django.db.models import Q
from django.http import Http404, JsonResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.views.decorators.http import require_GET, require_http_methods, require_POST

from .forms import IngredientFormSet, MealPlanEntryForm, RecipeForm, StepFormSet
from .models import (
    MealPlanEntry,
    Recipe,
    ShoppingItem,
    aggregate_shopping_list,
    week_days,
    week_start_for,
)

RECIPES_PER_PAGE = 6

# Parking slot used while swapping two plan entries, because the
# (owner, date, meal) unique constraint forbids overwriting one row with
# another directly. A date this far in the past can never be a real plan cell.
PARKING_DATE = datetime.date(1900, 1, 1)


# --------------------------------------------------------------------------- #
# Helpers
# --------------------------------------------------------------------------- #

def _owned_recipe(request, recipe_id) -> Recipe:
    """Fetch a recipe, but only if the requesting user owns it."""
    return get_object_or_404(Recipe, pk=recipe_id, owner=request.user)


def _parse_date(raw, *, default=None) -> datetime.date:
    """Parse an ISO date string, raising ``Http404`` on nonsense input.

    Bad *input* is a 400 in the API; a syntactically valid but unusable date is
    handled by callers. ``Http404`` here keeps query-string abuse from
    producing a 500.
    """
    if raw in (None, ''):
        if default is not None:
            return default
        raise Http404('Missing date.')
    try:
        return datetime.date.fromisoformat(str(raw)[:10])
    except ValueError as exc:
        raise Http404('Unrecognised date.') from exc


def recipe_summary(recipe: Recipe) -> dict:
    """JSON shape used by the recipe list, search results and API responses."""
    return {
        'id': recipe.pk,
        'title': recipe.title,
        'description': recipe.description,
        'servings': recipe.servings,
        'prep_minutes': recipe.prep_minutes,
        'prep_display': recipe.prep_display,
        'image': recipe.image.url if recipe.image else None,
        'is_favourite': recipe.is_favourite,
        'tags': [tag.name for tag in recipe.tags.all()],
        'ingredient_count': recipe.ingredients.count(),
        'step_count': recipe.steps.count(),
        'url': f'/recipes/{recipe.pk}/',
        'edit_url': f'/recipes/{recipe.pk}/edit/',
    }


def recipe_query_for(user, query: str, tag: str = '', favourites_only: bool = False):
    """Build the shared recipe queryset used by the page and the search API.

    Matching is done in SQL across title, tag name and ingredient name, so a
    search for "chick" finds a recipe whose *ingredient* is chickpeas even
    though its title says "Curry".
    """
    queryset = (
        Recipe.objects.filter(owner=user)
        .prefetch_related('tags', 'ingredients', 'steps')
        .distinct()
    )
    query = (query or '').strip()
    if query:
        queryset = queryset.filter(
            Q(title__icontains=query)
            | Q(description__icontains=query)
            | Q(tags__name__icontains=query)
            | Q(ingredients__name__icontains=query)
        )
    if tag:
        queryset = queryset.filter(tags__name__iexact=tag)
    if favourites_only:
        queryset = queryset.filter(is_favourite=True)
    return queryset


# --------------------------------------------------------------------------- #
# Public pages and authentication
# --------------------------------------------------------------------------- #

def landing(request):
    """Marketing/entry page. Logged-in users go straight to the dashboard."""
    if request.user.is_authenticated:
        return redirect('recipes:dashboard')
    return render(request, 'recipes/landing.html')


def register(request):
    """Create an account and log the new user straight in."""
    if request.user.is_authenticated:
        return redirect('recipes:dashboard')

    if request.method == 'POST':
        form = UserCreationForm(request.POST)
        if form.is_valid():
            user = form.save()
            login(request, user)
            messages.success(request, f'Welcome, {user.username}! Start by adding a recipe.')
            return redirect('recipes:dashboard')
    else:
        form = UserCreationForm()
    return render(request, 'recipes/register.html', {'form': form})


# --------------------------------------------------------------------------- #
# Dashboard
# --------------------------------------------------------------------------- #

@login_required
def dashboard(request):
    """A small hub: counts, favourites and this week's next few meals."""
    today = datetime.date.today()
    week_start = week_start_for(today)

    recipes = Recipe.objects.filter(owner=request.user)
    upcoming = (
        MealPlanEntry.objects.filter(
            owner=request.user, date__gte=today, date__lte=week_start + datetime.timedelta(days=6)
        )
        .select_related('recipe')
        .order_by('date', 'meal')[:6]
    )

    context = {
        'recipe_count': recipes.count(),
        'favourite_count': recipes.filter(is_favourite=True).count(),
        'planned_count': MealPlanEntry.objects.filter(
            owner=request.user, date__gte=week_start, date__lt=week_start + datetime.timedelta(days=7)
        ).count(),
        'shopping_open': ShoppingItem.objects.filter(
            owner=request.user, week_start=week_start, is_checked=False
        ).count(),
        'week_start': week_start,
        'upcoming': upcoming,
        'recent_recipes': recipes.order_by('-created_at')[:4],
    }
    return render(request, 'recipes/dashboard.html', context)


# --------------------------------------------------------------------------- #
# Recipe CRUD
# --------------------------------------------------------------------------- #

@login_required
def recipe_list(request):
    """Recipe list page. Initial HTML render; live filtering happens over the
    JSON search API (see ``api_recipe_search``) so the same code path serves
    the no-JavaScript fallback and the AJAX search."""
    page_number = request.GET.get('page') or 1
    paginator = Paginator(recipe_query_for(request.user, request.GET.get('q', '')), RECIPES_PER_PAGE)
    page = paginator.get_page(page_number)

    context = {
        'page': page,
        'page_obj': page,
        'query': request.GET.get('q', ''),
        'favourite_count': Recipe.objects.filter(owner=request.user, is_favourite=True).count(),
        'total_count': Recipe.objects.filter(owner=request.user).count(),
    }
    return render(request, 'recipes/recipe_list.html', context)


@login_required
def recipe_detail(request, pk):
    recipe = _owned_recipe(request, pk)
    ingredient_names = list(recipe.ingredients.values_list('name', flat=True))
    context = {
        'recipe': recipe,
        'ingredients': recipe.ingredients.all(),
        'steps': recipe.steps.all(),
        'tags': recipe.tags.all(),
        # Cheap "you could also make" strip: same tag, not this recipe.
        'related': Recipe.objects.filter(owner=request.user, tags__in=recipe.tags.all())
        .exclude(pk=recipe.pk)
        .distinct()[:3],
        'plan_entries': recipe.plan_entries.filter(owner=request.user).order_by('date')[:5],
        'ingredient_names': ingredient_names,
    }
    return render(request, 'recipes/recipe_detail.html', context)


@login_required
def recipe_create(request):
    """Create a recipe with its ingredients and steps in one POST.

    Blank ingredient/step rows are ignored (``extra=1`` always shows one), but
    a *filled-in* row that fails validation (quantity 0, missing name) blocks
    the save and re-renders with errors.
    """
    if request.method == 'POST':
        form = RecipeForm(request.POST, request.FILES, owner=request.user)
        ingredient_formset = IngredientFormSet(request.POST, prefix='ingredients')
        step_formset = StepFormSet(request.POST, prefix='steps')

        if form.is_valid() and ingredient_formset.is_valid() and step_formset.is_valid():
            with transaction.atomic():
                recipe = form.save(commit=False)
                recipe.owner = request.user
                recipe.save()
                form.save_tags(recipe)
                ingredient_formset.instance = recipe
                step_formset.instance = recipe
                ingredients = ingredient_formset.save(commit=False)
                for index, ingredient in enumerate(ingredients):
                    ingredient.position = index
                    ingredient.save()
                for deleted in ingredient_formset.deleted_objects:
                    deleted.delete()
                steps = step_formset.save(commit=False)
                for index, step in enumerate(steps):
                    step.position = index
                    step.save()
                for deleted in step_formset.deleted_objects:
                    deleted.delete()
            messages.success(request, f'“{recipe.title}” saved.')
            return redirect('recipes:recipe_detail', pk=recipe.pk)
    else:
        form = RecipeForm(owner=request.user)
        ingredient_formset = IngredientFormSet(prefix='ingredients')
        step_formset = StepFormSet(prefix='steps')

    return render(
        request,
        'recipes/recipe_form.html',
        {
            'form': form,
            'ingredient_formset': ingredient_formset,
            'step_formset': step_formset,
            'mode': 'create',
        },
    )


@login_required
def recipe_edit(request, pk):
    recipe = _owned_recipe(request, pk)

    if request.method == 'POST':
        form = RecipeForm(request.POST, request.FILES, instance=recipe, owner=request.user)
        ingredient_formset = IngredientFormSet(request.POST, instance=recipe, prefix='ingredients')
        step_formset = StepFormSet(request.POST, instance=recipe, prefix='steps')

        if form.is_valid() and ingredient_formset.is_valid() and step_formset.is_valid():
            with transaction.atomic():
                form.save()
                ingredient_formset.save()
                step_formset.save()
            messages.success(request, f'“{recipe.title}” updated.')
            return redirect('recipes:recipe_detail', pk=recipe.pk)
    else:
        form = RecipeForm(instance=recipe, owner=request.user)
        ingredient_formset = IngredientFormSet(instance=recipe, prefix='ingredients')
        step_formset = StepFormSet(instance=recipe, prefix='steps')

    return render(
        request,
        'recipes/recipe_form.html',
        {
            'form': form,
            'ingredient_formset': ingredient_formset,
            'step_formset': step_formset,
            'mode': 'edit',
            'recipe': recipe,
        },
    )


@login_required
@require_POST
def recipe_delete(request, pk):
    recipe = _owned_recipe(request, pk)
    title = recipe.title
    recipe.delete()
    messages.success(request, f'“{title}” deleted.')
    return redirect('recipes:recipe_list')


# --------------------------------------------------------------------------- #
# Weekly planner
# --------------------------------------------------------------------------- #

@login_required
def planner(request):
    """Render the 7-day x meal-slot grid for a chosen week.

    ``?week=YYYY-MM-DD`` selects the week; any date inside the week works and
    is snapped to its Monday.
    """
    today = datetime.date.today()
    requested = _parse_date(request.GET.get('week'), default=today)
    week_start = week_start_for(requested)
    days = week_days(week_start)

    entries = (
        MealPlanEntry.objects.filter(
            owner=request.user,
            date__gte=week_start,
            date__lt=week_start + datetime.timedelta(days=7),
        )
        .select_related('recipe')
    )

    # grid[iso_date][meal] -> entry, so the template can render cells directly.
    grid = {day['iso']: {} for day in days}
    for entry in entries:
        grid.setdefault(entry.date.isoformat(), {})[entry.meal] = entry

    for day in days:
        day['cells'] = [
            {'meal': value, 'label': label, 'entry': grid.get(day['iso'], {}).get(value)}
            for value, label in MealPlanEntry.MEAL_CHOICES
        ]

    context = {
        'week_start': week_start,
        'week_end': week_start + datetime.timedelta(days=6),
        'prev_week': (week_start - datetime.timedelta(days=7)).isoformat(),
        'next_week': (week_start + datetime.timedelta(days=7)).isoformat(),
        'this_week': week_start_for(today).isoformat(),
        'days': days,
        'meals': MealPlanEntry.MEAL_CHOICES,
        'recipes': Recipe.objects.filter(owner=request.user).order_by('title'),
        'planned_count': entries.count(),
    }
    return render(request, 'recipes/planner.html', context)


# --------------------------------------------------------------------------- #
# Shopping list
# --------------------------------------------------------------------------- #

@login_required
def shopping_list(request):
    """Aggregated list for a week; ``?refresh=1`` regenerates from the plan."""
    today = datetime.date.today()
    requested = _parse_date(request.GET.get('week'), default=today)
    week_start = week_start_for(requested)

    if request.GET.get('refresh') == '1' or not ShoppingItem.objects.filter(
        owner=request.user, week_start=week_start
    ).exists():
        aggregate_shopping_list(request.user, week_start)

    items = ShoppingItem.objects.filter(owner=request.user, week_start=week_start).order_by(
        'is_checked', 'name'
    )
    context = {
        'week_start': week_start,
        'week_end': week_start + datetime.timedelta(days=6),
        'prev_week': (week_start - datetime.timedelta(days=7)).isoformat(),
        'next_week': (week_start + datetime.timedelta(days=7)).isoformat(),
        'this_week': week_start_for(today).isoformat(),
        'items': items,
        'checked_count': items.filter(is_checked=True).count(),
        'total_count': items.count(),
    }
    return render(request, 'recipes/shopping_list.html', context)


# --------------------------------------------------------------------------- #
# JSON API
# --------------------------------------------------------------------------- #

def _json_body(request) -> dict:
    """Decode a JSON request body, tolerating form-encoded bodies too.

    Raising ``Http404`` would be wrong here, so callers check for an empty dict
    and return 400 themselves.
    """
    if not request.body:
        return {}
    try:
        payload = json.loads(request.body.decode('utf-8'))
    except (ValueError, UnicodeDecodeError):
        return {}
    return payload if isinstance(payload, dict) else {}


def bad_request(message: str, *, errors=None) -> JsonResponse:
    return JsonResponse({'ok': False, 'error': message, 'errors': errors or {}}, status=400)


@login_required
@require_GET
def api_recipe_search(request):
    """GET /api/recipes/search/?q=&tag=&favourites=1&page=N

    Live search behind the recipe list. Matches title, description, tag name
    and ingredient name, and is paginated so the payload stays small.
    """
    query = request.GET.get('q', '')
    tag = request.GET.get('tag', '')
    favourites_only = request.GET.get('favourites') in ('1', 'true', 'on')

    queryset = recipe_query_for(request.user, query, tag, favourites_only)
    paginator = Paginator(queryset, RECIPES_PER_PAGE)

    page_number = request.GET.get('page') or 1
    try:
        page = paginator.page(page_number)
    except (PageNotAnInteger, EmptyPage):
        return bad_request('Invalid page number.')

    return JsonResponse(
        {
            'ok': True,
            'query': query,
            'tag': tag,
            'favourites': favourites_only,
            'count': paginator.count,
            'page': page.number,
            'num_pages': paginator.num_pages,
            'has_next': page.has_next(),
            'has_previous': page.has_previous(),
            'results': [recipe_summary(recipe) for recipe in page.object_list],
            'tags': list(
                request.user.recipe_tags.values_list('name', flat=True)
            ),
        }
    )


@login_required
@require_POST
def api_recipe_favourite(request, pk):
    """POST /api/recipes/<pk>/favourite/

    Toggles the favourite flag. ``{"is_favourite": true|false}`` sets it
    explicitly; an empty body toggles. Used from both the list and the detail
    page -- the UI never has to guess the resulting state.
    """
    recipe = _owned_recipe(request, pk)
    payload = _json_body(request)

    if 'is_favourite' in payload:
        recipe.is_favourite = bool(payload['is_favourite'])
    else:
        recipe.is_favourite = not recipe.is_favourite
    recipe.save(update_fields=['is_favourite', 'updated_at'])

    return JsonResponse(
        {
            'ok': True,
            'id': recipe.pk,
            'is_favourite': recipe.is_favourite,
            'favourite_count': Recipe.objects.filter(
                owner=request.user, is_favourite=True
            ).count(),
        }
    )


@login_required
@require_POST
def api_plan_entry(request):
    """POST /api/plan/  -- create or replace the meal in one slot.

    Body: ``{"recipe_id": 1, "date": "2026-12-07", "meal": "dinner",
    "servings": 2}``. Assigning a second recipe to an occupied slot replaces
    the occupant and reports ``replaced`` so the UI can say so. Returns 201 for
    a genuinely new entry and 200 when it replaced one.
    """
    payload = _json_body(request)
    if not payload:
        return bad_request('Expected a JSON body.')

    form = MealPlanEntryForm(payload)
    if not form.is_valid():
        return bad_request('Invalid plan entry.', errors=form.errors.get_json_data())

    recipe = _owned_recipe(request, form.cleaned_data['recipe_id'])

    with transaction.atomic():
        existing = (
            MealPlanEntry.objects.filter(
                owner=request.user,
                date=form.cleaned_data['date'],
                meal=form.cleaned_data['meal'],
            )
            .select_related('recipe')
            .first()
        )
        replaced = existing.recipe.title if existing else None
        if existing:
            existing.recipe = recipe
            existing.servings = form.cleaned_data.get('servings') or 1
            existing.save(update_fields=['recipe', 'servings'])
            entry = existing
        else:
            entry = MealPlanEntry.objects.create(
                owner=request.user,
                recipe=recipe,
                date=form.cleaned_data['date'],
                meal=form.cleaned_data['meal'],
                servings=form.cleaned_data.get('servings') or 1,
            )

    return JsonResponse(
        {
            'ok': True,
            'created': replaced is None,
            'replaced': replaced,
            'entry': {
                'id': entry.pk,
                'recipe_id': entry.recipe_id,
                'recipe_title': entry.recipe.title,
                'date': entry.date.isoformat(),
                'meal': entry.meal,
                'servings': entry.servings,
            },
        },
        status=201 if replaced is None else 200,
    )


@login_required
@require_POST
def api_plan_move(request, pk):
    """POST /api/plan/<pk>/move/  -- drag-and-drop between slots.

    Body: ``{"date": "...", "meal": "..."}``. Moving onto an occupied slot
    swaps the two recipes rather than destroying one, which is what a user
    dragging a card expects.
    """
    entry = get_object_or_404(MealPlanEntry, pk=pk, owner=request.user)
    payload = _json_body(request)

    raw_date = payload.get('date')
    meal = payload.get('meal')
    if not raw_date or meal is None:
        return bad_request('Both "date" and "meal" are required.')

    try:
        target_date = datetime.date.fromisoformat(str(raw_date)[:10])
    except ValueError:
        return bad_request('"date" must be an ISO date (YYYY-MM-DD).')

    if meal not in dict(MealPlanEntry.MEAL_CHOICES):
        return bad_request('Unknown meal slot.')

    # The parking date is reserved for in-flight swaps; it must never become a
    # real plan cell, or a concurrent swap could collide with it.
    if target_date == PARKING_DATE:
        return bad_request('That date is not a valid plan day.')

    if entry.date == target_date and entry.meal == meal:
        # No-op move: still a success, so the UI can re-sync confidently.
        return JsonResponse({'ok': True, 'moved': False, 'swapped_with': None,
                             'entry': _entry_payload(entry)})

    swapped_with = None
    with transaction.atomic():
        occupant = (
            MealPlanEntry.objects.filter(
                owner=request.user, date=target_date, meal=meal
            )
            .exclude(pk=entry.pk)
            .select_related('recipe')
            .first()
        )
        if occupant:
            # A swap has to hop through a parking slot: (owner, date, meal) is
            # unique, so the two rows cannot be written directly on top of each
            # other. The parking slot is a long-past date that no real plan
            # occupies, and the whole exchange runs in one transaction.
            origin_date, origin_meal = entry.date, entry.meal
            occupant.date, occupant.meal = PARKING_DATE, 'breakfast'
            occupant.save(update_fields=['date', 'meal'])

            entry.date, entry.meal = target_date, meal
            entry.save(update_fields=['date', 'meal'])

            occupant.date, occupant.meal = origin_date, origin_meal
            occupant.save(update_fields=['date', 'meal'])

            swapped_with = {
                'id': occupant.pk,
                'recipe_title': occupant.recipe.title,
                'date': occupant.date.isoformat(),
                'meal': occupant.meal,
            }
        else:
            entry.date, entry.meal = target_date, meal
            entry.save(update_fields=['date', 'meal'])

    return JsonResponse(
        {
            'ok': True,
            'moved': True,
            'swapped_with': swapped_with,
            'entry': _entry_payload(entry),
        }
    )


@login_required
@require_http_methods(['DELETE', 'POST'])
def api_plan_delete(request, pk):
    """DELETE /api/plan/<pk>/  -- clear a slot."""
    entry = get_object_or_404(MealPlanEntry, pk=pk, owner=request.user)
    payload = {'id': entry.pk, 'recipe_title': entry.recipe.title, 'slot': entry.meal}
    entry.delete()
    return JsonResponse({'ok': True, 'deleted': payload})


def _entry_payload(entry: MealPlanEntry) -> dict:
    return {
        'id': entry.pk,
        'recipe_id': entry.recipe_id,
        'recipe_title': entry.recipe.title,
        'date': entry.date.isoformat(),
        'meal': entry.meal,
        'servings': entry.servings,
    }


@login_required
@require_GET
def api_shopping_list(request):
    """GET /api/shopping/?week=YYYY-MM-DD

    Returns the aggregated list for the week, regenerating it from the plan
    first so the response always reflects the current plan.
    """
    requested = _parse_date(request.GET.get('week'), default=datetime.date.today())
    week_start = week_start_for(requested)
    items = aggregate_shopping_list(request.user, week_start)

    return JsonResponse(
        {
            'ok': True,
            'week_start': week_start.isoformat(),
            'week_end': (week_start + datetime.timedelta(days=6)).isoformat(),
            'count': len(items),
            'checked_count': sum(1 for item in items if item.is_checked),
            'items': [
                {
                    'id': item.pk,
                    'name': item.name,
                    'unit': item.unit,
                    'quantity': str(item.quantity),
                    'quantity_display': item.display_quantity,
                    'is_checked': item.is_checked,
                    'is_manual': item.is_manual,
                }
                for item in items
            ],
        }
    )


@login_required
@require_POST
def api_shopping_toggle(request, pk):
    """POST /api/shopping/<pk>/toggle/  -- persist a tick without a reload."""
    item = get_object_or_404(ShoppingItem, pk=pk, owner=request.user)
    payload = _json_body(request)

    if 'is_checked' in payload:
        item.is_checked = bool(payload['is_checked'])
    else:
        item.is_checked = not item.is_checked
    item.save(update_fields=['is_checked'])

    checked = ShoppingItem.objects.filter(
        owner=request.user, week_start=item.week_start, is_checked=True
    ).count()
    total = ShoppingItem.objects.filter(
        owner=request.user, week_start=item.week_start
    ).count()
    return JsonResponse(
        {
            'ok': True,
            'id': item.pk,
            'is_checked': item.is_checked,
            'checked_count': checked,
            'total_count': total,
        }
    )


@login_required
@require_POST
def api_shopping_add(request):
    """POST /api/shopping/add/ -- add a manual line to a week's list.

    Body: ``{"name": "...", "quantity": "2", "unit": "kg", "week": "..."}``.
    Manual lines are marked ``is_manual`` so regeneration keeps them.
    """
    payload = _json_body(request)
    name = (payload.get('name') or '').strip()
    if not name:
        return bad_request('An item name is required.')

    try:
        quantity = Decimal(str(payload.get('quantity') or '1'))
    except (InvalidOperation, TypeError, ValueError):
        return bad_request('Quantity must be a number.')
    if quantity <= 0:
        return bad_request('Quantity must be greater than zero.')

    week_start = week_start_for(
        _parse_date(payload.get('week'), default=datetime.date.today())
    )
    unit = (payload.get('unit') or '').strip()

    item, created = ShoppingItem.objects.get_or_create(
        owner=request.user,
        week_start=week_start,
        name=name,
        unit=unit,
        defaults={'quantity': quantity, 'is_manual': True},
    )
    if not created:
        # Adding the same item again just tops up the existing line.
        item.quantity = item.quantity + quantity
        item.is_manual = True
        item.save(update_fields=['quantity', 'is_manual'])

    return JsonResponse(
        {
            'ok': True,
            'created': created,
            'item': {
                'id': item.pk,
                'name': item.name,
                'unit': item.unit,
                'quantity': str(item.quantity),
                'quantity_display': item.display_quantity,
                'is_checked': item.is_checked,
                'is_manual': item.is_manual,
            },
        },
        status=201 if created else 200,
    )

# Design — Recipe Box + Meal Planner

This document describes the data model and the JSON API. It is the technical
companion to `README.md`.

---

## 1. Data model

Seven models live in `recipes/models.py`. The shape is driven by one decision:
**an ingredient is a row with a numeric quantity and a unit, not a line of
text.** That is what lets the shopping list aggregate in SQL/ORM terms instead
of guessing at strings.

```
User (django.contrib.auth)
 │
 ├─1:N─ Recipe ──M:N── Tag            (Tag is also owned by the user)
 │        │
 │        ├─1:N─ Ingredient   name, quantity (Decimal), unit, position
 │        ├─1:N─ Step         text, position
 │        └─1:N─ MealPlanEntry  date, meal, servings
 │
 ├─1:N─ MealPlanEntry        (owner FK, denormalised for fast scoping)
 ├─1:N─ ShoppingItem         (owner FK, week_start, name, unit, quantity, is_checked, is_manual)
 └─1:N─ Tag
```

### Recipe

| Field | Type | Notes |
|---|---|---|
| `owner` | FK → User | Cascade. Every ownership check keys off this. |
| `title` | CharField(140) | Required, stripped and re-validated in the form. |
| `description` | TextField | Optional. |
| `servings` | PositiveIntegerField | Default 2, minimum 1. The shopping list scales by `planned / recipe servings`. |
| `prep_minutes` | PositiveIntegerField | Stored as an integer; `prep_display` renders `45 min` / `2 h 30 min`. |
| `image` | ImageField | Optional, uploaded to `media/recipe_images/`. |
| `tags` | M2M → Tag | Blank allowed. |
| `is_favourite` | BooleanField | Toggled from the list and detail pages. |
| `created_at` / `updated_at` | DateTimeField | `updated_at` is the default ordering, so recently touched recipes float to the top. |

Index: `(owner, -updated_at)` — the recipe list is always "my recipes, newest
first".

### Tag

`name` + `owner`, with `UniqueConstraint(owner, name)`. Tags are per-user, so
two users can both have a "quick" tag without colliding, and setting tags can
never attach another user's `Tag` row to a recipe. `Tag.tags_from_text()` parses
the comma-separated form field, de-duplicates case-insensitively, and reuses
existing rows.

### Ingredient

`recipe` (FK, cascade), `name`, `quantity` (`DecimalField(max_digits=8,
decimal_places=2)`), `unit` (free text, e.g. `g`, `ml`, `tbsp`; blank for
countables), `position`. `MinValueValidator(0.01)` rejects zero and negative
quantities at the database level as well as the form level. Ordering is
`['position', 'id']`.

Using `Decimal` rather than `FloatField` matters: `0.1 + 0.2` must be `0.3` when
a user adds up 0.1 g three times.

### Step

`recipe` (FK, cascade), `text`, `position`. Ordered by `position`, re-numbered
on save so the displayed numbering has no gaps.

### MealPlanEntry

The cell of the weekly grid.

| Field | Notes |
|---|---|
| `owner` | Denormalised from the recipe so "my week" is one indexed filter. |
| `recipe` | The planned recipe. |
| `date` | A concrete date, not a weekday index, so the same recipe can be planned in two different weeks. |
| `meal` | One of `breakfast`, `lunch`, `dinner`, `snack`. |
| `servings` | How many people it is being cooked for; drives shopping-list scaling. |

`UniqueConstraint(owner, date, meal)` enforces **at most one recipe per slot per
user**. Drag-and-drop therefore cannot silently stack two meals in one cell;
the API either replaces the occupant or swaps with it. Index: `(owner, date)`.

### ShoppingItem

A persisted, tickable line.

| Field | Notes |
|---|---|
| `owner`, `week_start` | `week_start` is always a Monday (normalised by `week_start_for`). |
| `name`, `unit` | The aggregation key. |
| `quantity` | Summed across the week's plan. |
| `is_checked` | Persisted tick state. |
| `is_manual` | `True` for lines the user typed in; these survive regeneration. |

`UniqueConstraint(owner, week_start, name, unit)` is what makes "the same
ingredient with a different unit stays separate" a structural guarantee rather
than a convention: `(Flour, g)` and `(Flour, cups)` are different rows.

### Week helpers

* `week_start_for(day)` → the Monday of `day`'s week.
* `week_days(week_start)` → seven day dicts (ISO date, full/short name, label,
  `is_today`) so templates do no date arithmetic.
* `aggregate_shopping_list(user, week_start)` → regenerates the week's list.

---

## 2. Shopping-list aggregation rules

`aggregate_shopping_list` is the most intricate piece of domain logic, so its
rules are stated explicitly:

1. **Scope.** Only `MealPlanEntry` rows with `owner=user` and `date` inside the
   requested week are considered. Another user's plan is invisible.
2. **Grouping key** is `(ingredient.name.strip(), ingredient.unit.strip())`.
   Matching is exact after stripping; no unit conversion is attempted, because
   converting `tbsp` to `ml` requires a density assumption the app cannot make
   honestly. Different units therefore produce different lines.
3. **Scaling.** Each entry contributes
   `ingredient.quantity × (entry.servings / recipe.servings)`. Planning a
   recipe that serves 2 for 4 people doubles its ingredients; planning it for 1
   halves them.
4. **Quantities** are accumulated with `Decimal` and stored quantised to two
   decimal places.
5. **Tick state is preserved** across regeneration: an item whose key still
   exists keeps `is_checked`.
6. **Stale generated lines are deleted.** If a recipe leaves the plan, its
   generated line disappears. Lines with `is_manual=True` are never deleted.
7. **Ordering** is by ingredient name, then unit.

---

## 3. JSON API

All endpoints live under `/api/`, require an authenticated session, and are
scoped to `request.user`. Mutations require `POST` (or `DELETE`) **and** a valid
CSRF token — Django's `CsrfViewMiddleware` covers them, and the front-end sends
`X-CSRFToken` (see `static/js/common.js`).

Status-code contract:

| Code | Meaning here |
|---|---|
| 200 | Success (including an update that replaced an existing plan entry). |
| 201 | A genuinely new resource was created. |
| 302 | Not logged in — the request is redirected to the login page. |
| 400 | Malformed or semantically invalid body (`{"ok": false, "error": ..., "errors": ...}`). |
| 403 | Missing or invalid CSRF token. |
| 404 | The object does not exist **or is not yours** — deliberately not 403, so the API never confirms that another user's id exists. |
| 405 | Wrong HTTP method. |

### `GET /api/recipes/search/`

Live search behind the recipe list.

Query parameters:

| Parameter | Meaning |
|---|---|
| `q` | Free text. Matches title, description, tag name **or ingredient name** (`icontains`, case-insensitive). |
| `tag` | Exact tag name filter. |
| `favourites` | `1` / `true` / `on` restricts to favourites. |
| `page` | 1-based page number; page size is 6 (`RECIPES_PER_PAGE`). |

Response:

```json
{
  "ok": true, "query": "chick", "tag": "", "favourites": false,
  "count": 1, "page": 1, "num_pages": 1,
  "has_next": false, "has_previous": false,
  "results": [{
    "id": 2, "title": "Chickpea and Spinach Curry", "description": "…",
    "servings": 4, "prep_minutes": 40, "prep_display": "40 min",
    "image": null, "is_favourite": false,
    "tags": ["vegan", "one-pot", "batch-cook"],
    "ingredient_count": 11, "step_count": 4,
    "url": "/recipes/2/", "edit_url": "/recipes/2/edit/"
  }],
  "tags": ["breakfast", "quick", "vegan"]
}
```

A non-numeric `page` returns `400`.

### `POST /api/recipes/<id>/favourite/`

Toggles the favourite flag. Body `{}` toggles; `{"is_favourite": true|false}`
sets it explicitly (used by the UI so it never has to guess the outcome).

```json
{"ok": true, "id": 2, "is_favourite": true, "favourite_count": 3}
```

### `POST /api/plan/`

Creates the meal for one slot, or replaces whatever was already there.

Request: `{"recipe_id": 2, "date": "2026-12-07", "meal": "dinner", "servings": 2}`

Response `201` when the slot was empty, `200` when it replaced an occupant:

```json
{
  "ok": true, "created": false, "replaced": "Lemon Garlic Pasta",
  "entry": {"id": 7, "recipe_id": 2, "recipe_title": "Chickpea and Spinach Curry",
            "date": "2026-12-07", "meal": "dinner", "servings": 2}
}
```

### `POST /api/plan/<id>/move/`

Drag-and-drop. Body `{"date": "2026-12-09", "meal": "lunch"}`.

* Target empty → the entry moves. `"moved": true, "swapped_with": null`.
* Target occupied → the two entries **swap** slots inside one transaction, so
  the `unique_meal_slot_per_owner` constraint is never violated and no meal is
  destroyed. `"swapped_with"` describes the displaced entry.
* Same slot → a successful no-op (`"moved": false`), so the client can re-sync.

`400` for a non-ISO date, an unknown meal value, or a missing field. `404` for
someone else's entry.

### `DELETE /api/plan/<id>/`

Clears a slot. (`POST` is also accepted, for clients without `fetch`-level
`DELETE` support.) Returns the deleted entry's summary.

### `GET /api/shopping/?week=YYYY-MM-DD`

Regenerates the week's list from the plan, then returns it.

```json
{
  "ok": true, "week_start": "2026-11-30", "week_end": "2026-12-06",
  "count": 12, "checked_count": 3,
  "items": [{"id": 4, "name": "Olive oil", "unit": "tbsp", "quantity": "2.00",
             "quantity_display": "2", "is_checked": false, "is_manual": false}]
}
```

### `POST /api/shopping/<id>/toggle/`

Body `{}` toggles, `{"is_checked": true|false}` sets. Returns the new state plus
`checked_count` / `total_count` for the progress bar.

### `POST /api/shopping/add/`

Adds a manual line: `{"name": "Bin bags", "quantity": "2", "unit": "pack",
"week": "2026-12-01"}`. Adding a name+unit that already exists tops up the
existing line instead of duplicating it. `400` for a missing name or a
non-positive/non-numeric quantity. Marks the row `is_manual=True`.

---

## 4. Request flow for the two interactive features

**Planner drag-and-drop** (`static/js/planner.js`)

```
dragstart on .meal-chip  -> store chip + dataTransfer payload
dragover  on [data-drop-slot] -> preventDefault(), show .is-drop-target
drop      -> POST /api/plan/<id>/move/ {date, meal}
          -> on 200, rebuild the origin slot (empty, or the swapped meal)
             and the destination slot from the server's `entry` payload
```

The DOM is only rearranged *after* the server confirms, so a failed request
leaves the grid exactly as the database describes it.

**Shopping list ticking** (`static/js/shopping_list.js`)

```
change on [data-toggle-item]
  -> optimistically keep the checkbox as clicked
  -> POST /api/shopping/<id>/toggle/ {is_checked}
  -> on failure, revert the checkbox
  -> on success, set the checkbox from the response and repaint the bar
     using the server's checked_count / total_count
```

---

## 5. Deliberate non-choices

* **No unit conversion.** `tbsp` → `ml` needs a per-ingredient density. Guessing
  would be worse than keeping the lines separate, so different units stay apart.
* **No weekday-index planner.** `MealPlanEntry.date` is a real date so browsing
  to next week is a query-parameter change rather than a data migration.
* **No CSS framework.** Everything is hand-written in `static/css/styles.css`
  so the app works with no network access.

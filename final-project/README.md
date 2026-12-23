# Recipe Box + Meal Planner

**CS50's Web Programming with Python and JavaScript — Final Project (Capstone)**

A recipe manager that closes the loop between *having* recipes and *acting* on
them. You keep a structured recipe box, drag those recipes into a weekly meal
plan, and the app turns the plan into a single aggregated shopping list that you
tick off in the shop.

Built with Django 6.1 on the back end and hand-written vanilla JavaScript on the
front end. No CSS framework, no CDN, no build step — the app works with the
network unplugged apart from your own server.

---

## Distinctiveness and Complexity

The course's problem sets each isolate one idea: Project 1 (Wiki) manages a
single `Entry` model with a Markdown text body; Project 2 (Commerce) is a
listing/bid model with an auction twist; Project 3 (Mail) is a single-page
JavaScript client over a flat `Email` model; Project 4 (Network) is a
social-feed model where posts and follow relationships are the whole domain.
Recipe Box + Meal Planner is not a variation on any of those. There is no social
feed, no auctions, no bidding, no text-blob content, and no single-model CRUD.
Instead it is a **planning application**: the interesting work is relational
aggregation and interactive state synchronisation, and it spans all four
course projects' techniques at once.

**It is not a social network or an e-commerce site.** Recipes, tags, plans and
shopping lists are strictly private to one user; there is no following, no
posting, no public feed, no product, no price and no cart. Every read and write
is filtered by `owner=request.user`, and a foreign object returns `404` rather
than `403` so the API never even confirms that another user's primary key
exists. Two unit-tested isolation classes (`AccessControlTests`, and the
cross-user cases inside `ShoppingListTests`) prove this rather than assert it.

**Complexity comes from four places where the problem sets stay simple.**

*First, the schema is genuinely relational.* A recipe is not a title and a text
blob. `Ingredient` and `Step` are separate tables with ordering columns, and an
ingredient carries a `DecimalField` **quantity and a separate `unit`** — a
decision made specifically so that "200 g flour" and "300 g flour" can be summed
in the ORM while "2 tbsp olive oil" and "30 ml olive oil" stay on separate lines.
(That unit rule is a deliberate refusal to guess: converting tablespoons to
millilitres needs a per-ingredient density, and a shopping list that quietly
gets that wrong is worse than one that shows two lines.) Quantities are
`Decimal`, not float, so repeated addition does not drift.

*Second, the domain logic is aggregation, not storage.*
`aggregate_shopping_list()` folds a week of plan entries into shopping lines,
scaling each by `planned servings ÷ recipe servings` so planning a
two-serving recipe for four people doubles it. It preserves tick state across
regeneration, deletes generated lines whose recipe left the plan, and leaves
the user's own hand-typed lines alone (`is_manual`). The
`unique_shopping_line_per_week` constraint on `(owner, week_start, name, unit)`
makes the aggregation key a database guarantee rather than a convention.
Nothing in the problem sets requires this kind of derived, re-generatable state.

*Third, one screen is a stateful integration problem.* The weekly planner is a
7 × 4 grid driven by HTML5 drag-and-drop. A drop issues one
`POST /api/plan/<id>/move/`; the server performs the move **or swaps two meals
inside a transaction** when the destination is occupied, and the client only
redraws after the server confirms. This is where the `unique_meal_slot_per_owner`
constraint earns its keep: without care, a drag onto an occupied slot would
either violate it or destroy a meal. The transactional swap means neither
happens. On a narrow screen the grid restacks vertically and drag still works
because the drop targets are unchanged, and every cell additionally has a tap
target that opens a `<dialog>` picker for touch and keyboard users.

*Fourth, the front end is written, not imported.* Four JavaScript modules under
`static/js/` own distinct concerns — the dynamic recipe form (cloning a Django
formset's `empty_form` prototype and rewriting its `__prefix__` placeholder, so
adding and removing ingredient and step rows needs no reload and still submits a
formset the server can validate), debounced AJAX search with pagination, the
planner's drag-and-drop, and the shopping list's optimistic-with-rollback
ticking. They share one small helper module (`common.js`) that centralises CSRF
handling, JSON fetching and debouncing. Search matches **titles, tags and
ingredient names**, so typing "chickpeas" finds the curry whose title never
mentions them.

Add to that a full JSON API with a deliberate status-code contract (`201` for a
genuine creation, `200` for a replacement, `400` for a bad body, `404` for
"not yours", `405` for the wrong method, `403` for a missing CSRF token), a
seeded, immediately demonstrable data set, and a 60-test suite, and the result
is substantially larger in both surface area and conceptual difficulty than any
problem set.

---

## What's contained in each file

### Project configuration

| Path | Purpose |
|---|---|
| `manage.py` | Standard Django entry point. |
| `mealplanner/settings.py` | Installed apps, SQLite database, templates dir, `STATICFILES_DIRS`, `MEDIA_URL`/`MEDIA_ROOT`, and the `LOGIN_URL` / `LOGIN_REDIRECT_URL` / `LOGOUT_REDIRECT_URL` triplet. |
| `mealplanner/urls.py` | Root URLconf: the admin, the `recipes` app, and — while `DEBUG` is on — the development media route for uploaded images. |
| `mealplanner/wsgi.py`, `mealplanner/asgi.py` | Generated server entry points. |

### The `recipes` app

| Path | Purpose |
|---|---|
| `recipes/models.py` | The seven models (`Tag`, `Recipe`, `Ingredient`, `Step`, `MealPlanEntry`, `ShoppingItem`) plus the week helpers `week_start_for()`, `week_days()` and the aggregation function `aggregate_shopping_list()`. |
| `recipes/forms.py` | `RecipeForm` (recipe fields, a comma-separated `tag_text` box, title and prep-time validation) and the `IngredientFormSet` / `StepFormSet` inline formsets built with `inlineformset_factory`. |
| `recipes/views.py` | Every HTML page view and every JSON API view, plus the ownership helpers `_owned_recipe()`, `recipe_query_for()` and `recipe_summary()`. |
| `recipes/urls.py` | Page routes at the top level, JSON endpoints namespaced under `/api/`. |
| `recipes/admin.py` | Admin registration with ingredient and step tabular inlines. |
| `recipes/tests.py` | The test suite (see the checklist below). |
| `recipes/migrations/0001_initial.py` | Initial schema, including the three `UniqueConstraint`s and the `(owner, -updated_at)` index. |
| `recipes/management/commands/seed.py` | `manage.py seed` — idempotent demo data: a user, eight recipes with real ingredient/step rows and tags, and a partially filled week. |

### Templates (`recipes/templates/recipes/`)

| Path | Purpose |
|---|---|
| `base.html` | Shared shell: skip link, responsive header/nav with the mobile toggle, flash messages, footer, and the `common.js` include. |
| `landing.html` | Logged-out marketing page describing the four headline features. |
| `login.html`, `register.html` | Authentication pages. Login is Django's `LoginView`; registration uses `UserCreationForm` and logs the new user straight in. |
| `dashboard.html` | Counts (recipes, favourites, meals planned, items still to buy), what is coming up this week, and recently added recipes. |
| `recipe_list.html` | Search panel, results grid and pagination; includes `_recipe_results.html`. |
| `_recipe_results.html` | The search bar, live-status line, results grid and pagination controls. Rendered server-side on first load so the page works without JavaScript. |
| `_recipe_card.html` | One recipe card. Shared markup contract with the client-side renderer in `recipe_search.js`. |
| `recipe_form.html` | The dynamic create/edit form: basics, then ingredient and step row groups, each with a hidden `empty_form` prototype for JavaScript to clone. |
| `recipe_detail.html` | Photo, ingredient list, ordered method, tag links, related recipes, and the "Add to planner" form. |
| `planner.html` | The 7-day × 4-slot grid, prev/next week navigation, the `data-recipes` index, and the `<dialog>` used for tap-to-add. |
| `shopping_list.html` | Aggregated list with checkboxes, a progress bar, and the "add your own item" form. |

### Static assets (`static/`)

| Path | Purpose |
|---|---|
| `css/styles.css` | The entire stylesheet: design tokens, layout, components, and the responsive breakpoints (nav collapses under 820 px, the planner restacks under 900 px). Includes a `prefers-reduced-motion` block. |
| `js/common.js` | Shared helpers: CSRF token, a `fetch` wrapper that never throws on 4xx, debounce, busy-state toggling, HTML escaping, and the responsive nav toggle. |
| `js/recipe_form.js` | Adds/removes ingredient and step rows; soft-deletes saved rows via the formset's `DELETE` checkbox; renumbers steps; runs courtesy client-side validation. |
| `js/recipe_search.js` | Debounced live search, favourites-only filter, pagination, and the client-side recipe card renderer. |
| `js/favourites.js` | Document-level delegation for every `[data-favourite]` button, so the list and detail pages share one implementation. |
| `js/planner.js` | HTML5 drag-and-drop (`dragstart` / `dragover` / `drop`), slot swapping, meal removal, and the add-meal dialog. |
| `js/shopping_list.js` | Tick persistence with rollback on failure, progress repainting, and adding manual items. |
| `js/recipe_plan_quickadd.js` | The "Add to planner" form on a recipe's detail page. |

### Documentation

| Path | Purpose |
|---|---|
| `README.md` | This file. |
| `DESIGN.md` | The data model, the aggregation rules, and the full API reference. |
| `requirements.txt` | `Django`, `Pillow` (for `ImageField`) and `tzdata` (so `zoneinfo` has a database on Windows). |
| `.gitignore` | Python, Django, media, editor and OS noise. |

---

## How to run the application

### 1. Install the dependencies

```bash
pip install -r requirements.txt
```

`Pillow` is required by `ImageField`; `tzdata` is listed because Windows ships
without the IANA time-zone database that `zoneinfo` looks for.

### 2. Create the database

From the directory containing `manage.py`:

```bash
python manage.py migrate
```

### 3. Create an account

Either register through the UI at `/register/`, or create a superuser for the
admin:

```bash
python manage.py createsuperuser
```

### 4. Load the demo data (recommended)

```bash
python manage.py seed
```

This creates the user **`demo`** with password **`demo12345`**, eight recipes
with full ingredient and step rows and tags, marks two as favourites, and fills
Monday to Wednesday of the current week (plus the following Friday's dinner) —
leaving the rest of the grid empty so you can see both states. It also generates
the shopping list for that week.

The command is idempotent: running it again rebuilds the demo user's recipes and
plan rather than duplicating them. Use `--username` / `--password` to change the
account, and `--no-plan` to seed recipes only.

### 5. Start the development server

```bash
python manage.py runserver
```

Then open <http://127.0.0.1:8000/>. Log in as `demo` / `demo12345` (or the
account you registered), and you will land on the dashboard.

### 6. Run the tests

```bash
python manage.py test
```

---

## Feature checklist

| Requirement | Where it is implemented | How it is verified |
|---|---|---|
| Registration, login, logout | `views.register`, `views.landing`; `django.contrib.auth` views wired in `recipes/urls.py`; `base.html` nav | `AccessControlTests.test_login_then_logout`, `.test_registration_creates_user_and_logs_in` |
| Per-user privacy enforced server-side on every read and write | `views._owned_recipe`, `views.recipe_query_for`, and `owner=request.user` filtering throughout `views.py` | `AccessControlTests` (all six isolation tests), `ShoppingListTests.test_other_users_ingredients_never_leak_in` |
| Recipe model: title, description, servings, prep time, image, tags | `models.Recipe`; `ImageField` upload to `media/recipe_images/`; `MEDIA_URL`/`MEDIA_ROOT` in settings; dev media route in `mealplanner/urls.py` | `RecipeCrudTests`, `models_test`-style assertions in `IngredientAndStepTests.test_prep_display_formats_hours` |
| Ingredients and steps as separate related models (not a blob) | `models.Ingredient`, `models.Step` with `position` ordering | `IngredientAndStepTests.test_ingredients_are_ordered_by_position`, `.test_steps_are_ordered_by_position` |
| Recipe CRUD | `recipe_create`, `recipe_detail`, `recipe_edit`, `recipe_delete` | `RecipeCrudTests` (create, blank-title rejection, update, delete, POST-only delete, cascade) |
| Dynamic form: add/remove ingredient and step rows with JavaScript, no reload | `static/js/recipe_form.js` + the `empty_form` prototypes in `recipe_form.html`; formsets in `forms.py` | `IngredientAndStepTests.test_edit_formset_deletes_a_row`; manual browser test |
| Clear server-side validation errors | `RecipeForm.clean_title`, `RecipeForm.clean_prep_minutes`, `MinValueValidator(0.01)` on `Ingredient.quantity`; errors rendered inline in `recipe_form.html` | `RecipeCrudTests.test_blank_title_is_rejected`, `.test_zero_quantity_ingredient_is_rejected` |
| Live AJAX search over title, tag and ingredient, without reload, paginated | `views.api_recipe_search`, `static/js/recipe_search.js` (250 ms debounce), `RECIPES_PER_PAGE = 6` | `SearchApiTests` (title, tag, ingredient, favourites, pagination, de-duplication, bad page) |
| Favourites toggled from the list and the detail page via `fetch`, persisted | `views.api_recipe_favourite`; `static/js/favourites.js` (delegated, so both pages share it) | `FavouriteTests` |
| 7-day planner with meal slots; assign a recipe to a slot | `views.planner`, `recipes/templates/recipes/planner.html`, `models.MealPlanEntry` | `PlannerApiTests.test_create_entry_returns_201`, `.test_second_recipe_in_same_slot_replaces_and_returns_200` |
| HTML5 drag-and-drop to move a meal between slots, persisted via `fetch` | `static/js/planner.js` (`dragstart`/`dragover`/`drop`) + `views.api_plan_move` | `PlannerApiTests.test_move_entry_to_an_empty_slot`, `.test_move_onto_occupied_slot_swaps`, `.test_unique_slot_constraint_holds_in_the_database` |
| Remove a planned meal | `views.api_plan_delete`; the ✕ button on each chip in `planner.js` | `PlannerApiTests.test_delete_entry` |
| Shopping list aggregated from the plan; same ingredient+unit combined, different units separate | `models.aggregate_shopping_list`; `views.shopping_list`, `views.api_shopping_list` | `ShoppingListTests.test_same_ingredient_and_unit_is_summed`, `.test_same_ingredient_different_units_stay_separate`, `.test_quantities_scale_with_planned_servings` |
| Items tickable with persisted state, no reload | `views.api_shopping_toggle`, `static/js/shopping_list.js` (rolls the checkbox back if the request fails) | `ShoppingListTests.test_toggle_persists_and_reports_progress` |
| JSON API with proper methods/status codes and CSRF on mutations | `views.py` API section; `static/js/common.js` sends `X-CSRFToken` | `SecurityTests` (403 without a token, 200 with one, 405 for wrong methods, 400 for malformed JSON) |
| Mobile-responsive UI, own CSS, no framework CDN | `static/css/styles.css`; nav collapses at 820 px; the planner restacks at 900 px and gains a `<dialog>` tap-to-add | Manual browser check at narrow widths |
| Seed demo data | `recipes/management/commands/seed.py` | `python manage.py seed` output (8 recipes, 9 planned meals, 46 shopping lines) |

---

## Additional information for the staff

**Ownership model.** `Recipe.owner` is the single source of truth.
`MealPlanEntry` and `ShoppingItem` carry their own `owner` FK as well, because
the planner and the shopping list are filtered by user far more often than they
are filtered by recipe; the denormalised column keeps those queries to one
indexed lookup. `_owned_recipe()` is the only way a view obtains a recipe, so
there is exactly one place where ownership is decided for HTML views — and the
API views use the same helper.

**Cross-user keys are prevented twice over.** `Tag` is `(owner, name)`-unique,
so a recipe can never be tagged with someone else's tag row. The plan and
shopping endpoints resolve their recipe with `_owned_recipe`, so posting a
foreign `recipe_id` returns `404` instead of attaching another user's recipe to
your plan. `AccessControlTests.test_api_ownership_isolation` covers the mutation
paths; `ShoppingListTests.test_other_users_ingredients_never_leak_in` covers the
read path.

**Aggregation is idempotent and re-runnable.** `GET /api/shopping/` and the
"Regenerate from plan" button both call `aggregate_shopping_list()`, which
upserts lines keyed on `(name, unit)` rather than appending. Tick state survives
regeneration, and hand-added lines are flagged `is_manual` so they survive too.
The `unique_shopping_line_per_week` constraint backs this up.

**Drag-and-drop safety.** The `unique_meal_slot_per_owner` constraint means a
slot can hold at most one meal. Moving onto an occupied slot swaps the two
entries inside a single transaction (the displaced entry is saved first, so the
constraint is never transiently violated), and the client redraws both affected
slots from the server's response. Nothing is ever lost to a drag.

**Progressive enhancement.** The recipe list renders its first page as HTML, so
search and pagination degrade to a normal page load if JavaScript is
unavailable. The planner's drag-and-drop has a button-and-dialog equivalent in
every slot, which is also what makes the planner usable on a phone. Every form
validates on the server regardless of what the client-side checks do.

**What is deliberately absent.** There is no unit conversion between `tbsp` and
`ml` (it needs a per-ingredient density), no recipe sharing between users (that
would make this a social network, which the spec rules out), and no
image-thumbnail pipeline (Django serves the uploaded original in development).

---

## AI use disclosure

Generative AI was used extensively to produce this project. The application code (models,
views, forms, templates, CSS, JavaScript, tests and the seed command) and this documentation
were written by an AI assistant working from the published CS50W final project specification,
then verified by running the checks recorded below. Any use of this work for course credit
should cite that assistance, as CS50's academic honesty policy requires.

---

## Verification

The commands below were run from the project root.

| Command | Result |
|---|---|
| `python manage.py check` | `System check identified no issues (0 silenced).` |
| `python manage.py makemigrations` | Created `recipes/migrations/0001_initial.py`. |
| `python manage.py migrate` | Applies all 18 migrations cleanly from an empty database (the `db.sqlite3` file was deleted and rebuilt while preparing this project). |
| `python manage.py seed` | `Created user "demo"… Seeded 8 recipes with ingredients, steps and tags. Planned 9 meals for the week of 2026-11-30 and generated 46 shopping-list lines.` |
| `python manage.py test` | `Ran 60 tests in 206.841s` — `OK` |

### Test suite summary

`manage.py test` reports **60 tests, all passing**. The suite is organised as:

| Class | Tests | Covers |
|---|---|---|
| `AccessControlTests` | 9 | Anonymous redirects on every page and API endpoint, login/logout, registration, 404 (not 403) for another user's recipe, cross-user API mutation attempts, and search never leaking another user's recipes. |
| `RecipeCrudTests` | 7 | Create with ingredients/steps/tags, blank-title rejection, zero-quantity rejection, tag replacement on update, delete, POST-only delete, cascade delete. |
| `IngredientAndStepTests` | 5 | `position` ordering for both related models, `Decimal` quantity display, `prep_display` formatting, and deleting an ingredient row through the formset's `DELETE` checkbox. |
| `SearchApiTests` | 8 | Matching on title, tag and ingredient name; empty results; favourites filter; pagination across two pages; de-duplication when a recipe matches more than one field; `400` for a bad page number. |
| `FavouriteTests` | 4 | Toggle persists, explicit value is idempotent, per-user favourite count, `405` on `GET`. |
| `PlannerApiTests` | 9 | `201` on create, `200` + `replaced` on overwrite, `404` for a foreign recipe id, `400` for an invalid slot, move to an empty slot, swap on an occupied slot, `400` for a bad date, delete, and the database-level unique-slot constraint. |
| `ShoppingListTests` | 13 | Monday normalisation, same ingredient+unit summed, different units kept separate, serving scaling up and down, week scoping, regeneration dropping stale lines, preserving manual lines, no cross-user leakage, API get, tick persistence, manual add merging, and rejection of bad quantities. |
| `SecurityTests` | 4 | `403` without a CSRF token and `200` with one on a live mutation, `405` for `GET` on every plan mutation, `400` for a malformed JSON body, and HTML escaping of hostile recipe content. |

### Route smoke test

The development server was started on port 8005 and each route was fetched with
`Invoke-WebRequest` (and `curl.exe` for the cases where the redirect must not be
followed). Observed results:

| Request | Status |
|---|---|
| `GET /` (landing) | `200` |
| `GET /login/` | `200` |
| `GET /register/` | `200` |
| `GET /static/css/styles.css` | `200` |
| `GET /recipes/` (anonymous, redirect not followed) | `302` → `/login/?next=/recipes/` |
| `GET /planner/` (anonymous, redirect not followed) | `302` → `/login/?next=/planner/` |
| `GET /api/shopping/` (anonymous, redirect not followed) | `302` → `/login/?next=/api/shopping/` |
| `POST /login/` as `demo` | `200`, dashboard renders `Hello, demo` |
| `GET /dashboard/` | `200` |
| `GET /recipes/` (authenticated) | `200` |
| `GET /recipes/1/` (authenticated) | `200` |
| `GET /recipes/new/` (authenticated) | `200` |
| `GET /planner/` (authenticated) | `200` |
| `GET /shopping/` (authenticated) | `200` |
| `GET /api/recipes/search/?q=chick` | `200`, `{"ok": true, "query": "chick", …, "count": 2, …}` |
| `GET /api/shopping/` (authenticated) | `200`, `{"ok": true, "week_start": "2026-11-30", …, "count": 46, …}` |
| `POST /api/recipes/1/favourite/` **without** a CSRF header | `403` |
| `POST /api/recipes/1/favourite/` **with** a CSRF header | `200`, `{"ok": true, "is_favourite": false, …}` |


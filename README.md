# CS50W — all problem sets + final project

Complete implementations of every project in **CS50's Web Programming with Python and
JavaScript** (<https://cs50.harvard.edu/web/>), each one in its own self-contained folder.

Built from scratch — no CS50 distribution code was copied. Every project is scaffolded with
`django-admin startproject` / `manage.py startapp` and written to satisfy the published
specification for that project.

---

## شروع سریع (فارسی)

هر پروژه در پوشهٔ جداگانهٔ خودش است. برای اجرای هر کدام:

```bash
cd project2-commerce
pip install -r requirements.txt
python manage.py migrate
python manage.py runserver 8002
```

سپس در مرورگر `http://127.0.0.1:8002` را باز کنید.

- حساب‌های دمو در جدول پایین آمده است.
- پروژهٔ ۰ هیچ وابستگی ندارد؛ کافی است `index.html` را در مرورگر باز کنید.

---

## What is here

| Folder | CS50W project | Stack | Tests | Port |
| --- | --- | --- | ---: | ---: |
| [`project0-search`](project0-search) | Project 0 — Search | HTML5 + CSS | — | static |
| [`project1-wiki`](project1-wiki) | Project 1 — Wiki | Django + markdown2 | **53** | 8001 |
| [`project2-commerce`](project2-commerce) | Project 2 — Commerce | Django + SQLite | **40** | 8002 |
| [`project3-mail`](project3-mail) | Project 3 — Mail | Django + vanilla JS SPA | **31** | 8003 |
| [`project4-network`](project4-network) | Project 4 — Network | Django + vanilla JS | **62** | 8004 |
| [`final-project`](final-project) | Final Project — Recipe Box + Meal Planner | Django + vanilla JS | **60** | 8005 |

**246 automated tests pass in total.** Each project also has a `README.md` with a checklist
mapping every requirement in its specification to the file, view or URL that implements it.

### The projects in one line each

- **Search** — a Google front end: three pages (regular, image, advanced search) whose forms
  submit real `GET` requests to Google with the correct query parameters.
- **Wiki** — a Markdown encyclopedia stored on the filesystem: entry pages, index, search,
  create, edit, and random page, with hard path-traversal protection.
- **Commerce** — an eBay-style auction site: listings, categories, bids, comments, a
  watchlist, and auction closing with winner determination.
- **Mail** — a single-page email client: one HTML page whose JavaScript drives a full JSON API
  (`GET`/`POST`/`PUT`) for composing, reading, archiving and replying — no page reloads.
- **Network** — a Twitter-style social network: posts, likes, follows, profiles and
  server-driven pagination, all mutated through `fetch` without reloading.
- **Recipe Box + Meal Planner** — recipes with separate ingredient/step tables, live search,
  favourites, a 7-day drag-and-drop planner, and an automatically aggregated shopping list.

---

## Setup

Each Django project is independent. From inside a project folder:

```bash
python -m venv .venv
# Windows:  .venv\Scripts\activate
# macOS/Linux:  source .venv/bin/activate
pip install -r requirements.txt
python manage.py migrate
python manage.py runserver 8002       # use the port from the table above
```

### Tested versions

Django 6.1.4 · Python 3.14 · markdown2 2.5.6 · Pillow 13.0.0 · tzdata 2026.6

---

## Demo data and logins

Most projects ship a seeding command so the app is not empty on first run.

| Project | Seed command | Demo accounts |
| --- | --- | --- |
| Wiki | entries ship in `entries/` | *no accounts needed* |
| Commerce | `manage.py seed_demo` | `alice`, `bob`, `carol` / `commerce123` |
| Mail | *register your own* | — |
| Network | `manage.py seed_demo --reset` | `demo`, `alice`, `bob`, `carol`, `dave` / `network123` |
| Final Project | `manage.py seed` | `demo` / `demo12345` |

Commerce and Network also expose a Django admin superuser (`admin` / `admin12345`) for local
development. **Change these before any real use:**

```bash
python manage.py changepassword admin
```

Every `db.sqlite3` is listed in its project's `.gitignore`, so the demo databases stay local
and are never committed. To rebuild one from scratch, delete it and re-run `migrate` + the
seed command.

---

## Verification

Each project was checked independently:

| Check | Result |
| --- | --- |
| `manage.py check` | clean, 0 issues, in all five Django projects |
| `manage.py makemigrations --check --dry-run` | `No changes detected` — no model drift |
| `manage.py migrate` from an empty database | all migrations apply cleanly |
| `manage.py test` | 53 + 40 + 31 + 62 + 60 = **246 tests, all passing** |
| Live route smoke tests | dev server booted per project, key routes returned the expected 200/302/401/403/404 |

Behaviour that the tests specifically pin down, beyond the happy path:

- **Wiki** — path traversal (`../../secret`) cannot read or write outside `entries/`;
  Markdown is rendered with `safe_mode="escape"`, so literal `<script>` in an entry is escaped.
- **Commerce** — a bid below the current highest is rejected even under concurrency
  (`select_for_update()` re-check inside `transaction.atomic()`); only the owner can close an
  auction; anonymous users are blocked server-side from bidding, watching and commenting.
- **Mail** — one user can never read or modify another user's email (returns 404); every API
  route requires authentication.
- **Network** — editing another user's post is refused; self-follow is blocked by a database
  constraint; every mutation endpoint is CSRF-protected.
- **Final Project** — user A cannot read or mutate user B's recipes or plan; the shopping list
  merges the same ingredient *and* unit while deliberately keeping different units apart.

---

## Academic honesty

These are original implementations written by me. CS50W's own distribution code was not
copied; the projects were built from the published specifications. If you submit any of this
for the course, make sure the work genuinely reflects your own understanding — that is what
the course's academic honesty policy requires.

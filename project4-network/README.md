# Network — CS50W Project 4

A small Threads-like social network built with Django and vanilla JavaScript.
Users register, sign in, write text posts, follow each other and like posts.
Every interaction that changes data happens over `fetch()` against a JSON API,
so the page never reloads.

Built from scratch (no CS50 distribution code) for CS50's *Web Programming with
Python and JavaScript*, Project 4.

---

## Features

| Area | What it does |
| --- | --- |
| **New Post** | Signed-in users post from the top of the "All Posts" page. The text goes to `POST /api/posts` with `fetch`, and the returned post is inserted into the DOM immediately. |
| **All Posts** | Every post, newest first, ten per page, with author, content, timestamp and like count. |
| **Pagination** | Previous / Next buttons fetch the requested page as JSON and replace the list — no reload. |
| **Profile** | `/users/<username>` shows follower count, following count and that user's posts, newest first. |
| **Follow / Unfollow** | A signed-in user sees the button on *other* people's profiles only; it toggles over `fetch` and the follower count updates live. |
| **Following** | `/following` shows posts from the people you follow, newest first, paginated, signed-in users only. |
| **Edit Post** | "Edit" on your own post swaps the content for a `textarea`; "Save" sends `PATCH /api/posts/<id>`. Ownership is enforced on the server (403 for anyone else). |
| **Like / Unlike** | `PUT /api/posts/<id>/like` toggles the like, updates the count and flips the button between *Like* and *Unlike*. |
| **Auth** | Register, log in, log out. |
| **Demo data** | Migration `0002` seeds 5 users, 24 posts, 48 likes and 12 follows so pagination and the Following feed are demonstrable on first run. |

---

## Setup

Requires Python 3.12+ (developed on 3.14 with Django 6.1.4).

```bash
cd project4-network

python -m pip install -r requirements.txt

python manage.py migrate          # creates db.sqlite3 and seeds the demo data
python manage.py runserver 8004   # then open http://127.0.0.1:8004/
```

On Windows, if `python` is not on your PATH, use the full path to the interpreter
you installed Django into (for example `.venv\Scripts\python.exe`).

### Demo accounts

`manage.py migrate` seeds these accounts. **Every demo account uses the
password `network123`.**

| Username | Notes |
| --- | --- |
| `demo` | 4 posts; follows alice, bob and carol — good for demoing the Following feed |
| `alice` | 6 posts |
| `bob` | 5 posts |
| `carol` | 6 posts |
| `dave` | 3 posts, follows carol and demo |

24 posts in total, so the first page shows 10, the second 10 and the third 4 — the
Previous/Next buttons are exercised immediately.

To rebuild the demo data at any time:

```bash
python manage.py seed_demo --reset
```

### Creating a superuser

```bash
python manage.py createsuperuser
# then visit http://127.0.0.1:8004/admin/
```

For a non-interactive setup (CI, scripts) you can use either:

```bash
python manage.py ensure_superuser                       # admin / admin12345
python manage.py ensure_superuser --username root --password s3cret
```

### Running the tests

```bash
python manage.py check
python manage.py test
```

---

## Specification checklist

| # | Requirement (CS50W spec) | Implemented in |
| --- | --- | --- |
| 1 | **Models**: built-in-style `User`, `Post` (author, content, timestamp, like count) and `Follow` (follower, following); likes as their own model | `network/models.py` — `User`, `Post` (with `like_count()`), `Like` (unique per user+post), `Follow` |
| 2 | **New Post**: text area + button, saved with a JavaScript `fetch` POST that returns the new post as JSON, added to the DOM without a reload | Template: `network/templates/network/index.html` (composer), partial `_feed.html` (`<template id="post-template">`). JS: `createPost()` in `static/network/app.js`. API: `POST /api/posts/create` → `views_api.post_create` (`network/urls.py` name `api_post_create`) |
| 3 | **All Posts**: every post, newest first, with username, content, timestamp and like count | `views.index` + `network/templates/network/_post.html`; ordering from `Post.Meta.ordering` |
| 4 | **Profile Page**: follower count, following count, all that user's posts newest first | `views.profile` → `network/templates/network/profile.html`; counts via `User.follower_count()` / `User.following_count()` |
| 4b | Follow / Unfollow button for signed-in users, works over JavaScript, hidden on your own profile | `#follow-button` in `profile.html`; `toggleFollow()` in `app.js`; `PUT /api/users/<username>/follow` → `views_api.follow_toggle`; server also refuses self-follows (`400`) |
| 5 | **Following**: posts from followed users only, newest first | `views.following` → `network/templates/network/following.html`; `@login_required`, so anonymous users are redirected to the login page |
| 6 | **Pagination**: 10 per page, Previous / Next without a full page reload, backed by an API returning JSON | `views.paginate_posts` / `views.page_payload` (Django `Paginator`, `POSTS_PER_PAGE = 10`); `loadPage()` and `updatePager()` in `app.js`; JSON sources: `GET /api/posts?page=N` and any feed with `?format=json` |
| 7 | **Edit Post**: inline `textarea`, `fetch` save, no reload, server-side ownership check | `startEdit()` / `saveEdit()` / `cancelEdit()` in `app.js`; `PATCH` **and** `PUT /api/posts/<id>` → `views_api.post_detail` (403 unless you are the author; 401 when anonymous) |
| 8 | **Like / Unlike**: toggle over `fetch`, count updates immediately, no button when signed out | `toggleLike()` / `setLiked()` / `setLikeCount()` in `app.js`; `PUT /api/posts/<id>/like` → `views_api.post_like_toggle`; anonymous viewers get a static "Likes: N" label instead of the button (`_post.html`) |
| 9 | **Authentication**: login, logout, registration | `views.login_view`, `views.logout_view`, `views.register`; templates `login.html`, `register.html`; routes `/login`, `/logout`, `/register` |
| 10 | **Base template with navigation** reflecting sign-in state, plus clean CSS | `network/templates/network/layout.html` (All Posts, Following, New Post, Profile, Log in / Register / Log out, "Signed in as @user"); `static/network/styles.css` (hand-written, no framework) |
| 11 | **Seed demo data** so pagination and following are demonstrable on first run | `network/demo_data.py` used by migration `network/migrations/0002_seed_demo_data.py` and by `python manage.py seed_demo [--reset]` — 5 users, 24 posts, 48 likes, 12 follows |
| — | Mutation endpoints are CSRF-protected and permission-checked | `CsrfViewMiddleware` is enabled (`project4/settings.py`); `app.js` sends the `csrftoken` cookie in the `X-CSRFToken` header (every page renders `{% csrf_token %}` so the cookie always exists); `api_login_required` answers **401** instead of redirecting for anonymous API calls; ownership is checked in `views_api.post_detail`; covered by `CsrfTests` and the API test classes in `network/tests.py` |

---

## API routes

All mutation endpoints are CSRF-protected (send the `csrftoken` cookie back in
the `X-CSRFToken` header) and require a signed-in user. A request with no CSRF
token is rejected with **403** by the CSRF middleware before it reaches the
view; once past that, an unauthenticated caller receives **401** and an
authenticated caller acting on somebody else's resource receives **403**.

| Method | Route | Purpose | Success | Errors |
| --- | --- | --- | --- | --- |
| `GET` | `/api/posts?page=N[&feed=following]` | One page of posts (10) as JSON, newest first. Public; `feed=following` needs a signed-in user | `200` `{page, num_pages, page_size, count, has_next, has_previous, next_page, previous_page, posts[]}` | `401` anonymous + `feed=following` |
| `POST` | `/api/posts/create` | Create a post from `{"content": "..."}` | `201` serialised post | `400` empty/too long/malformed JSON, `401` anonymous, `403` missing CSRF |
| `PATCH` / `PUT` | `/api/posts/<id>` | Edit your own post | `200` serialised post | `400`, `401`, `403` not the author, `404` unknown post, `405` wrong method |
| `GET` | `/api/posts/<id>/likes` | Current like count for a post | `200` `{id, like_count, liked}` | `401`, `404` |
| `PUT` (also `POST`/`PATCH`/`DELETE`) | `/api/posts/<id>/like` | Toggle like / unlike | `200` `{id, liked, like_count}` | `401`, `404` |
| `GET` | `/api/users/<username>` | Profile counters (public) | `200` `{username, follower_count, following_count, post_count, is_following, is_self}` | `404` |
| `PUT` (also `POST`/`PATCH`/`DELETE`) | `/api/users/<username>/follow` | Toggle follow / unfollow | `200` `{username, following, follower_count, following_count}` | `400` self-follow, `401`, `404` |

### Page routes

| Route | View | Notes |
| --- | --- | --- |
| `/` | `views.index` | All Posts + composer; `?page=N`, `?format=json` |
| `/following` | `views.following` | Following feed; login required |
| `/users/<username>` | `views.profile` | Profile page; `?page=N`, `?format=json` |
| `/login`, `/logout`, `/register` | `views.*` | Authentication |
| `/admin/` | Django admin | Optional |

Post JSON shape:

```json
{
  "id": 12,
  "author": "alice",
  "author_id": 2,
  "content": "Hello, network!",
  "timestamp": "2026-12-04T10:30:00+00:00",
  "like_count": 3,
  "liked": false,
  "is_owner": true
}
```

---

## Project layout

```
project4-network/
├── manage.py
├── requirements.txt
├── db.sqlite3                 # created by migrate (git-ignored)
├── project4/                  # Django project package
│   ├── settings.py            # AUTH_USER_MODEL, SQLite, POSTS_PER_PAGE
│   ├── urls.py
│   ├── asgi.py / wsgi.py
├── network/                   # the app
│   ├── models.py              # User, Post, Like, Follow
│   ├── views.py               # HTML pages + pagination helpers
│   ├── views_api.py           # JSON API used by fetch()
│   ├── urls.py                # page + API routes
│   ├── admin.py
│   ├── demo_data.py           # demo users/posts/likes/follows
│   ├── tests.py               # 62 tests: API, pagination, profiles, CSRF, models
│   ├── migrations/
│   │   ├── 0001_initial.py
│   │   └── 0002_seed_demo_data.py
│   ├── management/commands/
│   │   ├── seed_demo.py       # rebuild demo data
│   │   └── ensure_superuser.py
│   └── templates/network/
│       ├── layout.html        # base template + navigation
│       ├── index.html         # All Posts
│       ├── following.html
│       ├── profile.html
│       ├── login.html
│       ├── register.html
│       ├── 404.html
│       ├── _feed.html         # feed + pager + <template> for JS
│       └── _post.html         # one server-rendered post card
└── static/network/
    ├── app.js                 # all fetch() behaviour
    └── styles.css
```

---

## Notes on security

* **Ownership is checked in the database, never in the browser.** `post_detail`
  compares `post.author_id` with the session user before saving, so hiding the
  Edit button is only a convenience.
* **CSRF** — every mutating request from `app.js` goes through one `api()` helper
  that attaches the `X-CSRFToken` header, read from the `csrftoken` cookie (with
  the hidden input Django renders in `layout.html` as a fallback). Every page
  therefore sets that cookie. The order of defences is:

  1. `CsrfViewMiddleware` rejects a mutation without a valid token → **403**;
  2. `api_login_required` rejects a signed-out caller → **401** (never a
     redirect: an API client cannot follow one usefully);
  3. `post_detail` rejects a signed-in caller who is not the author → **403**;
  4. only then is the write performed.

* **XSS** — client-rendered posts are built with `textContent`, never
  `innerHTML`, so a post containing markup is displayed literally.
* **No self-follow** — rejected by `follow_toggle` (HTTP 400) and by a
  `CheckConstraint` on the `Follow` model.
* **Likes are unique** — a `UniqueConstraint` on `(user, post)` makes double
  counting impossible even under a race.

---

## Verifying by hand

```bash
python manage.py check          # System check identified no issues (0 silenced).
python manage.py test           # Ran 62 tests ... OK
python manage.py runserver 8004
```

Then, with the server running:

```powershell
Invoke-WebRequest http://127.0.0.1:8004/                       # 200  All Posts
Invoke-WebRequest http://127.0.0.1:8004/users/alice           # 200  profile
Invoke-WebRequest http://127.0.0.1:8004/login                 # 200  login form
Invoke-WebRequest 'http://127.0.0.1:8004/api/posts?page=1'     # 200  JSON, 10 posts
Invoke-WebRequest http://127.0.0.1:8004/following             # 302  -> /login (anonymous)
```


---

## AI use disclosure

Generative AI was used extensively to produce this project. The application code and this documentation were written by an AI assistant working from the published CS50W Project 4 (Network) specification, then verified by running the checks recorded above. Any use of this work for course credit should cite that assistance, as CS50's academic honesty policy requires.

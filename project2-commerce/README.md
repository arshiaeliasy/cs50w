# Commerce — CS50W Project 2

An eBay-style auction site built with Django. Signed-in users can post listings,
bid on other people's listings, comment, keep a watchlist, and close their own
auctions when they are ready to sell.

This is an original implementation: the project was scaffolded with
`django-admin startproject` / `manage.py startapp` rather than CS50's
distribution code.

---

## Features

- **Active listings page** — every open listing with photo, title, description
  and current price.
- **Listing page** — full details, current price, seller, bid history, comments,
  and the bid / watchlist / close controls.
- **Selling** — create a listing with a title, description, starting bid,
  optional image URL and optional category.
- **Bidding** — bids must be at least the starting bid and strictly greater than
  the current highest bid. The rules are enforced server-side.
- **Watchlist** — add or remove any listing; a dedicated page collects them.
- **Closing** — the seller can close an auction; the highest bidder becomes the
  winner, and the winner is told so on the page.
- **Comments** — signed-in users can comment; comments show the author's name.
- **Categories** — browse all categories, then the active listings inside one.
- **Django admin** — listings, bids, comments, categories and users are all
  registered for staff management.
- **Demo data** — a management command seeds categories, users, listings, bids,
  comments and watchlist entries.

---

## Requirements

- Python 3.14+
- Django 6.1
- `tzdata` on Windows (supplies the IANA time-zone database)

---

## Setup

From this folder (the Django project root, the one containing `manage.py`):

```bash
python -m pip install -r requirements.txt

python manage.py migrate
python manage.py seed_demo        # optional: demo content
python manage.py createsuperuser  # optional: admin access
python manage.py runserver
```

Then open <http://127.0.0.1:8000/>.

### Demo accounts

`seed_demo` creates three users, all with the password **`commerce123`**:

| Username | Role in the demo data                        |
| -------- | -------------------------------------------- |
| `alice`  | Sells the keyboard and the books; watching two listings |
| `bob`    | Sells the mugs and the watercolour            |
| `carol`  | Sells the leather cover and the compass       |

Two listings (the watercolour and the chess set) are seeded as **already
closed**, so the winner view can be inspected without closing anything by hand.

### Admin

Create a superuser and visit `/admin/`:

```bash
python manage.py createsuperuser
```

A superuser named **`admin`** (password **`admin12345`**) has already been created
in the bundled `db.sqlite3` so the admin interface can be inspected immediately.
Change or remove this account before using the project anywhere real:

```bash
python manage.py changepassword admin
```

---

## Running the tests

```bash
python manage.py test
```

The suite in `auctions/tests.py` covers listing-creation validation, bid
rejection and acceptance, auction closing and winner determination, watchlist
add/remove, comment posting, and the anonymous-user access rules.

---

## Project layout

```
project2-commerce/
├── manage.py
├── requirements.txt
├── commerce/                 # project package
│   ├── settings.py           # includes AUTH_USER_MODEL = 'auctions.User'
│   └── urls.py               # /admin/ + include('auctions.urls')
├── auctions/                 # the single app
│   ├── models.py             # User, Category, Listing, Bid, Comment
│   ├── views.py              # all views, with the access rules
│   ├── forms.py              # ListingForm, BidForm, CommentForm
│   ├── urls.py               # all routes
│   ├── admin.py              # admin registrations
│   ├── tests.py              # the test suite
│   ├── management/commands/seed_demo.py
│   └── templates/auctions/   # layout.html + one template per page
└── static/auctions/styles.css
```

---

## URL map

| Name                        | Path                              | View                      |
| --------------------------- | --------------------------------- | ------------------------- |
| `auctions:index`            | `/`                               | `index`                   |
| `auctions:login`            | `/login`                          | `login_view`              |
| `auctions:logout`           | `/logout`                         | `logout_view`             |
| `auctions:register`         | `/register`                       | `register`                |
| `auctions:create_listing`   | `/create`                         | `create_listing`          |
| `auctions:listing`          | `/listing/<id>`                   | `listing_view`            |
| `auctions:place_bid`        | `/listing/<id>/bid` (POST)        | `place_bid`               |
| `auctions:close_listing`    | `/listing/<id>/close` (POST)      | `close_listing`           |
| `auctions:add_comment`      | `/listing/<id>/comment` (POST)    | `add_comment`             |
| `auctions:toggle_watchlist` | `/listing/<id>/watch` (POST)      | `toggle_watchlist`        |
| `auctions:watchlist`        | `/watchlist`                      | `watchlist_view`          |
| `auctions:categories`       | `/categories`                     | `categories_view`         |
| `auctions:category`         | `/categories/<id>`                | `category_view`           |
| Django admin                | `/admin/`                         | `admin.site.urls`         |

---

## Spec checklist

| # | Requirement | Where it lives |
| - | ----------- | -------------- |
| 1 | **Models** — listings, bids, comments (plus categories and users) | `auctions/models.py`: `Listing`, `Bid`, `Comment`, `Category`, `User`. The watchlist is `Listing.watchers` (M2M to `User`). |
| 2 | **Create Listing** — title, description, starting bid, optional image URL and category | `ListingForm` in `auctions/forms.py`; view `create_listing` (`auctions/views.py`); route `auctions:create_listing` (`/create`); template `auctions/create_listing.html` |
| 2a | Validation errors for bad input (non-numeric / negative starting bid) | `ListingForm.clean_starting_bid` plus the `DecimalField`/`MinValueValidator` on `Listing.starting_bid`; errors rendered in `create_listing.html`. Covered by `CreateListingTests` |
| 3 | **Active Listings Page** — title, description, current price, photo | `index` view; `auctions/index.html` + the `_listing_card.html` partial; `Listing.current_price` |
| 4 | **Listing Page** — all details and current price | `listing_view`; `auctions/listing.html`; route `auctions:listing` (`/listing/<id>`) |
| 4a | Watchlist add/remove from the listing page | `toggle_watchlist` view; `auctions:toggle_watchlist` (`/listing/<id>/watch`, POST); buttons in `listing.html` |
| 4b | Bid, with "at least starting bid" and "greater than any other bid" errors | `BidForm.clean_amount`; `place_bid` re-checks inside a transaction; error messages surface through `django.contrib.messages` |
| 4c | Seller can close the auction; highest bidder wins and the listing is no longer active | `close_listing` view (owner-checked, sets `is_active=False`); `auctions:close_listing` (`/listing/<id>/close`, POST) |
| 4d | A signed-in winner is told they won on a closed listing page | `listing_view` computes `user_won`; the closed-auction block in `listing.html` |
| 4e | Comments displayed with the commenter's name | `add_comment` view; `CommentForm`; the comments section of `listing.html` (`{{ comment.author.username }}`) |
| 5 | **Watchlist page** | `watchlist_view`; `auctions/watchlist.html`; route `auctions:watchlist` (`/watchlist`); nav link "My watchlist" in `layout.html` |
| 6 | **Categories** — list of all categories, each showing only its active listings | `categories_view` (`/categories`) and `category_view` (`/categories/<id>`); templates `categories.html` and `category.html` |
| 7 | **Django Admin** — view/add/edit/delete listings, comments and bids | `auctions/admin.py`: `ListingAdmin` (with `BidInline`, `CommentInline`), `BidAdmin`, `CommentAdmin`, `CategoryAdmin`, `AuctionUserAdmin` |
| 8 | **Server-side access rules** — only signed-in users may create, bid, comment, watchlist | `@login_required` on `create_listing`, `place_bid`, `add_comment`, `toggle_watchlist`, `close_listing`, `watchlist_view`; `close_listing` additionally checks ownership. Covered by `CreateListingTests.test_login_required`, `BiddingTests.test_anonymous_user_cannot_bid`, `CommentTests.test_anonymous_user_cannot_comment`, `WatchlistTests.test_anonymous_user_cannot_use_watchlist` |
| 9 | **Base template with adaptive nav + auth** | `auctions/templates/auctions/layout.html` (`{% if user.is_authenticated %}`); `login.html`, `logout_view`, `register.html` |
| 10 | **Demo data on first run** | `auctions/management/commands/seed_demo.py` (`python manage.py seed_demo`) |

---

## Notes on the bid rules

`Listing.current_price` is the highest bid when one exists, otherwise the
starting bid. `Listing.minimum_bid()` returns the smallest acceptable next bid:
the starting bid if nobody has bid, otherwise the top bid plus one cent.

`BidForm.clean_amount` applies both rules. Because a client can never be
trusted, `place_bid` re-validates the amount against a freshly locked row
(`select_for_update` inside `transaction.atomic()`) before inserting the `Bid`,
and it refuses bids outright when `listing.is_active` is `False`.

---

## AI use disclosure

Generative AI was used extensively to produce this project. The application code and this documentation were written by an AI assistant working from the published CS50W Project 2 (Commerce) specification, then verified by running the checks recorded above. Any use of this work for course credit should cite that assistance, as CS50's academic honesty policy requires.

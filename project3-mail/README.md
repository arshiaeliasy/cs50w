# Mail

A single-page email client built with Django and vanilla JavaScript, written for
CS50W **Project 3 (Mail)**.

The whole application is **one HTML page**. Navigating between the Inbox, Sent
and Archived mailboxes, opening an email, and composing or replying all happen
without a page reload: `mail/static/mail/inbox.js` fetches JSON from a Django
API and rewrites the DOM. Mail is stored entirely in the local database - no
message ever leaves the application.

---

## Features

| Area | What it does |
| --- | --- |
| **Inbox** | Emails you received and have not archived, newest first. |
| **Sent** | Every email you sent. |
| **Archived** | Emails you received and archived. |
| **Read state** | Opening an email marks it read. Unread mail is white and bold; read mail is grey and muted. |
| **Compose** | "Compose" opens a blank form; on success the app shows *Email sent successfully* and loads the Sent mailbox. |
| **Archive / Unarchive** | Available while viewing received mail, and as a shortcut button in the Inbox and Archived listings. |
| **Reply** | Pre-fills the recipient with the original sender, the subject with a `Re: ` prefix (never doubled), and quotes the original message. |
| **Accounts** | Register, log in, log out. A user only ever sees their own mail - enforced server-side on every route. |

---

## Requirements

* Python 3.10+ (developed on Python 3.14.2)
* Django 6.1.4
* `tzdata` (needed for `USE_TZ=True` on Windows)

---

## Setup

From this directory (the Django project root, the one containing `manage.py`):

```bash
# 1. (Recommended) create and activate a virtual environment
python -m venv .venv
# Windows
.venv\Scripts\activate
# macOS / Linux
source .venv/bin/activate

# 2. Install dependencies
pip install -r requirements.txt

# 3. Create the database schema
python manage.py makemigrations mail
python manage.py migrate

# 4. Start the development server
python manage.py runserver
```

Then open <http://127.0.0.1:8000/> in your browser. You will be redirected to
the login page; click **Register** to create an account. Any email address works
(nothing is actually sent), for example `alice@example.com`.

Run on another port with:

```bash
python manage.py runserver 8003
```

### Create a superuser

The Django admin at `/admin/` is handy for inspecting the emails in the
database:

```bash
python manage.py createsuperuser
```

Then visit <http://127.0.0.1:8000/admin/> and sign in. Registered emails appear
under **Mails → Emails**.

### Running the tests

```bash
python manage.py check     # system check
python manage.py test      # 31 tests covering the API and authentication
```

### End-to-end smoke test (optional)

`mail/live_smoke_test.py` drives a **running** server over real HTTP with the
standard library only, exercising all four API routes plus authentication and
cross-user permissions. It needs two accounts to exist, so seed them first:

```python
# in `python manage.py shell`
from django.contrib.auth.models import User
for name in ("alice", "bob", "carol"):
    User.objects.get_or_create(username=name, defaults={"email": f"{name}@example.com"})
```

Then, with `python manage.py runserver 8003` running in another terminal:

```bash
python mail/live_smoke_test.py
```

Expected final line: `RESULT: 47/47 checks passed`. Adjust `BASE`, `USERNAME`
and `PASSWORD` at the top of the file if you use different values.

---

## Project layout

```
project3-mail/
├── manage.py
├── requirements.txt
├── .gitignore
├── README.md
├── db.sqlite3                      # created by `migrate` (git-ignored)
├── project3/                       # project configuration
│   ├── settings.py
│   ├── urls.py                     # includes mail.urls
│   ├── asgi.py
│   └── wsgi.py
└── mail/                           # the single app
    ├── models.py                   # Email model
    ├── views.py                    # SPA shell, auth, and the JSON API
    ├── forms.py                    # RegisterForm
    ├── urls.py                     # routes (mail app namespace: "mail")
    ├── admin.py
    ├── tests.py                    # API + auth tests
    ├── live_smoke_test.py          # optional end-to-end HTTP smoke test
    ├── migrations/0001_initial.py
    ├── templates/
    │   ├── base.html
    │   ├── mail/index.html         # the ONE page of the SPA
    │   └── registration/
    │       ├── login.html
    │       └── register.html
    └── static/mail/
        ├── inbox.js                # the entire client: fetch + DOM updates
        └── styles.css
```

---

## API

All four routes require an authenticated session. Unauthenticated requests are
redirected to the login page by Django's `login_required`, and the caller's own
identity - never a value from the request - decides which emails are visible.
The client sends its CSRF token in an `X-CSRFToken` header (read from a
`<meta name="csrf-token">` tag rendered into the page), so cross-site requests
are still rejected with a 403.

| Route | Method | Success | Errors |
| --- | --- | --- | --- |
| `/emails/<mailbox>` | `GET` | `200` + JSON array of emails, newest first | `404 {"error": "Invalid mailbox."}` |
| `/emails/<email_id>` | `GET` | `200` + JSON object for one email | `404 {"error": "Email not found."}` (missing **or** not yours) |
| `/emails` | `POST` | `201 {"message": "Email sent successfully."}` | `400 {"error": "At least one recipient required."}`, `400 {"error": "User with email X does not exist."}` |
| `/emails/<email_id>` | `PUT` | `200` + the updated email | `404 {"error": "Email not found."}` (not yours), `400` for a malformed body or for `read`/`archived` on your own sent mail |

`<mailbox>` is one of `inbox`, `sent`, `archive`. An email serialises as:

```json
{
  "id": 100,
  "sender": "foo@example.com",
  "recipients": ["bar@example.com"],
  "subject": "Hello!",
  "body": "Hello, world!",
  "timestamp": "Jan 2 2020, 12:00 AM",
  "read": false,
  "archived": false
}
```

The `PUT` body may contain `archived` and/or `read`, each a boolean, for example
`{"archived": true}` or `{"read": true, "archived": false}`.

---

## Specification checklist

Each requirement from the CS50W Mail spec, and where it is implemented.

### Models

| Requirement | Where |
| --- | --- |
| `Email` model with sender, recipients, subject, body, timestamp, read, archived | `mail/models.py` → `class Email` (lines defining `sender`, `recipients` M2M, `subject`, `body`, `timestamp`, `read`, `archived`) |
| Uses Django's built-in `User` | `mail/models.py` → `settings.AUTH_USER_MODEL` foreign keys / `ManyToManyField` |

### API (all reachable from JavaScript, all server-side permission checked)

| Requirement | Where |
| --- | --- |
| `GET /emails/<mailbox>` returns the mailbox newest-first | `mail/views.py` → `mailbox_view()`, queryset built by `_emails_for_mailbox()`; route in `mail/urls.py` (`name="mailbox"`) |
| `GET /emails/<email_id>` returns one email (all fields) | `mail/views.py` → `email_detail()` (GET branch) + `Email.serialize()` in `mail/models.py`; route `name="email_detail"` |
| `POST /emails` sends a new email, `201` + `{"message": "Email sent successfully."}` | `mail/views.py` → `send_email()`; route `name="send_email"` |
| `POST /emails` rejects invalid input with a sensible status | `mail/views.py` → `send_email()` returns `400` for no recipients, unknown recipient, or a non-JSON body |
| `PUT /emails/<email_id>` marks read/unread and/or archived/unarchived | `mail/views.py` → `email_detail()` (PUT branch) → `_update_email()` |
| `PUT` rejected for a user not allowed to modify that email | `mail/views.py` → `_visible_email_or_none()` returns `None` for a non-sender/non-recipient ⇒ `404 {"error": "Email not found."}`; sender-only guard inside `_update_email()` |
| Only the signed-in user's emails are ever returned | `mail/views.py` → every queryset filters on `request.user`; `_visible_email_or_none()` checks `Email.user_can_view()` (`mail/models.py`) |
| API is consumed by JavaScript, not server-rendered | `mail/static/mail/inbox.js` → `api()` wraps `fetch`; all four routes are called from `loadMailbox()`, `loadEmail()`, `submitCompose()`, `setArchived()` |

### Single-page application

| Requirement | Where |
| --- | --- |
| Exactly one HTML page; navigation never reloads | `mail/templates/mail/index.html` (the only page; it contains `#emails-view`, `#email-view`, `#compose-view`) served by `index()` in `mail/views.py` |
| `fetch` with `async`/`await` | `mail/static/mail/inbox.js` → `async function api()` and every `await api(...)` call site |
| Switching views / hiding the others | `mail/static/mail/inbox.js` → `showView()` called from `loadMailbox()`, `loadEmail()`, `composeEmail()` |
| Buttons are wired up without inline handlers | `mail/static/mail/inbox.js` → `wireUp()` on `DOMContentLoaded` |

### Send Mail

| Requirement | Where |
| --- | --- |
| Submitting the compose form POSTs `recipients`, `subject`, `body` | `mail/static/mail/inbox.js` → `submitCompose()` (bound to `#compose-form` submit) |
| On success, load the Sent mailbox | `mail/static/mail/inbox.js` → `submitCompose()` awaits `loadMailbox("sent")` |
| "Email sent successfully" confirmation without a reload | `mail/static/mail/inbox.js` → `showNotice(result.message, "success")` after the POST, rendered into `#notice` |

### Mailbox

| Requirement | Where |
| --- | --- |
| Visiting Inbox / Sent / Archived queries the API for the latest emails | `mail/static/mail/inbox.js` → `loadMailbox()` → `api("/emails/" + mailbox)` |
| Mailbox name shown at the top | `index.html` `#mailbox-title`; set by `mailboxTitle()` in `loadMailbox()` |
| Each email in its own bordered box showing sender, subject, timestamp | `mail/static/mail/inbox.js` → `buildEmailRow()` (`.email-row` grid with `.email-sender`, `.email-subject`, `.email-timestamp`); borders in `styles.css` |
| Unread = white background, read = grey background | `mail/static/mail/inbox.js` → `buildEmailRow()` toggles `is-unread` / `is-read`; `mail/static/mail/styles.css` → `.email-row.is-unread` (`--surface`) and `.email-row.is-read` (`--read-bg`) |
| Archived mail is absent from the Inbox and vice versa | `mail/views.py` → `_emails_for_mailbox()` filters `archived=False` for inbox and `archived=True` for archive |

### View Email

| Requirement | Where |
| --- | --- |
| Clicking an email shows it without reloading | `mail/static/mail/inbox.js` → `buildEmailRow()` click handler → `loadEmail()`; a dedicated `#email-view` section in `index.html` |
| Shows sender, recipients, subject, timestamp and body | `mail/static/mail/inbox.js` → `loadEmail()` builds the header fields and `<pre class="email-detail-body">` |
| `GET /emails/<email_id>` is used | `mail/static/mail/inbox.js` → `loadEmail()` → `api("/emails/" + emailId)` |
| Opening an email marks it read | `mail/static/mail/inbox.js` → `loadEmail()` issues `PUT /emails/<id>` with `{read: true}` when the email is unread and was not sent by you |
| The unread emphasis disappears once read | The `PUT` persists `read=True`; the next mailbox load renders the row with `.is-read` (grey, non-bold) |

### Archive and Unarchive

| Requirement | Where |
| --- | --- |
| Inbox email offers "Archive"; archived email offers "Unarchive" | `mail/static/mail/inbox.js` → `buildEmailActions()` (label chosen from the current mailbox) |
| Not offered for Sent mail | `buildEmailActions()` only adds the button for `inbox` / `archive`; the server also rejects it (`_update_email()` in `mail/views.py`) |
| Uses `PUT /emails/<email_id>` | `mail/static/mail/inbox.js` → `setArchived()` |
| After archiving/unarchiving, load the Inbox | `mail/static/mail/inbox.js` → `setArchived()` awaits `loadMailbox("inbox")` |

### Reply

| Requirement | Where |
| --- | --- |
| "Reply" button while viewing an email | `mail/static/mail/inbox.js` → `buildEmailActions()` |
| Takes the user to the compose form | `mail/static/mail/inbox.js` → `composeEmail({ replyTo: email })` |
| Recipient pre-filled with the original sender | `composeEmail()` sets `#compose-recipients` to `replyTo.sender` |
| Subject pre-filled with `Re: `, not doubled | `composeEmail()`: `subject.value = /^re:/i.test(...) ? subject : "Re: " + subject` |
| Body pre-filled with the quoted original | `composeEmail()` seeds `#compose-body` with `On <timestamp> <sender> wrote:` plus the original body |
| Sending works through the same API | The reply is submitted by the same `submitCompose()` → `POST /emails` |

### Authentication

| Requirement | Where |
| --- | --- |
| Registration | `mail/views.py` → `register()` + `mail/forms.py` → `RegisterForm`; template `mail/templates/registration/register.html`; route `name="register"` |
| Login | Django's `LoginView` in `mail/urls.py` with `mail/templates/registration/login.html` |
| Logout | Django's `LogoutView` (POST form in the header of `index.html`); route `name="logout"` |
| Only the signed-in user's emails are returned | `mail/views.py` → `@login_required` on every route plus per-user querysets and `_visible_email_or_none()` |

### Styling

| Requirement | Where |
| --- | --- |
| Sensible, readable styling | `mail/static/mail/styles.css` (design tokens, a sticky header, card views, hover/focus states) |

---

## Notes and design decisions

* **Archiving is a recipient-only action.** `archived` describes a piece of mail
  in *your* mailbox, so `PUT` rejects `archived` for mail you sent yourself. The
  client never offers the button there either. `read` is rejected for sent mail
  for the same reason, which is why the UI has no read/unread toggle on the Sent
  mailbox.
* **Errors are surfaced, not swallowed.** `api()` throws an `Error` carrying the
  server's `error` message and status code; every call site catches it and shows
  the message in the `#notice` banner.
* **Unknown mailboxes return JSON, not HTML.** The `/emails/<mailbox>` route
  accepts any alphabetic word so that `/emails/drafts` reaches the view and gets
  the documented `{"error": "Invalid mailbox."}` response.
* **Formatting timestamps.** Timestamps are formatted with Django's date
  formatter (`M j Y, g:i A`) rather than `strftime`, because `%-d`-style
  directives are not portable to Windows.
* **CSRF.** The spec's distribution code made its API CSRF-exempt. This
  implementation keeps Django's CSRF protection on and sends the token from the
  page, which is strictly safer while remaining transparent to the client.

---

## Attribution

Original implementation written for CS50W Project 3. The specification and the
project idea belong to CS50; no distribution code was copied.

---

## AI use disclosure

Generative AI was used extensively to produce this project. The application code and this documentation were written by an AI assistant working from the published CS50W Project 3 (Mail) specification, then verified by running the checks recorded above. Any use of this work for course credit should cite that assistance, as CS50's academic honesty policy requires.

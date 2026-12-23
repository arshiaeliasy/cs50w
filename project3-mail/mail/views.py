"""Views for the Mail application.

The application is a single page: ``index`` renders one HTML shell and every
piece of data afterwards is fetched from the JSON API implemented below.

API summary (all routes require an authenticated session):

===========================================  ======  ==========================================
Route                                        Method  Purpose
===========================================  ======  ==========================================
``/emails/<mailbox>``                        GET     List a mailbox, newest first.
``/emails/<int:email_id>``                   GET     Fetch one email.
``/emails``                                  POST    Send a new email.
``/emails/<int:email_id>``                   PUT     Change ``read`` / ``archived``.
===========================================  ======  ==========================================
"""

import json

from django.contrib.auth import get_user_model, login
from django.contrib.auth.decorators import login_required
from django.db import transaction
from django.http import JsonResponse
from django.shortcuts import redirect, render
from django.views.decorators.http import require_http_methods

from .forms import RegisterForm
from .models import Email

# The three mailboxes the client understands.
VALID_MAILBOXES = ("inbox", "sent", "archive")


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------
def _payload(request):
    """Return the request body as a dict of strings, whatever the encoding.

    The JavaScript client sends ``application/json``; accepting form data as
    well makes the API pleasant to exercise by hand from a terminal.
    """
    if request.content_type == "application/json":
        try:
            data = json.loads(request.body.decode("utf-8") or "{}")
        except (json.JSONDecodeError, UnicodeDecodeError):
            return None
        return data if isinstance(data, dict) else None

    # QueryDict also covers application/x-www-form-urlencoded and multipart.
    return request.POST


def _as_bool(value):
    """Coerce a JSON value into a bool, or return None when it is not one."""
    if isinstance(value, bool):
        return value
    if isinstance(value, str):
        lowered = value.strip().lower()
        if lowered in ("true", "1", "yes"):
            return True
        if lowered in ("false", "0", "no"):
            return False
    if isinstance(value, int) and value in (0, 1):
        return bool(value)
    return None


def _emails_for_mailbox(user, mailbox):
    """Return the queryset of emails in ``mailbox`` for ``user``, newest first."""
    if mailbox == "inbox":
        emails = Email.objects.filter(recipients=user, archived=False)
    elif mailbox == "archive":
        emails = Email.objects.filter(recipients=user, archived=True)
    else:  # "sent"
        emails = Email.objects.filter(sender=user)
    # The model's Meta.ordering already sorts newest-first; select/prefetch
    # keeps serialisation from firing a query per email.
    return emails.select_related("sender").prefetch_related("recipients")


def _visible_email_or_none(user, email_id):
    """Return the email, or None when it does not exist or is not ``user``'s."""
    email = (
        Email.objects.filter(pk=email_id)
        .select_related("sender")
        .prefetch_related("recipients")
        .first()
    )
    if email is None or not email.user_can_view(user):
        return None
    return email


# ---------------------------------------------------------------------------
# SPA shell + authentication
# ---------------------------------------------------------------------------
@login_required
@require_http_methods(["GET"])
def index(request):
    """Render the one and only HTML page of this application."""
    return render(request, "mail/index.html")


@require_http_methods(["GET", "POST"])
def register(request):
    """Create a new account and sign it in immediately."""
    if request.user.is_authenticated:
        return redirect("mail:index")

    if request.method == "POST":
        form = RegisterForm(request.POST)
        if form.is_valid():
            user = form.save()
            login(request, user)
            return redirect("mail:index")
    else:
        form = RegisterForm()

    return render(request, "registration/register.html", {"form": form})


# ---------------------------------------------------------------------------
# GET /emails/<mailbox>  and  GET /emails/<int:email_id>
# ---------------------------------------------------------------------------
@login_required
@require_http_methods(["GET"])
def mailbox_view(request, mailbox):
    """List every email in ``mailbox`` for the signed-in user, newest first."""
    if mailbox not in VALID_MAILBOXES:
        return JsonResponse({"error": "Invalid mailbox."}, status=404)

    emails = _emails_for_mailbox(request.user, mailbox)
    return JsonResponse([email.serialize() for email in emails], safe=False)


@login_required
@require_http_methods(["GET", "PUT"])
def email_detail(request, email_id):
    """Fetch a single email (GET) or update its flags (PUT)."""
    email = _visible_email_or_none(request.user, email_id)
    if email is None:
        return JsonResponse({"error": "Email not found."}, status=404)

    if request.method == "GET":
        return JsonResponse(email.serialize())

    return _update_email(request, email)


def _update_email(request, email):
    """Handle ``PUT /emails/<email_id>`` for an email the user may access."""
    data = _payload(request)
    if data is None:
        return JsonResponse({"error": "Invalid JSON body."}, status=400)

    # ``read`` describes whether a *received* email has been opened, so it is
    # meaningless for mail in the Sent mailbox.
    from_sent_mailbox = email.is_sender(request.user)

    updated_fields = []

    if "archived" in data:
        # Only recipients may archive; sent mail is never archived.
        if from_sent_mailbox:
            return JsonResponse(
                {"error": "Sent emails cannot be archived."}, status=400
            )
        archived = _as_bool(data["archived"])
        if archived is None:
            return JsonResponse(
                {"error": "The archived field must be a boolean."}, status=400
            )
        email.archived = archived
        updated_fields.append("archived")

    if "read" in data:
        if from_sent_mailbox:
            return JsonResponse(
                {"error": "Sent emails cannot be marked read or unread."},
                status=400,
            )
        read = _as_bool(data["read"])
        if read is None:
            return JsonResponse(
                {"error": "The read field must be a boolean."}, status=400
            )
        email.read = read
        updated_fields.append("read")

    if not updated_fields:
        return JsonResponse(
            {"error": "Provide a read or archived field to update."}, status=400
        )

    with transaction.atomic():
        email.save(update_fields=updated_fields)

    return JsonResponse(email.serialize())


# ---------------------------------------------------------------------------
# POST /emails
# ---------------------------------------------------------------------------
@login_required
@require_http_methods(["POST"])
def send_email(request):
    """Create (and "send") a new email from the signed-in user."""
    data = _payload(request)
    if data is None:
        return JsonResponse({"error": "Invalid JSON body."}, status=400)

    raw_recipients = data.get("recipients", "")
    if not isinstance(raw_recipients, str):
        # Accept a list of addresses too, for convenience.
        if isinstance(raw_recipients, list):
            raw_recipients = ",".join(str(item) for item in raw_recipients)
        else:
            raw_recipients = str(raw_recipients)

    addresses = [address.strip() for address in raw_recipients.split(",")]
    addresses = [address for address in addresses if address]

    if not addresses:
        return JsonResponse(
            {"error": "At least one recipient required."}, status=400
        )

    User = get_user_model()
    recipients = []
    for address in addresses:
        user = User.objects.filter(email__iexact=address).first()
        if user is None:
            return JsonResponse(
                {"error": f"User with email {address} does not exist."},
                status=400,
            )
        recipients.append(user)

    subject = data.get("subject", "")
    body = data.get("body", "")
    subject = subject if isinstance(subject, str) else str(subject)
    body = body if isinstance(body, str) else str(body)

    with transaction.atomic():
        email = Email.objects.create(
            sender=request.user, subject=subject, body=body
        )
        email.recipients.set(recipients)

    return JsonResponse({"message": "Email sent successfully."}, status=201)

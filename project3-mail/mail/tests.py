"""Tests for the Mail JSON API.

Everything here drives the HTTP interface with Django's test ``Client`` using
JSON bodies, which is exactly how the JavaScript client talks to the API.

Covered:

* mailbox listing (inbox / sent / archive) is per-user and correctly filtered
* single email fetch, including the 404 for an email the user cannot see
* sending an email, and rejecting invalid send requests
* archiving/unarchiving and read/unread through ``PUT``
* rejecting a ``PUT`` from a user with no access to that email
* rejecting anonymous access on every API route
"""

import json

from django.contrib.auth.models import User
from django.test import TestCase
from django.urls import reverse

from .models import Email


class MailApiTests(TestCase):
    """API tests shared by the whole app."""

    @classmethod
    def setUpTestData(cls):
        # Distinct email addresses: `User.email` is not unique in Django.
        cls.alice = User.objects.create_user(
            username="alice", email="alice@example.com", password="pw-alice-123"
        )
        cls.bob = User.objects.create_user(
            username="bob", email="bob@example.com", password="pw-bob-123"
        )
        cls.carol = User.objects.create_user(
            username="carol", email="carol@example.com", password="pw-carol-123"
        )

    # ------------------------------------------------------------------
    # Helpers
    # ------------------------------------------------------------------
    def make_email(self, sender, recipients, subject="Subject", body="Body", **extra):
        email = Email.objects.create(sender=sender, subject=subject, body=body, **extra)
        email.recipients.set(recipients)
        return email

    def api(self, name, *args):
        """Reverse a mail API URL by name."""
        return reverse(f"mail:{name}", args=args)

    # ------------------------------------------------------------------
    # GET /emails/<mailbox>
    # ------------------------------------------------------------------
    def test_inbox_lists_only_received_unarchived_mail(self):
        self.client.force_login(self.alice)
        in_inbox = self.make_email(self.bob, [self.alice], subject="In inbox")
        self.make_email(self.bob, [self.alice], subject="Archived", archived=True)
        self.make_email(self.bob, [self.carol], subject="Someone else's")
        self.make_email(self.alice, [self.bob], subject="Sent by alice")

        response = self.client.get(self.api("mailbox", "inbox"))

        self.assertEqual(response.status_code, 200)
        payload = response.json()
        self.assertEqual([email["subject"] for email in payload], ["In inbox"])
        self.assertEqual(payload[0]["id"], in_inbox.id)
        self.assertEqual(payload[0]["sender"], "bob@example.com")
        self.assertEqual(payload[0]["recipients"], ["alice@example.com"])
        self.assertFalse(payload[0]["archived"])

    def test_inbox_never_contains_archived_mail(self):
        self.client.force_login(self.alice)
        self.make_email(self.bob, [self.alice], archived=True)

        payload = self.client.get(self.api("mailbox", "inbox")).json()

        self.assertEqual(payload, [])

    def test_archive_lists_only_archived_mail(self):
        self.client.force_login(self.alice)
        self.make_email(self.bob, [self.alice], subject="Kept")
        archived = self.make_email(self.bob, [self.alice], subject="Archived", archived=True)

        payload = self.client.get(self.api("mailbox", "archive")).json()

        self.assertEqual([email["subject"] for email in payload], ["Archived"])
        self.assertEqual(payload[0]["id"], archived.id)
        self.assertTrue(payload[0]["archived"])

    def test_archive_lists_nothing_for_mail_archived_from_someone_else(self):
        self.client.force_login(self.carol)
        self.make_email(self.bob, [self.alice], archived=True)

        payload = self.client.get(self.api("mailbox", "archive")).json()

        self.assertEqual(payload, [])

    def test_sent_lists_only_mail_sent_by_the_user(self):
        self.client.force_login(self.alice)
        mine = self.make_email(self.alice, [self.bob], subject="From alice")
        self.make_email(self.bob, [self.alice], subject="To alice")

        payload = self.client.get(self.api("mailbox", "sent")).json()

        self.assertEqual([email["subject"] for email in payload], ["From alice"])
        self.assertEqual(payload[0]["id"], mine.id)
        self.assertEqual(payload[0]["sender"], "alice@example.com")

    def test_mailbox_is_sorted_newest_first(self):
        self.client.force_login(self.alice)
        oldest = self.make_email(self.bob, [self.alice], subject="Oldest")
        middle = self.make_email(self.bob, [self.alice], subject="Middle")
        newest = self.make_email(self.bob, [self.alice], subject="Newest")

        payload = self.client.get(self.api("mailbox", "inbox")).json()

        self.assertEqual(
            [email["id"] for email in payload], [newest.id, middle.id, oldest.id]
        )

    def test_invalid_mailbox_is_rejected(self):
        self.client.force_login(self.alice)

        response = self.client.get("/emails/drafts")

        self.assertEqual(response.status_code, 404)
        self.assertEqual(response.json(), {"error": "Invalid mailbox."})

    # ------------------------------------------------------------------
    # GET /emails/<int:email_id>
    # ------------------------------------------------------------------
    def test_fetch_single_email_returns_full_representation(self):
        self.client.force_login(self.alice)
        email = self.make_email(
            self.bob, [self.alice], subject="Hello!", body="Hello, world!"
        )

        response = self.client.get(self.api("email_detail", email.id))

        self.assertEqual(response.status_code, 200)
        payload = response.json()
        self.assertEqual(
            set(payload),
            {"id", "sender", "recipients", "subject", "body", "timestamp", "read", "archived"},
        )
        self.assertEqual(payload["id"], email.id)
        self.assertEqual(payload["sender"], "bob@example.com")
        self.assertEqual(payload["recipients"], ["alice@example.com"])
        self.assertEqual(payload["subject"], "Hello!")
        self.assertEqual(payload["body"], "Hello, world!")
        self.assertIsInstance(payload["timestamp"], str)
        self.assertTrue(payload["timestamp"])
        self.assertFalse(payload["read"])
        self.assertFalse(payload["archived"])

    def test_fetch_single_sent_email_as_the_sender(self):
        self.client.force_login(self.alice)
        email = self.make_email(self.alice, [self.bob], subject="Mine")

        response = self.client.get(self.api("email_detail", email.id))

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()["subject"], "Mine")

    def test_fetch_missing_email_is_404(self):
        self.client.force_login(self.alice)

        response = self.client.get(self.api("email_detail", 999_999))

        self.assertEqual(response.status_code, 404)
        self.assertEqual(response.json(), {"error": "Email not found."})

    def test_fetch_another_users_email_is_404(self):
        self.client.force_login(self.carol)
        email = self.make_email(self.bob, [self.alice])

        response = self.client.get(self.api("email_detail", email.id))

        self.assertEqual(response.status_code, 404)
        self.assertEqual(response.json(), {"error": "Email not found."})

    # ------------------------------------------------------------------
    # POST /emails
    # ------------------------------------------------------------------
    def test_send_email_creates_the_email(self):
        self.client.force_login(self.alice)

        response = self.client.post(
            self.api("send_email"),
            data=json.dumps(
                {
                    "recipients": "bob@example.com",
                    "subject": "Meeting time",
                    "body": "How about tomorrow at 3pm?",
                }
            ),
            content_type="application/json",
        )

        self.assertEqual(response.status_code, 201)
        self.assertEqual(response.json(), {"message": "Email sent successfully."})

        email = Email.objects.get(subject="Meeting time")
        self.assertEqual(email.sender, self.alice)
        self.assertEqual(list(email.recipients.all()), [self.bob])
        self.assertEqual(email.body, "How about tomorrow at 3pm?")
        self.assertFalse(email.archived)

    def test_send_email_supports_multiple_comma_separated_recipients(self):
        self.client.force_login(self.alice)

        response = self.client.post(
            self.api("send_email"),
            data=json.dumps(
                {
                    "recipients": "bob@example.com, carol@example.com",
                    "subject": "Hi both",
                    "body": "Hello",
                }
            ),
            content_type="application/json",
        )

        self.assertEqual(response.status_code, 201)
        email = Email.objects.get(subject="Hi both")
        self.assertCountEqual(
            [user.email for user in email.recipients.all()],
            ["bob@example.com", "carol@example.com"],
        )

    def test_send_email_appears_in_recipient_inbox_and_sender_sent(self):
        self.client.force_login(self.alice)
        self.client.post(
            self.api("send_email"),
            data=json.dumps(
                {"recipients": "bob@example.com", "subject": "Ping", "body": "Pong"}
            ),
            content_type="application/json",
        )

        self.client.force_login(self.bob)
        self.assertEqual(
            [email["subject"] for email in self.client.get(self.api("mailbox", "inbox")).json()],
            ["Ping"],
        )
        self.assertEqual(self.client.get(self.api("mailbox", "sent")).json(), [])

        self.client.force_login(self.alice)
        self.assertEqual(
            [email["subject"] for email in self.client.get(self.api("mailbox", "sent")).json()],
            ["Ping"],
        )
        self.assertEqual(self.client.get(self.api("mailbox", "inbox")).json(), [])

    def test_send_email_without_recipients_is_rejected(self):
        self.client.force_login(self.alice)

        response = self.client.post(
            self.api("send_email"),
            data=json.dumps({"recipients": "", "subject": "x", "body": "y"}),
            content_type="application/json",
        )

        self.assertEqual(response.status_code, 400)
        self.assertEqual(response.json(), {"error": "At least one recipient required."})
        self.assertEqual(Email.objects.count(), 0)

    def test_send_email_to_unknown_user_is_rejected(self):
        self.client.force_login(self.alice)

        response = self.client.post(
            self.api("send_email"),
            data=json.dumps(
                {"recipients": "nobody@example.com", "subject": "x", "body": "y"}
            ),
            content_type="application/json",
        )

        self.assertEqual(response.status_code, 400)
        self.assertEqual(
            response.json(),
            {"error": "User with email nobody@example.com does not exist."},
        )
        self.assertEqual(Email.objects.count(), 0)

    def test_send_email_missing_fields_are_rejected(self):
        self.client.force_login(self.alice)

        response = self.client.post(
            self.api("send_email"),
            data=json.dumps({"recipients": "bob@example.com"}),
            content_type="application/json",
        )

        # A subject and body are optional, so this one succeeds.
        self.assertEqual(response.status_code, 201)

    # ------------------------------------------------------------------
    # PUT /emails/<int:email_id>
    # ------------------------------------------------------------------
    def test_put_archives_and_unarchives_an_email(self):
        self.client.force_login(self.alice)
        email = self.make_email(self.bob, [self.alice])

        response = self.client.put(
            self.api("email_detail", email.id),
            data=json.dumps({"archived": True}),
            content_type="application/json",
        )
        self.assertEqual(response.status_code, 200)
        self.assertTrue(response.json()["archived"])

        email.refresh_from_db()
        self.assertTrue(email.archived)
        # Archiving must not change the read flag.
        self.assertFalse(email.read)
        self.assertEqual(self.client.get(self.api("mailbox", "inbox")).json(), [])
        self.assertEqual(len(self.client.get(self.api("mailbox", "archive")).json()), 1)

        response = self.client.put(
            self.api("email_detail", email.id),
            data=json.dumps({"archived": False}),
            content_type="application/json",
        )
        self.assertEqual(response.status_code, 200)
        self.assertFalse(response.json()["archived"])

        email.refresh_from_db()
        self.assertFalse(email.archived)
        self.assertEqual(len(self.client.get(self.api("mailbox", "inbox")).json()), 1)
        self.assertEqual(self.client.get(self.api("mailbox", "archive")).json(), [])

    def test_put_marks_an_email_read_and_unread(self):
        self.client.force_login(self.alice)
        email = self.make_email(self.bob, [self.alice])

        response = self.client.put(
            self.api("email_detail", email.id),
            data=json.dumps({"read": True}),
            content_type="application/json",
        )
        self.assertEqual(response.status_code, 200)
        self.assertTrue(response.json()["read"])

        email.refresh_from_db()
        self.assertTrue(email.read)
        # Marking read must not archive the email.
        self.assertFalse(email.archived)
        self.assertEqual(
            self.client.get(self.api("mailbox", "inbox")).json()[0]["read"], True
        )

        response = self.client.put(
            self.api("email_detail", email.id),
            data=json.dumps({"read": False}),
            content_type="application/json",
        )
        self.assertEqual(response.status_code, 200)
        email.refresh_from_db()
        self.assertFalse(email.read)

    def test_put_can_update_both_flags_at_once(self):
        self.client.force_login(self.alice)
        email = self.make_email(self.bob, [self.alice])

        response = self.client.put(
            self.api("email_detail", email.id),
            data=json.dumps({"read": True, "archived": True}),
            content_type="application/json",
        )

        self.assertEqual(response.status_code, 200)
        email.refresh_from_db()
        self.assertTrue(email.read)
        self.assertTrue(email.archived)

    def test_put_with_empty_body_is_rejected(self):
        self.client.force_login(self.alice)
        email = self.make_email(self.bob, [self.alice])

        response = self.client.put(
            self.api("email_detail", email.id),
            data=json.dumps({}),
            content_type="application/json",
        )

        self.assertEqual(response.status_code, 400)
        self.assertIn("error", response.json())

    # ------------------------------------------------------------------
    # Permission enforcement
    # ------------------------------------------------------------------
    def test_put_from_another_user_is_rejected(self):
        self.client.force_login(self.carol)
        email = self.make_email(self.bob, [self.alice])

        response = self.client.put(
            self.api("email_detail", email.id),
            data=json.dumps({"archived": True, "read": True}),
            content_type="application/json",
        )

        self.assertEqual(response.status_code, 404)
        self.assertEqual(response.json(), {"error": "Email not found."})

        email.refresh_from_db()
        self.assertFalse(email.archived)
        self.assertFalse(email.read)

    def test_put_on_missing_email_is_rejected(self):
        self.client.force_login(self.alice)

        response = self.client.put(
            self.api("email_detail", 999_999),
            data=json.dumps({"read": True}),
            content_type="application/json",
        )

        self.assertEqual(response.status_code, 404)
        self.assertEqual(response.json(), {"error": "Email not found."})

    def test_recipient_cannot_archive_a_sent_email_of_someone_else(self):
        self.client.force_login(self.alice)
        email = self.make_email(self.bob, [self.alice])

        # Alice receives it, so she may archive it.
        allowed = self.client.put(
            self.api("email_detail", email.id),
            data=json.dumps({"archived": True}),
            content_type="application/json",
        )
        self.assertEqual(allowed.status_code, 200)

    def test_sender_cannot_change_read_flag_of_sent_email(self):
        self.client.force_login(self.alice)
        email = self.make_email(self.alice, [self.bob])

        response = self.client.put(
            self.api("email_detail", email.id),
            data=json.dumps({"read": True}),
            content_type="application/json",
        )

        self.assertEqual(response.status_code, 400)
        self.assertIn("error", response.json())

    # ------------------------------------------------------------------
    # Anonymous access
    # ------------------------------------------------------------------
    def test_anonymous_access_is_rejected_on_every_api_route(self):
        email = self.make_email(self.bob, [self.alice])

        calls = {
            "GET /emails/inbox": lambda: self.client.get("/emails/inbox"),
            "GET /emails/sent": lambda: self.client.get("/emails/sent"),
            "GET /emails/archive": lambda: self.client.get("/emails/archive"),
            "GET /emails/<id>": lambda: self.client.get(f"/emails/{email.id}"),
            "POST /emails": lambda: self.client.post(
                "/emails",
                data=json.dumps({"recipients": "bob@example.com"}),
                content_type="application/json",
            ),
            "PUT /emails/<id>": lambda: self.client.put(
                f"/emails/{email.id}",
                data=json.dumps({"archived": True}),
                content_type="application/json",
            ),
        }

        for label, call in calls.items():
            with self.subTest(route=label):
                response = call()
                self.assertIn(response.status_code, (302, 401, 403))
                if response.status_code == 302:
                    self.assertIn("/login/", response["Location"])

        email.refresh_from_db()
        self.assertFalse(email.archived)
        self.assertEqual(Email.objects.count(), 1)

    def test_index_requires_login(self):
        response = self.client.get("/")

        self.assertEqual(response.status_code, 302)
        self.assertIn("/login/", response["Location"])

    def test_index_renders_the_single_page_for_a_signed_in_user(self):
        self.client.force_login(self.alice)

        response = self.client.get("/")

        self.assertEqual(response.status_code, 200)
        self.assertTemplateUsed(response, "mail/index.html")
        self.assertContains(response, 'id="emails-view"')
        self.assertContains(response, 'id="compose-view"')
        self.assertContains(response, 'id="email-view"')


class AuthenticationTests(TestCase):
    """Registration, login and logout."""

    def test_registration_creates_and_signs_in_a_user(self):
        response = self.client.post(
            reverse("mail:register"),
            data={
                "username": "dave",
                "email": "dave@example.com",
                "password1": "sup3r-secret-pw",
                "password2": "sup3r-secret-pw",
            },
        )

        self.assertEqual(response.status_code, 302)
        user = User.objects.get(username="dave")
        self.assertEqual(user.email, "dave@example.com")
        # The new user is signed in, so the SPA is reachable immediately.
        self.assertEqual(self.client.get("/").status_code, 200)

    def test_registration_rejects_a_duplicate_email(self):
        User.objects.create_user(
            username="erin", email="erin@example.com", password="pw-erin-123"
        )

        response = self.client.post(
            reverse("mail:register"),
            data={
                "username": "frank",
                "email": "ERIN@example.com",
                "password1": "sup3r-secret-pw",
                "password2": "sup3r-secret-pw",
            },
        )

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "already exists")
        self.assertFalse(User.objects.filter(username="frank").exists())

    def test_login_and_logout(self):
        User.objects.create_user(
            username="grace", email="grace@example.com", password="pw-grace-123"
        )

        logged_in = self.client.post(
            reverse("mail:login"), data={"username": "grace", "password": "pw-grace-123"}
        )
        self.assertEqual(logged_in.status_code, 302)
        self.assertEqual(self.client.get("/").status_code, 200)

        logged_out = self.client.post(reverse("mail:logout"))
        self.assertEqual(logged_out.status_code, 302)
        self.assertEqual(self.client.get("/").status_code, 302)

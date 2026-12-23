"""Database models for the Mail application.

The whole mail client is backed by a single ``Email`` model.  Mailboxes are
derived from that model rather than stored separately:

* ``inbox``   -> emails where the signed-in user is one of the recipients and
                 the email has not been archived.
* ``sent``    -> emails whose sender is the signed-in user.
* ``archive`` -> emails where the signed-in user is one of the recipients and
                 the email has been archived.
"""

from django.conf import settings
from django.db import models
from django.utils import formats

# Human readable timestamp used across the API, e.g. "Jan 2 2020, 12:00 AM".
# Formatted through Django's date formatter so it works the same on Windows
# (which does not support the ``%-d`` style strftime directives).
TIMESTAMP_FORMAT = "M j Y, g:i A"


class Email(models.Model):
    """A single email message, internal to this application only."""

    # ``related_name='emails_sent'`` lets us write ``user.emails_sent.all()``.
    sender = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="emails_sent",
        help_text="The user who wrote and sent this email.",
    )
    # ``related_name='emails_received'`` lets us write
    # ``user.emails_received.all()``.
    recipients = models.ManyToManyField(
        settings.AUTH_USER_MODEL,
        related_name="emails_received",
        help_text="Every user this email was delivered to.",
    )
    subject = models.CharField(max_length=255, blank=True)
    body = models.TextField(blank=True)
    timestamp = models.DateTimeField(auto_now_add=True)
    # ``read`` only carries meaning for received mail: an email shows up as
    # unread while it sits in the recipient's inbox.
    read = models.BooleanField(default=False)
    archived = models.BooleanField(default=False)

    class Meta:
        ordering = ["-timestamp", "-id"]

    def __str__(self):
        return f"{self.sender} -> {', '.join(u.email for u in self.recipients.all())}: {self.subject}"

    # ------------------------------------------------------------------
    # Small helpers used by the API views and by the tests.
    # ------------------------------------------------------------------
    def is_sender(self, user):
        """Return True when ``user`` wrote this email."""
        return self.sender_id == user.id

    def is_recipient(self, user):
        """Return True when ``user`` is one of this email's recipients."""
        return self.recipients.filter(pk=user.pk).exists()

    def user_can_view(self, user):
        """Return True when ``user`` is allowed to see this email."""
        return self.is_sender(user) or self.is_recipient(user)

    def serialize(self):
        """Return the JSON-ready representation documented in the spec."""
        return {
            "id": self.id,
            "sender": self.sender.email,
            "recipients": [user.email for user in self.recipients.all()],
            "subject": self.subject,
            "body": self.body,
            # e.g. "Jan 2 2020, 12:00 AM"
            "timestamp": formats.date_format(self.timestamp, TIMESTAMP_FORMAT),
            "read": self.read,
            "archived": self.archived,
        }

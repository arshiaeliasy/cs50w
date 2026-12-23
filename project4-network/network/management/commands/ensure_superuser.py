"""``python manage.py ensure_superuser`` - create an admin account non-interactively.

Handy in a fresh checkout / CI::

    python manage.py ensure_superuser
    python manage.py ensure_superuser --username root --password root --email me@example.com

The account is created only if the username is still free, so it is safe to run
repeatedly.
"""

import os

from django.apps import apps as global_apps
from django.core.management.base import BaseCommand

DEFAULT_USERNAME = "admin"
DEFAULT_PASSWORD = "admin12345"
DEFAULT_EMAIL = "admin@example.com"


class Command(BaseCommand):
    help = "Create a superuser (default: admin / admin12345) if it does not exist."

    def add_arguments(self, parser):
        parser.add_argument("--username", default=os.environ.get("DJANGO_SUPERUSER_USERNAME", DEFAULT_USERNAME))
        parser.add_argument("--email", default=os.environ.get("DJANGO_SUPERUSER_EMAIL", DEFAULT_EMAIL))
        parser.add_argument("--password", default=os.environ.get("DJANGO_SUPERUSER_PASSWORD", DEFAULT_PASSWORD))

    def handle(self, *args, **options):
        User = global_apps.get_model("network", "User")
        username = options["username"]

        if User.objects.filter(username=username).exists():
            self.stdout.write(
                self.style.WARNING(f"Superuser '{username}' already exists; nothing to do.")
            )
            return

        User.objects.create_superuser(
            username=username,
            email=options["email"],
            password=options["password"],
        )
        self.stdout.write(
            self.style.SUCCESS(
                f"Created superuser '{username}' with password '{options['password']}'. "
                "Change it before using this anywhere real."
            )
        )

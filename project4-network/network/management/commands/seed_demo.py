"""``python manage.py seed_demo`` - (re)create the demo users, posts, likes and follows.

The same data is created automatically by migration ``0002_seed_demo_data``, so
a fresh database is already demonstrable. This command exists so the data can
be restored (or rebuilt) later.

Usage::

    python manage.py seed_demo            # create the data if it is missing
    python manage.py seed_demo --reset    # delete the demo accounts first
"""

from django.apps import apps as global_apps
from django.core.management.base import BaseCommand
from django.db import transaction

from network import demo_data


class Command(BaseCommand):
    help = "Create (or recreate) the demo users, posts, likes and follows."

    def add_arguments(self, parser):
        parser.add_argument(
            "--reset",
            action="store_true",
            help="Delete the demo accounts and their content before seeding.",
        )

    @transaction.atomic
    def handle(self, *args, **options):
        if options["reset"]:
            removed = demo_data.clear(global_apps)
            self.stdout.write(
                self.style.WARNING(f"Removed {removed} demo object(s) (with cascades).")
            )

        created = demo_data.seed(global_apps)

        if not created:
            self.stdout.write(
                self.style.WARNING(
                    "Demo data already existed (user 'alice' found); nothing changed. "
                    "Use --reset to rebuild it."
                )
            )
            return

        User = global_apps.get_model("network", "User")
        Post = global_apps.get_model("network", "Post")
        Follow = global_apps.get_model("network", "Follow")
        Like = global_apps.get_model("network", "Like")

        self.stdout.write(
            self.style.SUCCESS(
                "Seeded {users} demo users, {posts} posts, {likes} likes and "
                "{follows} follows. Password for every demo account: {password}".format(
                    users=User.objects.filter(
                        username__in=demo_data.DEMO_USERNAMES
                    ).count(),
                    posts=Post.objects.count(),
                    likes=Like.objects.count(),
                    follows=Follow.objects.count(),
                    password=demo_data.DEMO_PASSWORD,
                )
            )
        )

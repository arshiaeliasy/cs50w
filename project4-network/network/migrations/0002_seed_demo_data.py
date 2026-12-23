"""Seed demo data so the pagination and "Following" views are demonstrable.

This runs automatically as part of ``manage.py migrate``. To rebuild the demo
data later, run ``python manage.py seed_demo --reset``.
"""

from django.db import migrations

from network.demo_data import clear, seed


class Migration(migrations.Migration):

    dependencies = [
        ("network", "0001_initial"),
    ]

    operations = [
        migrations.RunPython(seed, clear),
    ]

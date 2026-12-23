"""Single source of truth for the demo data.

Both the ``0002_seed_demo_data`` migration and the ``seed_demo`` management
command use the functions below, so the database produced by ``migrate`` and by
``manage.py seed_demo --reset`` is always identical.
"""

import os
import random

from django.contrib.auth.hashers import make_password
from django.utils import timezone

DEMO_PASSWORD = "network123"

# Set this environment variable to skip the demo data. The test settings do it
# automatically so the test database starts empty.
SKIP_ENV_VAR = "NETWORK_SKIP_DEMO_DATA"

DEMO_USERS = [
    {"username": "demo", "email": "demo@example.com", "first_name": "Demo", "last_name": "User"},
    {"username": "alice", "email": "alice@example.com", "first_name": "Alice", "last_name": "Nguyen"},
    {"username": "bob", "email": "bob@example.com", "first_name": "Bob", "last_name": "Martinez"},
    {"username": "carol", "email": "carol@example.com", "first_name": "Carol", "last_name": "Okafor"},
    {"username": "dave", "email": "dave@example.com", "first_name": "Dave", "last_name": "Petrov"},
]

DEMO_USERNAMES = [spec["username"] for spec in DEMO_USERS]

# 24 posts in total: enough for three pages of ten (10 / 10 / 4).
BASE_POSTS = {
    "demo": [
        "Welcome to Network! Type a post in the box at the top and it appears here without reloading the page.",
        "Every feed shows ten posts per page; the Previous and Next buttons swap pages with JavaScript.",
        "Click any username to open that person's profile, with follower counts and their posts.",
        "Liked a post by mistake? Click the button again to unlike it.",
    ],
    "alice": [
        "Just finished problem set 4 and the fetch calls finally make sense.",
        "Refactored my models so a like can only ever be counted once per user. Constraints are wonderful.",
        "Morning coffee, then migrations. A classic combination.",
        "The Paginator class did most of the pagination work for me.",
        "Reminder to self: always run manage.py check before demoing.",
        "I keep forgetting that auto_now_add fields ignore the value you pass in.",
    ],
    "bob": [
        "Hot take: server-side permission checks are not optional.",
        "Spent an hour debugging a CSRF token. Turned out I forgot the cookie helper.",
        "Pagination without a full page reload is surprisingly satisfying to watch.",
        "Writing the tests first saved me twice this week.",
        "Anyone else name their test user after a sitcom character?",
    ],
    "carol": [
        "Designed the stylesheet from scratch this time. No frameworks, just CSS variables.",
        "Nested Django templates are a joy when you keep them small.",
        "Ten posts per page really is the magic number.",
        "Follow me for more extremely ordinary updates about Django.",
        "Shipped something and only cried a little.",
        "The Edit button should only ever appear on your own posts. Test it.",
    ],
    "dave": [
        "Reading the Django documentation cover to cover, one page at a time.",
        "Foreign keys, related_name, and me: a love story in three acts.",
        "Pro tip: keep the JSON API and the HTML views in separate modules.",
    ],
}

# (follower, following)
DEMO_FOLLOWS = [
    ("demo", "alice"),
    ("demo", "bob"),
    ("demo", "carol"),
    ("alice", "demo"),
    ("alice", "carol"),
    ("bob", "alice"),
    ("bob", "demo"),
    ("carol", "alice"),
    ("carol", "bob"),
    ("carol", "demo"),
    ("dave", "carol"),
    ("dave", "demo"),
]


def seed(apps, schema_editor=None):
    """Create the demo data. Returns ``True`` if it was created, ``False`` if present.

    ``schema_editor`` is accepted (and ignored) so this function can be used
    directly as a ``migrations.RunPython`` forward operation.
    """
    if os.environ.get(SKIP_ENV_VAR):
        return False  # e.g. while running the test suite

    User = apps.get_model("network", "User")
    Post = apps.get_model("network", "Post")
    Follow = apps.get_model("network", "Follow")
    Like = apps.get_model("network", "Like")

    if User.objects.filter(username="alice").exists():
        return False  # already seeded - never clobber real work

    users = {}
    password = make_password(DEMO_PASSWORD)
    for spec in DEMO_USERS:
        user, _ = User.objects.get_or_create(
            username=spec["username"],
            defaults={
                "email": spec["email"],
                "first_name": spec["first_name"],
                "last_name": spec["last_name"],
                "password": password,
                "is_active": True,
            },
        )
        users[spec["username"]] = user

    # --- posts, oldest first, spread over the recent past -------------------
    rng = random.Random(20240607)
    timeline = [
        (username, content)
        for username in DEMO_USERNAMES
        for content in BASE_POSTS[username]
    ]

    now = timezone.now()
    created = []
    total = len(timeline)
    for index, (username, content) in enumerate(timeline):
        minutes_ago = (total - index) * rng.randint(25, 220)
        created.append(
            Post.objects.create(
                author=users[username],
                content=content,
                timestamp=now - timezone.timedelta(minutes=minutes_ago),
            )
        )

    # --- likes --------------------------------------------------------------
    for post in created:
        candidates = [user for user in users.values() if user.pk != post.author_id]
        for user in rng.sample(candidates, rng.randint(0, len(candidates))):
            Like.objects.get_or_create(user=user, post=post)

    # --- follows ------------------------------------------------------------
    for follower_name, following_name in DEMO_FOLLOWS:
        Follow.objects.get_or_create(
            follower=users[follower_name],
            following=users[following_name],
        )

    return True


def clear(apps, schema_editor=None):
    """Delete every demo account (and, by cascade, their posts/likes/follows).

    Also usable directly as a ``migrations.RunPython`` reverse operation.
    """
    User = apps.get_model("network", "User")
    deleted, _ = User.objects.filter(username__in=DEMO_USERNAMES).delete()
    return deleted

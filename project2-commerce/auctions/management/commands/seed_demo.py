"""Populate the database with demo data so the site is not empty on first run.

Usage::

    python manage.py seed_demo

The command is idempotent: running it twice will not create duplicates
(listings are keyed by title, users by username, categories by name).
"""

from decimal import Decimal

from django.contrib.auth import get_user_model
from django.core.management.base import BaseCommand
from django.db import transaction

from auctions.models import Bid, Category, Comment, Listing

User = get_user_model()

DEMO_PASSWORD = 'commerce123'

CATEGORIES = ['Electronics', 'Fashion', 'Home', 'Toys', 'Books', 'Art']

# (title, description, starting_bid, image_url, category, seller, is_closed)
# The top bidder for each listing is decided by the bid_plan further down.
LISTINGS = [
    (
        'Vintage Mechanical Keyboard',
        'IBM Model M, fully restored with new springs and a USB converter. '
        'Clicky, heavy, and glorious. Ships in the original box.',
        '45.00',
        'https://images.unsplash.com/photo-1587829741301-dc798b83add3?w=800',
        'Electronics',
        'alice',
        False,
    ),
    (
        'Handmade Ceramic Mug Set',
        'Set of four stoneware mugs glazed in a matte sage green. Dishwasher '
        'and microwave safe. Slight variations make each one unique.',
        '30.00',
        'https://images.unsplash.com/photo-1514228742587-6b1558fcca3d?w=800',
        'Home',
        'bob',
        False,
    ),
    (
        'Leather Field Notes Cover',
        'Full-grain vegetable-tanned leather cover sized for a pocket notebook. '
        'Hand-stitched with waxed linen thread. Ages beautifully.',
        '25.00',
        'https://images.unsplash.com/photo-1544816155-12df9643f363?w=800',
        'Fashion',
        'carol',
        False,
    ),
    (
        'Complete Calvin and Hobbes Box Set',
        'All three hardcover volumes in the slipcase. Read once, kept on a '
        'smoke-free shelf. Minor shelf wear on the case corners.',
        '60.00',
        'https://images.unsplash.com/photo-1512820790803-83ca734da794?w=800',
        'Books',
        'alice',
        False,
    ),
    (
        'Brass Desk Compass',
        'Vintage-style brass compass on a wooden base. Decorative but the '
        'needle does still find north.',
        '18.50',
        '',
        'Home',
        'carol',
        False,
    ),
    (
        'Original Watercolour - Harbour at Dawn',
        'Signed original watercolour on 300gsm cotton paper, 30x40cm, '
        'unframed. Painted from life on the Devon coast.',
        '120.00',
        'https://images.unsplash.com/photo-1541961017774-22349e4a1262?w=800',
        'Art',
        'bob',
        True,
    ),
    (
        'Boxed Wooden Chess Set',
        'Staunton-pattern pieces in sheesham and boxwood with a folding walnut '
        'board. Complete, no missing pieces.',
        '40.00',
        '',
        'Toys',
        'alice',
        True,
    ),
    (
        'Raspberry Pi 4 Starter Kit',
        '4GB model with case, heatsinks, 32GB card and official power supply. '
        'Used for a weekend project, then shelved.',
        '55.00',
        'https://images.unsplash.com/photo-1553406830-ef2513450d76?w=800',
        'Electronics',
        'bob',
        False,
    ),
]

COMMENTS = [
    ('Vintage Mechanical Keyboard', 'bob', 'Does it come with a PS/2 adapter as well?'),
    ('Vintage Mechanical Keyboard', 'alice', 'It does - I will include both cables.'),
    ('Vintage Mechanical Keyboard', 'carol', 'These sound incredible. Tempting!'),
    ('Handmade Ceramic Mug Set', 'alice', 'Are the mugs roughly 350ml each?'),
    ('Leather Field Notes Cover', 'carol', 'Beautiful stitching on this one.'),
    ('Original Watercolour - Harbour at Dawn', 'alice', 'Gorgeous light in this piece.'),
]


class Command(BaseCommand):
    help = 'Create demo users, categories, listings, bids, comments and watchlist entries.'

    @transaction.atomic
    def handle(self, *args, **options):
        categories = {
            name: Category.objects.get_or_create(name=name)[0] for name in CATEGORIES
        }
        self.stdout.write(f'Categories ready ({len(categories)}).')

        users = {}
        for username in ('alice', 'bob', 'carol'):
            user, created = User.objects.get_or_create(
                username=username,
                defaults={
                    'email': f'{username}@example.com',
                    'first_name': username.capitalize(),
                },
            )
            if created or not user.check_password(DEMO_PASSWORD):
                user.set_password(DEMO_PASSWORD)
                user.save(update_fields=['password'])
            users[username] = user
        self.stdout.write(f'Users ready ({len(users)}).')

        listings = {}
        for title, description, price, image, category, seller, closed in LISTINGS:
            listing, _ = Listing.objects.get_or_create(
                title=title,
                owner=users[seller],
                defaults={
                    'description': description,
                    'starting_bid': Decimal(price),
                    'image_url': image,
                    'category': categories[category],
                    'is_active': not closed,
                },
            )
            listings[title] = listing

        self.stdout.write(f'Listings ready ({len(listings)}).')

        # Bids, lowest first. The last entry for a listing is its top bid,
        # so on a closed listing the last bidder is the winner.
        bid_plan = {
            'Vintage Mechanical Keyboard': [('bob', '45.00'), ('carol', '52.50')],
            'Handmade Ceramic Mug Set': [('alice', '30.00'), ('carol', '36.00')],
            'Leather Field Notes Cover': [('alice', '27.50')],
            'Complete Calvin and Hobbes Box Set': [('carol', '60.00')],
            'Original Watercolour - Harbour at Dawn': [('alice', '120.00'), ('carol', '135.00')],
            'Boxed Wooden Chess Set': [('bob', '40.00')],
            'Raspberry Pi 4 Starter Kit': [('carol', '55.00')],
        }
        bid_total = 0
        for title, bids in bid_plan.items():
            listing = listings[title]
            for username, amount in bids:
                _, created = Bid.objects.get_or_create(
                    listing=listing,
                    bidder=users[username],
                    amount=Decimal(amount),
                )
                bid_total += int(created)
        self.stdout.write(f'Bids ready ({bid_total} created).')

        comment_total = 0
        for title, username, body in COMMENTS:
            _, created = Comment.objects.get_or_create(
                listing=listings[title],
                author=users[username],
                body=body,
            )
            comment_total += int(created)
        self.stdout.write(f'Comments ready ({comment_total} created).')

        # A couple of watchlist entries for alice.
        for title in ('Handmade Ceramic Mug Set', 'Raspberry Pi 4 Starter Kit'):
            listings[title].watchers.add(users['alice'])
        self.stdout.write('Watchlist entries ready.')

        self.stdout.write(
            self.style.SUCCESS(
                f'Demo data seeded. Sign in as alice / bob / carol '
                f'(password: {DEMO_PASSWORD}) or create a superuser for /admin/.'
            )
        )

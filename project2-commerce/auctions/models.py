"""Database models for the auctions app.

Four domain models are defined here:

* ``Category``  -- a broad grouping such as "Electronics" or "Toys".
* ``Listing``   -- an auction item posted by a user.
* ``Bid``       -- an offer placed on a listing by a user.
* ``Comment``   -- a message left on a listing by a user.

The watchlist is modelled as a many-to-many relationship on ``Listing`` so a
user may watch many listings and a listing may be watched by many users.
"""

from decimal import Decimal

from django.contrib.auth.models import AbstractUser
from django.core.validators import MinValueValidator
from django.db import models
from django.utils import timezone


class User(AbstractUser):
    """The site's user model. The default Django user is sufficient here."""


class Category(models.Model):
    """A browseable grouping of listings (e.g. Fashion, Toys, Electronics)."""

    name = models.CharField(max_length=64, unique=True)

    class Meta:
        ordering = ['name']
        verbose_name_plural = 'categories'

    def __str__(self):
        return self.name


class Listing(models.Model):
    """An item up for auction."""

    title = models.CharField(max_length=128)
    description = models.TextField()
    starting_bid = models.DecimalField(
        max_digits=10,
        decimal_places=2,
        validators=[MinValueValidator(0)],
    )
    # A URL rather than an upload: the spec only asks for an optional image URL.
    image_url = models.URLField(blank=True)
    category = models.ForeignKey(
        Category,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name='listings',
    )
    owner = models.ForeignKey(
        User,
        on_delete=models.CASCADE,
        related_name='listings',
    )
    is_active = models.BooleanField(default=True)
    created_at = models.DateTimeField(default=timezone.now)

    #: Users watching this listing. Reverse accessor: ``user.watchlist``.
    watchers = models.ManyToManyField(
        User,
        blank=True,
        related_name='watchlist',
    )

    class Meta:
        ordering = ['-created_at']

    def __str__(self):
        return self.title

    @property
    def highest_bid(self):
        """Return the largest :class:`Bid` on this listing, or ``None``."""
        return self.bids.order_by('-amount', 'created_at').first()

    @property
    def current_price(self):
        """The highest bid if one exists, otherwise the starting bid."""
        top = self.highest_bid
        return top.amount if top is not None else self.starting_bid

    @property
    def bid_count(self):
        return self.bids.count()

    @property
    def is_closed(self):
        return not self.is_active

    def minimum_bid(self):
        """The smallest amount that would be an acceptable new bid.

        Bids must be at least the starting bid *and* strictly greater than any
        existing bid, so the bar is whichever of the two is higher -- plus one
        cent when the current price already comes from a bid.
        """
        top = self.highest_bid
        if top is None:
            return self.starting_bid
        return top.amount + Decimal('0.01')


class Bid(models.Model):
    """An amount a user has offered for a listing."""

    listing = models.ForeignKey(
        Listing,
        on_delete=models.CASCADE,
        related_name='bids',
    )
    bidder = models.ForeignKey(
        User,
        on_delete=models.CASCADE,
        related_name='bids',
    )
    amount = models.DecimalField(
        max_digits=10,
        decimal_places=2,
        validators=[MinValueValidator(0)],
    )
    created_at = models.DateTimeField(default=timezone.now)

    class Meta:
        ordering = ['-amount', 'created_at']

    def __str__(self):
        return f'{self.amount} on {self.listing}'


class Comment(models.Model):
    """A message left by a user on a listing."""

    listing = models.ForeignKey(
        Listing,
        on_delete=models.CASCADE,
        related_name='comments',
    )
    author = models.ForeignKey(
        User,
        on_delete=models.CASCADE,
        related_name='comments',
    )
    body = models.TextField()
    created_at = models.DateTimeField(default=timezone.now)

    class Meta:
        ordering = ['created_at']

    def __str__(self):
        return f'Comment by {self.author} on {self.listing}'

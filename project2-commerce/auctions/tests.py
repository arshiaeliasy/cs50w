"""Tests for the auctions app, covering the core CS50W Commerce flows."""

from decimal import Decimal

from django.contrib.auth import get_user_model
from django.test import TestCase
from django.urls import reverse

from .models import Bid, Category, Comment, Listing

User = get_user_model()

PASSWORD = 'test-pass-12345'


class BaseCommerceTestCase(TestCase):
    """Shared fixtures: two users, a category and one open listing."""

    def setUp(self):
        self.alice = User.objects.create_user(username='alice', password=PASSWORD)
        self.bob = User.objects.create_user(username='bob', password=PASSWORD)
        self.category = Category.objects.create(name='Electronics')
        self.listing = Listing.objects.create(
            title='Vintage Keyboard',
            description='A restored mechanical keyboard.',
            starting_bid=Decimal('50.00'),
            category=self.category,
            owner=self.alice,
        )

    def login(self, user):
        self.assertTrue(self.client.login(username=user.username, password=PASSWORD))


# --------------------------------------------------------------------------- #
# Model rules
# --------------------------------------------------------------------------- #

class ListingModelTests(BaseCommerceTestCase):
    def test_current_price_falls_back_to_starting_bid(self):
        self.assertEqual(self.listing.current_price, Decimal('50.00'))

    def test_current_price_uses_highest_bid(self):
        Bid.objects.create(listing=self.listing, bidder=self.bob, amount=Decimal('65.00'))
        Bid.objects.create(listing=self.listing, bidder=self.alice, amount=Decimal('55.00'))
        self.assertEqual(self.listing.current_price, Decimal('65.00'))

    def test_minimum_bid_is_starting_bid_when_no_bids(self):
        self.assertEqual(self.listing.minimum_bid(), Decimal('50.00'))

    def test_minimum_bid_beats_existing_bid_by_one_cent(self):
        Bid.objects.create(listing=self.listing, bidder=self.bob, amount=Decimal('65.00'))
        self.assertEqual(self.listing.minimum_bid(), Decimal('65.01'))

    def test_watchlist_is_a_many_to_many_relationship(self):
        self.listing.watchers.add(self.bob)
        self.assertIn(self.listing, self.bob.watchlist.all())
        self.listing.watchers.remove(self.bob)
        self.assertNotIn(self.listing, self.bob.watchlist.all())


# --------------------------------------------------------------------------- #
# Create listing
# --------------------------------------------------------------------------- #

class CreateListingTests(BaseCommerceTestCase):
    def test_login_required(self):
        response = self.client.get(reverse('auctions:create_listing'))
        self.assertEqual(response.status_code, 302)
        self.assertIn(reverse('auctions:login'), response.url)

    def test_valid_listing_is_created_and_owned_by_poster(self):
        self.login(self.bob)
        response = self.client.post(
            reverse('auctions:create_listing'),
            {
                'title': 'Brass Compass',
                'description': 'Still finds north.',
                'starting_bid': '18.50',
                'image_url': '',
                'category': self.category.id,
            },
        )
        listing = Listing.objects.get(title='Brass Compass')
        self.assertEqual(listing.owner, self.bob)
        self.assertTrue(listing.is_active)
        self.assertEqual(listing.starting_bid, Decimal('18.50'))
        self.assertRedirects(response, reverse('auctions:listing', args=[listing.id]))

    def test_non_numeric_starting_bid_is_rejected(self):
        self.login(self.bob)
        response = self.client.post(
            reverse('auctions:create_listing'),
            {
                'title': 'Bad bid',
                'description': 'desc',
                'starting_bid': 'not-a-number',
                'category': '',
            },
        )
        self.assertEqual(response.status_code, 200)
        self.assertFormError(response.context['form'], 'starting_bid',
                             'Enter a number.')
        self.assertFalse(Listing.objects.filter(title='Bad bid').exists())

    def test_negative_starting_bid_is_rejected(self):
        self.login(self.bob)
        response = self.client.post(
            reverse('auctions:create_listing'),
            {
                'title': 'Negative',
                'description': 'desc',
                'starting_bid': '-5.00',
                'category': '',
            },
        )
        self.assertEqual(response.status_code, 200)
        self.assertTrue(response.context['form'].errors.get('starting_bid'))
        self.assertFalse(Listing.objects.filter(title='Negative').exists())

    def test_missing_title_is_rejected(self):
        self.login(self.bob)
        response = self.client.post(
            reverse('auctions:create_listing'),
            {'title': '', 'description': 'desc', 'starting_bid': '10.00'},
        )
        self.assertEqual(response.status_code, 200)
        self.assertTrue(response.context['form'].errors.get('title'))

    def test_image_and_category_are_optional(self):
        self.login(self.bob)
        self.client.post(
            reverse('auctions:create_listing'),
            {
                'title': 'No extras',
                'description': 'Minimal listing.',
                'starting_bid': '1.00',
                'image_url': '',
                'category': '',
            },
        )
        listing = Listing.objects.get(title='No extras')
        self.assertEqual(listing.image_url, '')
        self.assertIsNone(listing.category)


# --------------------------------------------------------------------------- #
# Index / categories / listing page
# --------------------------------------------------------------------------- #

class BrowsingTests(BaseCommerceTestCase):
    def test_index_lists_active_listings_only(self):
        closed = Listing.objects.create(
            title='Closed lot',
            description='done',
            starting_bid=Decimal('5.00'),
            owner=self.alice,
            is_active=False,
        )
        response = self.client.get(reverse('auctions:index'))
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, self.listing.title)
        self.assertNotContains(response, closed.title)

    def test_listing_page_shows_details(self):
        response = self.client.get(reverse('auctions:listing', args=[self.listing.id]))
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, 'Vintage Keyboard')
        self.assertContains(response, 'A restored mechanical keyboard.')
        self.assertContains(response, 'alice')
        self.assertContains(response, 'Electronics')

    def test_category_page_shows_only_active_listings_in_that_category(self):
        other = Category.objects.create(name='Toys')
        active_other = Listing.objects.create(
            title='Tin Robot',
            description='Wind-up.',
            starting_bid=Decimal('12.00'),
            category=other,
            owner=self.bob,
        )
        response = self.client.get(reverse('auctions:category', args=[self.category.id]))
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, self.listing.title)
        self.assertNotContains(response, active_other.title)

    def test_categories_page_lists_every_category(self):
        response = self.client.get(reverse('auctions:categories'))
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, 'Electronics')


# --------------------------------------------------------------------------- #
# Bidding
# --------------------------------------------------------------------------- #

class BiddingTests(BaseCommerceTestCase):
    def bid_url(self):
        return reverse('auctions:place_bid', args=[self.listing.id])

    def test_anonymous_user_cannot_bid(self):
        response = self.client.post(self.bid_url(), {'amount': '100.00'})
        self.assertEqual(response.status_code, 302)
        self.assertIn(reverse('auctions:login'), response.url)
        self.assertEqual(Bid.objects.count(), 0)

    def test_bid_below_starting_bid_is_rejected(self):
        self.login(self.bob)
        response = self.client.post(self.bid_url(), {'amount': '10.00'}, follow=True)
        self.assertEqual(Bid.objects.count(), 0)
        self.assertContains(response, 'at least the starting bid')

    def test_bid_equal_to_starting_bid_is_accepted(self):
        self.login(self.bob)
        self.client.post(self.bid_url(), {'amount': '50.00'}, follow=True)
        self.assertEqual(Bid.objects.count(), 1)

    def test_bid_not_greater_than_existing_bid_is_rejected(self):
        Bid.objects.create(listing=self.listing, bidder=self.alice, amount=Decimal('75.00'))
        self.login(self.bob)
        response = self.client.post(self.bid_url(), {'amount': '75.00'}, follow=True)
        self.assertEqual(Bid.objects.count(), 1)
        self.assertContains(response, 'greater than the current highest bid')

    def test_valid_higher_bid_is_accepted_and_becomes_current_price(self):
        Bid.objects.create(listing=self.listing, bidder=self.alice, amount=Decimal('75.00'))
        self.login(self.bob)
        self.client.post(self.bid_url(), {'amount': '80.00'}, follow=True)

        self.listing.refresh_from_db()
        self.assertEqual(self.listing.current_price, Decimal('80.00'))
        self.assertEqual(self.listing.highest_bid.bidder, self.bob)

    def test_non_numeric_bid_is_rejected(self):
        self.login(self.bob)
        response = self.client.post(self.bid_url(), {'amount': 'free'}, follow=True)
        self.assertEqual(Bid.objects.count(), 0)
        self.assertContains(response, 'Enter a number')

    def test_cannot_bid_on_closed_listing(self):
        self.listing.is_active = False
        self.listing.save(update_fields=['is_active'])
        self.login(self.bob)
        response = self.client.post(self.bid_url(), {'amount': '999.00'}, follow=True)
        self.assertEqual(Bid.objects.count(), 0)
        self.assertContains(response, 'auction is closed')


# --------------------------------------------------------------------------- #
# Closing the auction
# --------------------------------------------------------------------------- #

class CloseAuctionTests(BaseCommerceTestCase):
    def close_url(self):
        return reverse('auctions:close_listing', args=[self.listing.id])

    def test_only_owner_can_close(self):
        self.login(self.bob)
        self.client.post(self.close_url(), follow=True)
        self.listing.refresh_from_db()
        self.assertTrue(self.listing.is_active)

    def test_owner_closes_auction(self):
        self.login(self.alice)
        self.client.post(self.close_url(), follow=True)
        self.listing.refresh_from_db()
        self.assertFalse(self.listing.is_active)

    def test_highest_bidder_is_reported_as_winner_and_told_so(self):
        Bid.objects.create(listing=self.listing, bidder=self.bob, amount=Decimal('90.00'))
        Bid.objects.create(listing=self.listing, bidder=self.alice, amount=Decimal('60.00'))

        self.login(self.alice)  # the owner closes it
        self.client.post(self.close_url())

        # The winner, on the closed listing page, is told they won.
        self.login(self.bob)
        response = self.client.get(reverse('auctions:listing', args=[self.listing.id]))
        self.assertTrue(response.context['user_won'])
        self.assertContains(response, 'you won this auction')

        # A losing bidder is told they did not win.
        self.login(self.alice)
        response = self.client.get(reverse('auctions:listing', args=[self.listing.id]))
        self.assertFalse(response.context['user_won'])
        self.assertContains(response, 'did not win this auction')

    def test_close_with_no_bids_reports_no_winner(self):
        self.login(self.alice)
        response = self.client.post(self.close_url(), follow=True)
        self.assertContains(response, 'no bids')
        self.assertIsNone(response.context['listing'].highest_bid)

    def test_anonymous_user_cannot_close(self):
        response = self.client.post(self.close_url())
        self.assertEqual(response.status_code, 302)
        self.listing.refresh_from_db()
        self.assertTrue(self.listing.is_active)


# --------------------------------------------------------------------------- #
# Watchlist
# --------------------------------------------------------------------------- #

class WatchlistTests(BaseCommerceTestCase):
    def toggle_url(self):
        return reverse('auctions:toggle_watchlist', args=[self.listing.id])

    def test_anonymous_user_cannot_use_watchlist(self):
        response = self.client.post(self.toggle_url())
        self.assertEqual(response.status_code, 302)
        self.assertIn(reverse('auctions:login'), response.url)

        response = self.client.get(reverse('auctions:watchlist'))
        self.assertEqual(response.status_code, 302)

    def test_add_then_remove(self):
        self.login(self.bob)

        self.client.post(self.toggle_url())
        self.assertIn(self.listing, self.bob.watchlist.all())

        self.client.post(self.toggle_url())
        self.assertNotIn(self.listing, self.bob.watchlist.all())

    def test_watchlist_page_lists_watched_listings(self):
        other = Listing.objects.create(
            title='Unwatched lot',
            description='nope',
            starting_bid=Decimal('3.00'),
            owner=self.alice,
        )
        self.listing.watchers.add(self.bob)
        self.login(self.bob)

        response = self.client.get(reverse('auctions:watchlist'))
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, self.listing.title)
        self.assertNotContains(response, other.title)

    def test_removing_from_watchlist_page_stays_on_watchlist(self):
        self.listing.watchers.add(self.bob)
        self.login(self.bob)
        response = self.client.post(self.toggle_url(), {'next': 'watchlist'})
        self.assertRedirects(response, reverse('auctions:watchlist'))
        self.assertNotIn(self.listing, self.bob.watchlist.all())


# --------------------------------------------------------------------------- #
# Comments
# --------------------------------------------------------------------------- #

class CommentTests(BaseCommerceTestCase):
    def comment_url(self):
        return reverse('auctions:add_comment', args=[self.listing.id])

    def test_anonymous_user_cannot_comment(self):
        response = self.client.post(self.comment_url(), {'body': 'hi'})
        self.assertEqual(response.status_code, 302)
        self.assertIn(reverse('auctions:login'), response.url)
        self.assertEqual(Comment.objects.count(), 0)

    def test_signed_in_user_can_comment(self):
        self.login(self.bob)
        self.client.post(self.comment_url(), {'body': 'Is the box included?'})
        comment = Comment.objects.get()
        self.assertEqual(comment.author, self.bob)
        self.assertEqual(comment.listing, self.listing)

    def test_comment_is_displayed_with_author_name(self):
        Comment.objects.create(listing=self.listing, author=self.bob, body='Nice item.')
        response = self.client.get(reverse('auctions:listing', args=[self.listing.id]))
        self.assertContains(response, 'Nice item.')
        self.assertContains(response, 'bob')

    def test_empty_comment_is_rejected(self):
        self.login(self.bob)
        self.client.post(self.comment_url(), {'body': '   '})
        self.assertEqual(Comment.objects.count(), 0)


# --------------------------------------------------------------------------- #
# Authentication
# --------------------------------------------------------------------------- #

class AuthTests(BaseCommerceTestCase):
    def test_register_creates_and_signs_in_user(self):
        response = self.client.post(
            reverse('auctions:register'),
            {
                'username': 'newbie',
                'password1': 'a-strong-pass-42',
                'password2': 'a-strong-pass-42',
            },
            follow=True,
        )
        self.assertTrue(User.objects.filter(username='newbie').exists())
        self.assertTrue(response.context['user'].is_authenticated)

    def test_login_with_valid_credentials(self):
        response = self.client.post(
            reverse('auctions:login'),
            {'username': 'alice', 'password': PASSWORD},
            follow=True,
        )
        self.assertTrue(response.context['user'].is_authenticated)

    def test_login_with_invalid_credentials_shows_error(self):
        response = self.client.post(
            reverse('auctions:login'),
            {'username': 'alice', 'password': 'wrong'},
        )
        self.assertContains(response, 'Invalid username and/or password')

    def test_logout_signs_user_out(self):
        self.login(self.bob)
        response = self.client.get(reverse('auctions:logout'), follow=True)
        self.assertFalse(response.context['user'].is_authenticated)


# --------------------------------------------------------------------------- #
# Demo data
# --------------------------------------------------------------------------- #

class SeedDemoCommandTests(TestCase):
    def test_seed_demo_is_idempotent_and_leaves_closed_winners(self):
        from io import StringIO

        from django.core.management import call_command

        call_command('seed_demo', stdout=StringIO())
        listings = Listing.objects.count()
        bids = Bid.objects.count()

        self.assertGreater(listings, 0)
        self.assertGreater(bids, 0)

        # Every closed listing should have a determinable winner.
        for listing in Listing.objects.filter(is_active=False):
            self.assertIsNotNone(listing.highest_bid, f'{listing} has no bids')

        # Running it again must not duplicate rows.
        call_command('seed_demo', stdout=StringIO())
        self.assertEqual(Listing.objects.count(), listings)
        self.assertEqual(Bid.objects.count(), bids)

"""Views for the auctions app.

Access rules are enforced here rather than only in the templates: every view
that creates or mutates data is wrapped in ``@login_required`` and re-checks
ownership/permissions before acting.
"""

from django.contrib import messages
from django.contrib.auth import authenticate, login, logout
from django.contrib.auth.decorators import login_required
from django.db import transaction
from django.http import HttpResponseRedirect
from django.shortcuts import get_object_or_404, redirect, render
from django.views.decorators.http import require_POST

from .forms import BidForm, CommentForm, ListingForm, RegistrationForm
from .models import Bid, Category, Listing


# --------------------------------------------------------------------------- #
# Browsing
# --------------------------------------------------------------------------- #

def index(request):
    """The default route: every currently active listing."""
    listings = (
        Listing.objects.filter(is_active=True)
        .select_related('owner', 'category')
        .prefetch_related('bids')
    )
    return render(
        request,
        'auctions/index.html',
        {
            'listings': listings,
            'categories': Category.objects.all(),
            'watching': _watched_ids(request),
        },
    )


def category_view(request, category_id):
    """All *active* listings inside one category."""
    category = get_object_or_404(Category, pk=category_id)
    listings = (
        Listing.objects.filter(is_active=True, category=category)
        .select_related('owner')
        .prefetch_related('bids')
    )
    return render(
        request,
        'auctions/category.html',
        {
            'category': category,
            'listings': listings,
            'categories': Category.objects.all(),
            'watching': _watched_ids(request),
        },
    )


def categories_view(request):
    """A page listing every category that has at least one active listing."""
    categories = Category.objects.all().prefetch_related('listings')
    return render(request, 'auctions/categories.html', {'categories': categories})


def listing_view(request, listing_id):
    """Details of one listing, plus the bid / watchlist / comment controls."""
    listing = get_object_or_404(
        Listing.objects.select_related('owner', 'category').prefetch_related(
            'bids__bidder', 'comments__author'
        ),
        pk=listing_id,
    )

    is_owner = request.user.is_authenticated and listing.owner_id == request.user.id
    on_watchlist = (
        request.user.is_authenticated
        and listing.watchers.filter(pk=request.user.pk).exists()
    )
    top_bid = listing.highest_bid
    winner = top_bid.bidder if top_bid is not None else None

    context = {
        'listing': listing,
        'bid_form': BidForm(listing=listing),
        'comment_form': CommentForm(),
        'is_owner': is_owner,
        'is_closed': not listing.is_active,
        'on_watchlist': on_watchlist,
        'highest_bid': top_bid,
        'winner': winner,
        'user_won': (
            not listing.is_active
            and request.user.is_authenticated
            and winner is not None
            and winner.pk == request.user.pk
        ),
    }
    return render(request, 'auctions/listing.html', context)


# --------------------------------------------------------------------------- #
# Listings
# --------------------------------------------------------------------------- #

@login_required
def create_listing(request):
    """Create a listing owned by the signed-in user."""
    if request.method == 'POST':
        form = ListingForm(request.POST)
        if form.is_valid():
            listing = form.save(commit=False)
            listing.owner = request.user
            listing.is_active = True
            listing.save()
            form.save_m2m()
            messages.success(request, f'"{listing.title}" is now live.')
            return redirect('auctions:listing', listing_id=listing.pk)
    else:
        form = ListingForm()

    return render(request, 'auctions/create_listing.html', {'form': form})


@login_required
@require_POST
def close_listing(request, listing_id):
    """Close an auction. Only its owner may do so."""
    listing = get_object_or_404(Listing, pk=listing_id)

    if listing.owner_id != request.user.id:
        messages.error(request, 'Only the seller can close this auction.')
        return redirect('auctions:listing', listing_id=listing.pk)

    if listing.is_active:
        listing.is_active = False
        listing.save(update_fields=['is_active'])
        winner = listing.highest_bid
        if winner is not None:
            messages.success(
                request,
                f'Auction closed. {winner.bidder.username} won with '
                f'${winner.amount:.2f}.',
            )
        else:
            messages.info(request, 'Auction closed with no bids; nobody won.')

    return redirect('auctions:listing', listing_id=listing.pk)


@login_required
def watchlist_view(request):
    """Every listing the signed-in user is watching."""
    listings = (
        request.user.watchlist.select_related('owner', 'category').prefetch_related('bids')
    )
    return render(
        request,
        'auctions/watchlist.html',
        {
            'listings': listings,
            'watching': _watched_ids(request),
            'categories': Category.objects.all(),
        },
    )


@login_required
@require_POST
def toggle_watchlist(request, listing_id):
    """Add or remove a listing from the signed-in user's watchlist."""
    listing = get_object_or_404(Listing, pk=listing_id)

    if listing.watchers.filter(pk=request.user.pk).exists():
        listing.watchers.remove(request.user)
        messages.info(request, f'Removed "{listing.title}" from your watchlist.')
    else:
        listing.watchers.add(request.user)
        messages.success(request, f'Added "{listing.title}" to your watchlist.')

    if request.POST.get('next') == 'watchlist':
        return redirect('auctions:watchlist')
    return redirect('auctions:listing', listing_id=listing.pk)


# --------------------------------------------------------------------------- #
# Bids and comments
# --------------------------------------------------------------------------- #

@login_required
@require_POST
def place_bid(request, listing_id):
    """Accept a bid if -- and only if -- it satisfies the auction rules.

    ``BidForm`` performs the amount checks; this view additionally refuses
    bids on closed auctions before the form is even consulted.
    """
    listing = get_object_or_404(Listing, pk=listing_id)

    if not listing.is_active:
        messages.error(request, 'This auction is closed; no more bids are accepted.')
        return redirect('auctions:listing', listing_id=listing.pk)

    form = BidForm(request.POST, listing=listing)
    if form.is_valid():
        with transaction.atomic():
            # Re-read the top bid inside the transaction so a concurrent bid
            # cannot slip in between validation and insert.
            listing = Listing.objects.select_for_update().get(pk=listing.pk)
            amount = form.cleaned_data['amount']
            top = listing.highest_bid
            if amount < listing.starting_bid or (top is not None and amount <= top.amount):
                messages.error(
                    request,
                    'Someone else bid first. Your bid must beat the current price.',
                )
                return redirect('auctions:listing', listing_id=listing.pk)

            Bid.objects.create(listing=listing, bidder=request.user, amount=amount)
        messages.success(request, f'Your bid of ${amount:.2f} was placed.')
    else:
        for error in form.errors.get('amount', []):
            messages.error(request, error)

    return redirect('auctions:listing', listing_id=listing.pk)


@login_required
@require_POST
def add_comment(request, listing_id):
    """Add a comment to a listing."""
    listing = get_object_or_404(Listing, pk=listing_id)
    form = CommentForm(request.POST)

    if form.is_valid():
        comment = form.save(commit=False)
        comment.listing = listing
        comment.author = request.user
        comment.save()
        messages.success(request, 'Comment posted.')
    else:
        messages.error(request, 'Your comment cannot be empty.')

    return redirect('auctions:listing', listing_id=listing.pk)


# --------------------------------------------------------------------------- #
# Authentication
# --------------------------------------------------------------------------- #

def login_view(request):
    """Render and process the sign-in form."""
    if request.user.is_authenticated:
        return redirect('auctions:index')

    if request.method == 'POST':
        username = request.POST.get('username', '')
        password = request.POST.get('password', '')
        user = authenticate(request, username=username, password=password)
        if user is not None:
            login(request, user)
            next_url = request.POST.get('next') or request.GET.get('next')
            if next_url:
                return HttpResponseRedirect(next_url)
            return redirect('auctions:index')
        return render(
            request,
            'auctions/login.html',
            {'message': 'Invalid username and/or password.', 'next': request.POST.get('next', '')},
        )

    return render(request, 'auctions/login.html', {'next': request.GET.get('next', '')})


def logout_view(request):
    """Sign the user out and return to the index."""
    logout(request)
    return redirect('auctions:index')


def register(request):
    """Create a new account and sign the new user straight in."""
    if request.user.is_authenticated:
        return redirect('auctions:index')

    if request.method == 'POST':
        form = RegistrationForm(request.POST)
        if form.is_valid():
            user = form.save()
            login(request, user)
            messages.success(request, f'Welcome, {user.username}!')
            return redirect('auctions:index')
    else:
        form = RegistrationForm()

    return render(request, 'auctions/register.html', {'form': form})


# --------------------------------------------------------------------------- #
# Helpers
# --------------------------------------------------------------------------- #

def _watched_ids(request):
    """Set of listing ids the current user watches (empty for anonymous)."""
    if not request.user.is_authenticated:
        return set()
    return set(request.user.watchlist.values_list('pk', flat=True))

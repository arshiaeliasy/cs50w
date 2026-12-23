"""Admin registration so staff can manage every model from the Django admin."""

from django.contrib import admin
from django.contrib.auth.admin import UserAdmin

from .models import Bid, Category, Comment, Listing, User


@admin.register(User)
class AuctionUserAdmin(UserAdmin):
    """Keep the standard user admin; the custom model has no extra fields."""


@admin.register(Category)
class CategoryAdmin(admin.ModelAdmin):
    list_display = ('name', 'listing_count')
    search_fields = ('name',)

    @admin.display(description='Listings')
    def listing_count(self, obj):
        return obj.listings.count()


class BidInline(admin.TabularInline):
    model = Bid
    extra = 0
    fields = ('bidder', 'amount', 'created_at')
    readonly_fields = ('created_at',)


class CommentInline(admin.TabularInline):
    model = Comment
    extra = 0
    fields = ('author', 'body', 'created_at')
    readonly_fields = ('created_at',)


@admin.register(Listing)
class ListingAdmin(admin.ModelAdmin):
    list_display = (
        'title',
        'owner',
        'category',
        'starting_bid',
        'current_price_display',
        'is_active',
        'created_at',
    )
    list_filter = ('is_active', 'category', 'created_at')
    search_fields = ('title', 'description', 'owner__username')
    list_editable = ('is_active',)
    readonly_fields = ('created_at',)
    inlines = (BidInline, CommentInline)
    filter_horizontal = ('watchers',)
    fieldsets = (
        (None, {'fields': ('title', 'description', 'owner')}),
        ('Auction', {'fields': ('starting_bid', 'category', 'is_active', 'created_at')}),
        ('Presentation', {'fields': ('image_url',)}),
        ('Watchlist', {'fields': ('watchers',)}),
    )

    @admin.display(description='Current price')
    def current_price_display(self, obj):
        return f'${obj.current_price:.2f}'


@admin.register(Bid)
class BidAdmin(admin.ModelAdmin):
    list_display = ('listing', 'bidder', 'amount', 'created_at')
    list_filter = ('created_at', 'bidder')
    search_fields = ('listing__title', 'bidder__username')
    readonly_fields = ('created_at',)


@admin.register(Comment)
class CommentAdmin(admin.ModelAdmin):
    list_display = ('listing', 'author', 'short_body', 'created_at')
    list_filter = ('created_at', 'author')
    search_fields = ('listing__title', 'author__username', 'body')
    readonly_fields = ('created_at',)

    @admin.display(description='Comment')
    def short_body(self, obj):
        return obj.body[:60] + ('...' if len(obj.body) > 60 else '')

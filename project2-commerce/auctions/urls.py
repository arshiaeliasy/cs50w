"""URL routes for the auctions app."""

from django.urls import path

from . import views

app_name = 'auctions'

urlpatterns = [
    path('', views.index, name='index'),
    path('login', views.login_view, name='login'),
    path('logout', views.logout_view, name='logout'),
    path('register', views.register, name='register'),
    path('create', views.create_listing, name='create_listing'),
    path('watchlist', views.watchlist_view, name='watchlist'),
    path('categories', views.categories_view, name='categories'),
    path('categories/<int:category_id>', views.category_view, name='category'),
    path('listing/<int:listing_id>', views.listing_view, name='listing'),
    path('listing/<int:listing_id>/bid', views.place_bid, name='place_bid'),
    path('listing/<int:listing_id>/close', views.close_listing, name='close_listing'),
    path('listing/<int:listing_id>/comment', views.add_comment, name='add_comment'),
    path('listing/<int:listing_id>/watch', views.toggle_watchlist, name='toggle_watchlist'),
]

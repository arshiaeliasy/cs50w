"""Forms used by the auctions app.

``BidForm`` re-implements the bid rules server-side so that the rules hold even
if a client posts a crafted request that never touched the rendered page.
"""

from decimal import Decimal

from django import forms
from django.contrib.auth import get_user_model
from django.contrib.auth.forms import UserCreationForm

from .models import Category, Comment, Listing


class RegistrationForm(UserCreationForm):
    """Sign-up form bound to the project's user model.

    ``django.contrib.auth.forms.UserCreationForm`` hard-codes
    ``Meta.model = auth.User``. Because this project swaps in
    ``auctions.User`` (``AUTH_USER_MODEL``), that reference resolves to a
    model Django no longer manages, so the model is bound here instead.
    """

    class Meta(UserCreationForm.Meta):
        model = get_user_model()
        fields = ('username', 'email')


class ListingForm(forms.ModelForm):
    """Create a new listing."""

    class Meta:
        model = Listing
        fields = ['title', 'description', 'starting_bid', 'image_url', 'category']
        widgets = {
            'title': forms.TextInput(attrs={'placeholder': 'Vintage wristwatch'}),
            'description': forms.Textarea(attrs={'rows': 5}),
            'starting_bid': forms.NumberInput(attrs={'step': '0.01', 'min': '0'}),
            'image_url': forms.URLInput(attrs={'placeholder': 'https://example.com/photo.jpg'}),
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields['category'].queryset = Category.objects.all()
        self.fields['category'].empty_label = '-- No category --'
        self.fields['category'].required = False
        self.fields['image_url'].required = False
        self.fields['starting_bid'].min_value = Decimal('0')
        self.fields['starting_bid'].widget.attrs['min'] = '0'

    def clean_starting_bid(self):
        bid = self.cleaned_data['starting_bid']
        if bid is None or bid < 0:
            raise forms.ValidationError('The starting bid must be zero or greater.')
        return bid

    def clean_title(self):
        title = self.cleaned_data['title'].strip()
        if not title:
            raise forms.ValidationError('Please give the listing a title.')
        return title


class BidForm(forms.Form):
    """Place a bid on a listing."""

    amount = forms.DecimalField(
        max_digits=10,
        decimal_places=2,
        widget=forms.NumberInput(attrs={'step': '0.01', 'min': '0'}),
    )

    def __init__(self, *args, listing=None, **kwargs):
        super().__init__(*args, **kwargs)
        self.listing = listing

    def clean_amount(self):
        amount = self.cleaned_data['amount']

        if self.listing is None:
            return amount

        if not self.listing.is_active:
            raise forms.ValidationError('This auction is closed; no more bids are accepted.')

        if amount < self.listing.starting_bid:
            raise forms.ValidationError(
                f'Your bid must be at least the starting bid of '
                f'${self.listing.starting_bid:.2f}.'
            )

        top = self.listing.highest_bid
        if top is not None and amount <= top.amount:
            raise forms.ValidationError(
                f'Your bid must be greater than the current highest bid of '
                f'${top.amount:.2f}.'
            )

        return amount


class CommentForm(forms.ModelForm):
    """Leave a comment on a listing."""

    class Meta:
        model = Comment
        fields = ['body']
        widgets = {
            'body': forms.Textarea(attrs={'rows': 3, 'placeholder': 'Add a comment...'}),
        }
        labels = {'body': ''}

    def clean_body(self):
        body = self.cleaned_data['body'].strip()
        if not body:
            raise forms.ValidationError('A comment cannot be empty.')
        return body

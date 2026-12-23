"""Forms for the Mail application (account registration)."""

from django import forms
from django.contrib.auth.forms import UserCreationForm
from django.contrib.auth.models import User


class RegisterForm(UserCreationForm):
    """Sign-up form that requires a unique, non-empty email address.

    ``User.email`` is not unique at the database level in Django's built-in
    model, so uniqueness is enforced here in the form.
    """

    email = forms.EmailField(
        required=True,
        label="Email address",
        help_text="Any address works here - emails stay inside this app.",
    )

    class Meta(UserCreationForm.Meta):
        model = User
        fields = ("username", "email")

    def clean_email(self):
        email = self.cleaned_data["email"].strip()
        if User.objects.filter(email__iexact=email).exists():
            raise forms.ValidationError(
                "An account with that email address already exists."
            )
        return email

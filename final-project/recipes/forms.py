"""Forms for recipes.

The recipe form is a plain ``ModelForm`` for the recipe itself plus two
``inlineformset_factory`` formsets (ingredients and steps). Using formsets
instead of hand-rolled ``request.POST.getlist`` parsing gives us real
server-side validation for free -- a zero or negative quantity, or a blank
title, renders as an inline error next to the offending row.
"""

from django import forms
from django.forms import inlineformset_factory

from .models import Ingredient, MealPlanEntry, Recipe, Step, Tag


class RecipeForm(forms.ModelForm):
    """Recipe fields plus a comma-separated tag box."""

    tag_text = forms.CharField(
        required=False,
        label='Tags',
        widget=forms.TextInput(
            attrs={'placeholder': 'vegetarian, quick, one-pot'}
        ),
        help_text='Comma-separated. Tags you already use are reused.',
    )

    class Meta:
        model = Recipe
        fields = ['title', 'description', 'servings', 'prep_minutes', 'image']
        widgets = {
            'title': forms.TextInput(attrs={'placeholder': 'Lemon garlic pasta'}),
            'description': forms.Textarea(
                attrs={'rows': 3, 'placeholder': 'What makes this one good?'}
            ),
            'servings': forms.NumberInput(attrs={'min': 1}),
            'prep_minutes': forms.NumberInput(attrs={'min': 0, 'step': 5}),
        }

    def __init__(self, *args, owner=None, **kwargs):
        super().__init__(*args, **kwargs)
        self.owner = owner
        if self.instance.pk and not self.is_bound:
            self.fields['tag_text'].initial = ', '.join(
                tag.name for tag in self.instance.tags.all()
            )

    def clean_title(self):
        title = (self.cleaned_data.get('title') or '').strip()
        if not title:
            raise forms.ValidationError('Please give the recipe a title.')
        return title

    def clean_prep_minutes(self):
        minutes = self.cleaned_data.get('prep_minutes')
        if minutes is not None and minutes > 24 * 60:
            raise forms.ValidationError('Prep time looks unrealistic (over 24 hours).')
        return minutes

    def save(self, commit=True):
        recipe = super().save(commit=commit)
        if commit:
            self.save_tags(recipe)
        return recipe

    def save_tags(self, recipe):
        """Replace the recipe's tags with whatever the text box now holds.

        ``Tag`` rows are created per owner, so this can never attach another
        user's tag object to this recipe.
        """
        tags = Tag.tags_from_text(self.owner or recipe.owner, self.cleaned_data.get('tag_text'))
        recipe.tags.set(tags)


IngredientFormSet = inlineformset_factory(
    Recipe,
    Ingredient,
    fields=['name', 'quantity', 'unit', 'position'],
    extra=0,
    can_delete=True,
    widgets={
        'name': forms.TextInput(attrs={'placeholder': 'Ingredient'}),
        'quantity': forms.NumberInput(attrs={'min': '0.01', 'step': 'any'}),
        'unit': forms.TextInput(attrs={'placeholder': 'g / ml / tbsp'}),
        'position': forms.HiddenInput(),
    },
)

StepFormSet = inlineformset_factory(
    Recipe,
    Step,
    fields=['text', 'position'],
    extra=0,
    can_delete=True,
    widgets={
        'text': forms.Textarea(attrs={'rows': 2, 'placeholder': 'Describe this step'}),
        'position': forms.HiddenInput(),
    },
)


class MealPlanEntryForm(forms.Form):
    """Validation for the JSON API used by the planner's drag-and-drop.

    The API is handed raw JSON rather than a form-encoded body, so this form
    exists purely to validate the primitive values (date, slot, servings)
    before the view resolves the recipe with an ownership-scoped queryset.
    """

    recipe_id = forms.IntegerField(min_value=1)
    date = forms.DateField()
    meal = forms.ChoiceField(choices=MealPlanEntry.MEAL_CHOICES)
    servings = forms.IntegerField(min_value=1, required=False, initial=1)

    def clean_servings(self):
        """Cap the scaling factor the shopping list will apply.

        Without a ceiling, a single mistyped plan entry could balloon every
        ingredient quantity in the week.
        """
        servings = self.cleaned_data.get('servings')
        if servings is not None and servings > 100:
            raise forms.ValidationError('That is too many servings for one meal (max 100).')
        return servings

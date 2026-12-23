"""Test suite for Recipe Box + Meal Planner.

Coverage maps to the project requirements:

* ``AccessControlTests``      -- auth gating and per-user ownership isolation
* ``RecipeCrudTests``         -- create/read/update/delete, validation errors
* ``IngredientAndStepTests``  -- related models and formset handling
* ``SearchApiTests``          -- live search across title, tag and ingredient
* ``FavouriteTests``          -- favourite toggling persisted server-side
* ``PlannerApiTests``         -- slot create, move, swap, delete
* ``ShoppingListTests``       -- aggregation rules and tick persistence
* ``SecurityTests``           -- CSRF and method restrictions on mutations
"""

import datetime
import json
from decimal import Decimal

from django.contrib.auth import get_user_model
from django.test import Client, TestCase
from django.urls import reverse

from .models import (
    Ingredient,
    MealPlanEntry,
    Recipe,
    ShoppingItem,
    Step,
    Tag,
    aggregate_shopping_list,
    week_start_for,
)

User = get_user_model()


class BaseDataMixin:
    """Helpers shared by the test cases."""

    @classmethod
    def setUpTestData(cls):
        cls.password = 'alicepass123'
        cls.bob_password = 'bobpass123'
        cls.alice = User.objects.create_user(username='alice', password=cls.password)
        cls.bob = User.objects.create_user(username='bob', password=cls.bob_password)
        cls.today = datetime.date.today()
        cls.monday = week_start_for(cls.today)

    def make_recipe(self, owner, title='Test Recipe', servings=2, **kwargs):
        recipe = Recipe.objects.create(
            owner=owner, title=title, servings=servings,
            description=kwargs.pop('description', 'A test recipe.'),
            prep_minutes=kwargs.pop('prep_minutes', 20),
            **kwargs,
        )
        return recipe

    def add_ingredient(self, recipe, name, quantity, unit='', position=0):
        return Ingredient.objects.create(
            recipe=recipe, name=name, quantity=Decimal(str(quantity)),
            unit=unit, position=position,
        )

    def add_step(self, recipe, text, position=0):
        return Step.objects.create(recipe=recipe, text=text, position=position)

    def login(self, user):
        password = self.bob_password if user.username == 'bob' else self.password
        self.assertTrue(self.client.login(username=user.username, password=password))


class AccessControlTests(BaseDataMixin, TestCase):
    """Every page and endpoint requires a session, and data is per-user."""

    def test_anonymous_is_redirected_from_pages(self):
        protected = [
            reverse('recipes:dashboard'),
            reverse('recipes:recipe_list'),
            reverse('recipes:recipe_create'),
            reverse('recipes:planner'),
            reverse('recipes:shopping_list'),
        ]
        for url in protected:
            with self.subTest(url=url):
                response = self.client.get(url)
                self.assertEqual(response.status_code, 302)
                self.assertIn(reverse('recipes:login'), response['Location'])

    def test_anonymous_api_calls_are_redirected_not_served(self):
        recipe = self.make_recipe(self.alice)
        calls = [
            ('get', reverse('recipes:api_recipe_search')),
            ('post', reverse('recipes:api_recipe_favourite', args=[recipe.pk])),
            ('post', reverse('recipes:api_plan_entry')),
            ('get', reverse('recipes:api_shopping_list')),
        ]
        for method, url in calls:
            with self.subTest(url=url):
                response = getattr(self.client, method)(url, content_type='application/json')
                self.assertEqual(response.status_code, 302)

    def test_login_then_logout(self):
        self.assertTrue(self.client.login(username='alice', password='alicepass123'))
        self.assertEqual(self.client.get(reverse('recipes:dashboard')).status_code, 200)
        self.client.post(reverse('recipes:logout'))
        self.assertEqual(self.client.get(reverse('recipes:dashboard')).status_code, 302)

    def test_registration_creates_user_and_logs_in(self):
        response = self.client.post(
            reverse('recipes:register'),
            {
                'username': 'newcomer',
                'password1': 'a-very-good-password-42',
                'password2': 'a-very-good-password-42',
            },
            follow=True,
        )
        self.assertEqual(response.status_code, 200)
        self.assertTrue(User.objects.filter(username='newcomer').exists())
        # The nav for a logged-in user is rendered on the dashboard.
        self.assertContains(response, 'newcomer')

    def test_other_users_recipe_detail_is_not_found(self):
        """Alice's recipe must 404 for Bob -- and not 403, which would confirm
        that the id exists."""
        recipe = self.make_recipe(self.alice, title="Alice's Secret")
        self.login(self.bob)
        response = self.client.get(reverse('recipes:recipe_detail', args=[recipe.pk]))
        self.assertEqual(response.status_code, 404)

    def test_other_users_recipe_cannot_be_edited_or_deleted(self):
        recipe = self.make_recipe(self.alice)
        self.login(self.bob)

        self.assertEqual(
            self.client.get(reverse('recipes:recipe_edit', args=[recipe.pk])).status_code, 404
        )
        self.assertEqual(
            self.client.post(reverse('recipes:recipe_edit', args=[recipe.pk]), {}).status_code, 404
        )
        self.assertEqual(
            self.client.post(reverse('recipes:recipe_delete', args=[recipe.pk])).status_code, 404
        )
        self.assertTrue(Recipe.objects.filter(pk=recipe.pk).exists())

    def test_recipe_list_only_shows_own_recipes(self):
        self.make_recipe(self.alice, title='Alice Pasta')
        self.make_recipe(self.bob, title='Bob Curry')
        self.login(self.alice)
        response = self.client.get(reverse('recipes:recipe_list'))
        self.assertContains(response, 'Alice Pasta')
        self.assertNotContains(response, 'Bob Curry')

    def test_api_ownership_isolation(self):
        """Bob cannot favourite, plan away, or tick Alice's data."""
        alice_recipe = self.make_recipe(self.alice)
        entry = MealPlanEntry.objects.create(
            owner=self.alice, recipe=alice_recipe, date=self.monday, meal='dinner'
        )
        item = ShoppingItem.objects.create(
            owner=self.alice, week_start=self.monday, name='Flour', unit='g', quantity=100
        )

        self.login(self.bob)
        cases = [
            ('post', reverse('recipes:api_recipe_favourite', args=[alice_recipe.pk])),
            ('post', reverse('recipes:api_plan_move', args=[entry.pk])),
            ('delete', reverse('recipes:api_plan_delete', args=[entry.pk])),
            ('post', reverse('recipes:api_shopping_toggle', args=[item.pk])),
        ]
        for method, url in cases:
            with self.subTest(url=url):
                response = getattr(self.client, method)(
                    url, data=json.dumps({}), content_type='application/json'
                )
                self.assertEqual(response.status_code, 404)

        alice_recipe.refresh_from_db()
        item.refresh_from_db()
        self.assertFalse(alice_recipe.is_favourite)
        self.assertFalse(item.is_checked)
        self.assertTrue(MealPlanEntry.objects.filter(pk=entry.pk).exists())

    def test_search_api_never_leaks_other_users_recipes(self):
        self.make_recipe(self.alice, title='Alice Secret Stew')
        self.add_ingredient(self.make_recipe(self.bob), 'Onion', 1, 'whole')
        self.login(self.bob)
        response = self.client.get(reverse('recipes:api_recipe_search'), {'q': 'Secret'})
        payload = response.json()
        self.assertEqual(payload['count'], 0)
        self.assertEqual(payload['results'], [])


class RecipeCrudTests(BaseDataMixin, TestCase):
    def setUp(self):
        self.login(self.alice)

    def test_create_recipe_with_ingredients_and_steps(self):
        response = self.client.post(
            reverse('recipes:recipe_create'),
            {
                'title': 'Tomato Soup',
                'description': 'Roasted first.',
                'servings': 4,
                'prep_minutes': 45,
                'tag_text': 'soup, vegan',
                # Management form: two ingredients, two steps.
                'ingredients-TOTAL_FORMS': '2',
                'ingredients-INITIAL_FORMS': '0',
                'ingredients-MIN_NUM_FORMS': '0',
                'ingredients-MAX_NUM_FORMS': '1000',
                'ingredients-0-name': 'Tomatoes',
                'ingredients-0-quantity': '1200',
                'ingredients-0-unit': 'g',
                'ingredients-0-position': '0',
                'ingredients-1-name': 'Garlic',
                'ingredients-1-quantity': '6',
                'ingredients-1-unit': 'cloves',
                'ingredients-1-position': '1',
                'steps-TOTAL_FORMS': '2',
                'steps-INITIAL_FORMS': '0',
                'steps-MIN_NUM_FORMS': '0',
                'steps-MAX_NUM_FORMS': '1000',
                'steps-0-text': 'Roast the tomatoes.',
                'steps-0-position': '0',
                'steps-1-text': 'Blend with stock.',
                'steps-1-position': '1',
            },
            follow=True,
        )
        self.assertEqual(response.status_code, 200)

        recipe = Recipe.objects.get(title='Tomato Soup')
        self.assertEqual(recipe.owner, self.alice)
        self.assertEqual(recipe.ingredients.count(), 2)
        self.assertEqual(recipe.steps.count(), 2)
        # Tag text became real Tag rows owned by the same user.
        self.assertEqual(
            sorted(recipe.tags.values_list('name', flat=True)), ['soup', 'vegan']
        )
        self.assertTrue(all(tag.owner == self.alice for tag in recipe.tags.all()))

    def test_blank_title_is_rejected(self):
        response = self.client.post(
            reverse('recipes:recipe_create'),
            {
                'title': '   ',
                'description': '',
                'servings': 2,
                'prep_minutes': 10,
                'tag_text': '',
                'ingredients-TOTAL_FORMS': '0',
                'ingredients-INITIAL_FORMS': '0',
                'ingredients-MIN_NUM_FORMS': '0',
                'ingredients-MAX_NUM_FORMS': '1000',
                'steps-TOTAL_FORMS': '0',
                'steps-INITIAL_FORMS': '0',
                'steps-MIN_NUM_FORMS': '0',
                'steps-MAX_NUM_FORMS': '1000',
            },
        )
        self.assertEqual(response.status_code, 200)  # re-rendered, not redirected
        self.assertEqual(Recipe.objects.count(), 0)
        # A whitespace-only title is reported as a missing title.
        self.assertContains(response, 'This field is required.')

    def test_zero_quantity_ingredient_is_rejected(self):
        response = self.client.post(
            reverse('recipes:recipe_create'),
            {
                'title': 'Bad Recipe',
                'servings': 2,
                'prep_minutes': 10,
                'tag_text': '',
                'ingredients-TOTAL_FORMS': '1',
                'ingredients-INITIAL_FORMS': '0',
                'ingredients-MIN_NUM_FORMS': '0',
                'ingredients-MAX_NUM_FORMS': '1000',
                'ingredients-0-name': 'Flour',
                'ingredients-0-quantity': '0',
                'ingredients-0-unit': 'g',
                'ingredients-0-position': '0',
                'steps-TOTAL_FORMS': '0',
                'steps-INITIAL_FORMS': '0',
                'steps-MIN_NUM_FORMS': '0',
                'steps-MAX_NUM_FORMS': '1000',
            },
        )
        self.assertEqual(response.status_code, 200)
        self.assertEqual(Recipe.objects.count(), 0)
        self.assertContains(response, 'greater than zero')

    def test_update_recipe_replaces_tags(self):
        recipe = self.make_recipe(self.alice, title='Old Title')
        recipe.tags.set([Tag.objects.create(owner=self.alice, name='old')])

        self.client.post(
            reverse('recipes:recipe_edit', args=[recipe.pk]),
            {
                'title': 'New Title',
                'description': 'Updated.',
                'servings': 3,
                'prep_minutes': 25,
                'tag_text': 'fresh',
                'ingredients-TOTAL_FORMS': '0',
                'ingredients-INITIAL_FORMS': '0',
                'ingredients-MIN_NUM_FORMS': '0',
                'ingredients-MAX_NUM_FORMS': '1000',
                'steps-TOTAL_FORMS': '0',
                'steps-INITIAL_FORMS': '0',
                'steps-MIN_NUM_FORMS': '0',
                'steps-MAX_NUM_FORMS': '1000',
            },
        )
        recipe.refresh_from_db()
        self.assertEqual(recipe.title, 'New Title')
        self.assertEqual(recipe.owner, self.alice)
        self.assertEqual(list(recipe.tags.values_list('name', flat=True)), ['fresh'])

    def test_delete_recipe(self):
        recipe = self.make_recipe(self.alice)
        response = self.client.post(reverse('recipes:recipe_delete', args=[recipe.pk]))
        self.assertEqual(response.status_code, 302)
        self.assertFalse(Recipe.objects.filter(pk=recipe.pk).exists())

    def test_delete_is_post_only(self):
        recipe = self.make_recipe(self.alice)
        response = self.client.get(reverse('recipes:recipe_delete', args=[recipe.pk]))
        self.assertEqual(response.status_code, 405)
        self.assertTrue(Recipe.objects.filter(pk=recipe.pk).exists())

    def test_cascade_delete_removes_children(self):
        recipe = self.make_recipe(self.alice)
        self.add_ingredient(recipe, 'Flour', 100, 'g')
        self.add_step(recipe, 'Mix.')
        MealPlanEntry.objects.create(
            owner=self.alice, recipe=recipe, date=self.monday, meal='lunch'
        )
        recipe.delete()
        self.assertEqual(Ingredient.objects.count(), 0)
        self.assertEqual(Step.objects.count(), 0)
        self.assertEqual(MealPlanEntry.objects.count(), 0)


class IngredientAndStepTests(BaseDataMixin, TestCase):
    """Ingredients and steps are separate models with their own ordering."""

    def setUp(self):
        self.login(self.alice)
        self.recipe = self.make_recipe(self.alice)

    def test_ingredients_are_ordered_by_position(self):
        self.add_ingredient(self.recipe, 'Third', 3, 'g', position=2)
        self.add_ingredient(self.recipe, 'First', 1, 'g', position=0)
        self.add_ingredient(self.recipe, 'Second', 2, 'g', position=1)
        self.assertEqual(
            [i.name for i in self.recipe.ingredients.all()], ['First', 'Second', 'Third']
        )

    def test_steps_are_ordered_by_position(self):
        self.add_step(self.recipe, 'Boil.', position=1)
        self.add_step(self.recipe, 'Serve.', position=2)
        self.add_step(self.recipe, 'Chop.', position=0)
        self.assertEqual(
            [s.text for s in self.recipe.steps.all()], ['Chop.', 'Boil.', 'Serve.']
        )

    def test_quantity_display_drops_trailing_zeros(self):
        whole = self.add_ingredient(self.recipe, 'Eggs', 2, 'whole')
        fractional = self.add_ingredient(self.recipe, 'Milk', '1.50', 'ml')
        self.assertEqual(whole.display_quantity, '2')
        self.assertEqual(fractional.display_quantity, '1.5')
        self.assertEqual(whole.display, '2 whole Eggs')

    def test_prep_display_formats_hours(self):
        self.recipe.prep_minutes = 45
        self.assertEqual(self.recipe.prep_display, '45 min')
        self.recipe.prep_minutes = 120
        self.assertEqual(self.recipe.prep_display, '2 h')
        self.recipe.prep_minutes = 150
        self.assertEqual(self.recipe.prep_display, '2 h 30 min')

    def test_edit_formset_deletes_a_row(self):
        first = self.add_ingredient(self.recipe, 'Keep me', 1, 'g', position=0)
        second = self.add_ingredient(self.recipe, 'Delete me', 2, 'g', position=1)

        self.client.post(
            reverse('recipes:recipe_edit', args=[self.recipe.pk]),
            {
                'title': self.recipe.title,
                'description': self.recipe.description,
                'servings': self.recipe.servings,
                'prep_minutes': self.recipe.prep_minutes,
                'tag_text': '',
                'ingredients-TOTAL_FORMS': '2',
                'ingredients-INITIAL_FORMS': '2',
                'ingredients-MIN_NUM_FORMS': '0',
                'ingredients-MAX_NUM_FORMS': '1000',
                'ingredients-0-id': str(first.pk),
                'ingredients-0-name': 'Keep me',
                'ingredients-0-quantity': '1',
                'ingredients-0-unit': 'g',
                'ingredients-0-position': '0',
                'ingredients-1-id': str(second.pk),
                'ingredients-1-name': 'Delete me',
                'ingredients-1-quantity': '2',
                'ingredients-1-unit': 'g',
                'ingredients-1-position': '1',
                'ingredients-1-DELETE': 'on',
                'steps-TOTAL_FORMS': '0',
                'steps-INITIAL_FORMS': '0',
                'steps-MIN_NUM_FORMS': '0',
                'steps-MAX_NUM_FORMS': '1000',
            },
        )
        self.assertEqual(
            list(self.recipe.ingredients.values_list('name', flat=True)), ['Keep me']
        )


class SearchApiTests(BaseDataMixin, TestCase):
    def setUp(self):
        self.login(self.alice)

        self.pasta = self.make_recipe(self.alice, title='Lemon Garlic Pasta')
        self.add_ingredient(self.pasta, 'Spaghetti', 200, 'g')
        self.pasta.tags.set([Tag.objects.create(owner=self.alice, name='quick')])

        self.curry = self.make_recipe(self.alice, title='Chickpea Curry')
        self.add_ingredient(self.curry, 'Chickpeas', 800, 'g')

        self.soup = self.make_recipe(self.alice, title='Roast Tomato Soup')
        self.add_ingredient(self.soup, 'Tomatoes', 1200, 'g')

    def search(self, **params):
        return self.client.get(reverse('recipes:api_recipe_search'), params).json()

    def test_matches_title(self):
        payload = self.search(q='pasta')
        self.assertEqual([r['title'] for r in payload['results']], ['Lemon Garlic Pasta'])

    def test_matches_tag_name(self):
        payload = self.search(q='quick')
        self.assertEqual([r['title'] for r in payload['results']], ['Lemon Garlic Pasta'])
        self.assertIn('quick', payload['results'][0]['tags'])

    def test_matches_ingredient_name(self):
        """The headline feature: searching an ingredient finds its recipe."""
        payload = self.search(q='chickpeas')
        self.assertEqual([r['title'] for r in payload['results']], ['Chickpea Curry'])

    def test_no_results_returns_empty_payload(self):
        payload = self.search(q='zzzznotathing')
        self.assertEqual(payload['count'], 0)
        self.assertEqual(payload['results'], [])

    def test_favourites_filter(self):
        Recipe.objects.filter(pk=self.curry.pk).update(is_favourite=True)
        payload = self.search(favourites='1')
        self.assertEqual([r['title'] for r in payload['results']], ['Chickpea Curry'])

    def test_results_are_paginated(self):
        for index in range(9):
            self.make_recipe(self.alice, title=f'Bulk Recipe {index}')
        payload = self.search()
        self.assertEqual(payload['count'], 12)
        self.assertEqual(len(payload['results']), 6)   # RECIPES_PER_PAGE
        self.assertTrue(payload['has_next'])
        self.assertEqual(payload['num_pages'], 2)

        second = self.search(page=2)
        self.assertEqual(len(second['results']), 6)
        self.assertFalse(second['has_next'])

    def test_duplicate_matches_are_not_repeated(self):
        """A recipe matching on both title and ingredient must appear once."""
        self.add_ingredient(self.curry, 'Curry powder', 2, 'tbsp')
        self.curry.tags.set([Tag.objects.create(owner=self.alice, name='curry night')])
        payload = self.search(q='curry')
        titles = [r['title'] for r in payload['results']]
        self.assertEqual(titles.count('Chickpea Curry'), 1)

    def test_bad_page_number_is_a_400(self):
        response = self.client.get(reverse('recipes:api_recipe_search'), {'page': 'nonsense'})
        self.assertEqual(response.status_code, 400)
        self.assertFalse(response.json()['ok'])


class FavouriteTests(BaseDataMixin, TestCase):
    def setUp(self):
        self.login(self.alice)
        self.recipe = self.make_recipe(self.alice)

    def test_favourite_toggles_and_persists(self):
        url = reverse('recipes:api_recipe_favourite', args=[self.recipe.pk])

        first = self.client.post(url, data=json.dumps({}), content_type='application/json')
        self.assertEqual(first.status_code, 200)
        self.assertTrue(first.json()['is_favourite'])
        self.recipe.refresh_from_db()
        self.assertTrue(self.recipe.is_favourite)

        second = self.client.post(url, data=json.dumps({}), content_type='application/json')
        self.assertFalse(second.json()['is_favourite'])
        self.recipe.refresh_from_db()
        self.assertFalse(self.recipe.is_favourite)

    def test_explicit_value_is_respected(self):
        url = reverse('recipes:api_recipe_favourite', args=[self.recipe.pk])
        response = self.client.post(
            url,
            data=json.dumps({'is_favourite': True}),
            content_type='application/json',
        )
        self.assertTrue(response.json()['is_favourite'])
        # Idempotent: sending true twice leaves it true.
        response = self.client.post(
            url,
            data=json.dumps({'is_favourite': True}),
            content_type='application/json',
        )
        self.assertTrue(response.json()['is_favourite'])

    def test_favourite_count_is_per_user(self):
        self.make_recipe(self.bob, is_favourite=True)
        url = reverse('recipes:api_recipe_favourite', args=[self.recipe.pk])
        response = self.client.post(url, data=json.dumps({}), content_type='application/json')
        self.assertEqual(response.json()['favourite_count'], 1)

    def test_get_is_not_allowed(self):
        response = self.client.get(reverse('recipes:api_recipe_favourite', args=[self.recipe.pk]))
        self.assertEqual(response.status_code, 405)


class PlannerApiTests(BaseDataMixin, TestCase):
    def setUp(self):
        self.login(self.alice)
        self.pasta = self.make_recipe(self.alice, title='Pasta')
        self.curry = self.make_recipe(self.alice, title='Curry')

    def create_entry(self, recipe, date, meal, servings=1):
        return self.client.post(
            reverse('recipes:api_plan_entry'),
            data=json.dumps(
                {
                    'recipe_id': recipe.pk,
                    'date': date.isoformat(),
                    'meal': meal,
                    'servings': servings,
                }
            ),
            content_type='application/json',
        )

    def test_create_entry_returns_201(self):
        response = self.create_entry(self.pasta, self.monday, 'dinner', 2)
        self.assertEqual(response.status_code, 201)
        payload = response.json()
        self.assertTrue(payload['created'])
        self.assertEqual(payload['entry']['meal'], 'dinner')
        self.assertEqual(MealPlanEntry.objects.count(), 1)

    def test_second_recipe_in_same_slot_replaces_and_returns_200(self):
        self.create_entry(self.pasta, self.monday, 'dinner')
        response = self.create_entry(self.curry, self.monday, 'dinner')
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()['replaced'], 'Pasta')
        self.assertEqual(MealPlanEntry.objects.count(), 1)
        self.assertEqual(MealPlanEntry.objects.get().recipe, self.curry)

    def test_unknown_recipe_id_is_404(self):
        response = self.client.post(
            reverse('recipes:api_plan_entry'),
            data=json.dumps(
                {'recipe_id': 999999, 'date': self.monday.isoformat(), 'meal': 'dinner'}
            ),
            content_type='application/json',
        )
        self.assertEqual(response.status_code, 404)

    def test_invalid_meal_slot_is_400(self):
        response = self.client.post(
            reverse('recipes:api_plan_entry'),
            data=json.dumps(
                {'recipe_id': self.pasta.pk, 'date': self.monday.isoformat(), 'meal': 'brunch'}
            ),
            content_type='application/json',
        )
        self.assertEqual(response.status_code, 400)
        self.assertFalse(response.json()['ok'])

    def test_move_entry_to_an_empty_slot(self):
        self.create_entry(self.pasta, self.monday, 'dinner')
        entry = MealPlanEntry.objects.get()

        response = self.client.post(
            reverse('recipes:api_plan_move', args=[entry.pk]),
            data=json.dumps({'date': (self.monday + datetime.timedelta(days=2)).isoformat(),
                             'meal': 'lunch'}),
            content_type='application/json',
        )
        self.assertEqual(response.status_code, 200)
        entry.refresh_from_db()
        self.assertEqual(entry.meal, 'lunch')
        self.assertEqual(entry.date, self.monday + datetime.timedelta(days=2))

    def test_move_onto_occupied_slot_swaps(self):
        self.create_entry(self.pasta, self.monday, 'dinner')
        self.create_entry(self.curry, self.monday + datetime.timedelta(days=1), 'lunch')
        pasta_entry = MealPlanEntry.objects.get(recipe=self.pasta)

        response = self.client.post(
            reverse('recipes:api_plan_move', args=[pasta_entry.pk]),
            data=json.dumps({'date': (self.monday + datetime.timedelta(days=1)).isoformat(),
                             'meal': 'lunch'}),
            content_type='application/json',
        )
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()['swapped_with']['recipe_title'], 'Curry')

        pasta_entry.refresh_from_db()
        curry_entry = MealPlanEntry.objects.get(recipe=self.curry)
        self.assertEqual((pasta_entry.date, pasta_entry.meal),
                         (self.monday + datetime.timedelta(days=1), 'lunch'))
        self.assertEqual((curry_entry.date, curry_entry.meal), (self.monday, 'dinner'))
        self.assertEqual(MealPlanEntry.objects.count(), 2)

    def test_move_with_bad_date_is_400(self):
        self.create_entry(self.pasta, self.monday, 'dinner')
        entry = MealPlanEntry.objects.get()
        response = self.client.post(
            reverse('recipes:api_plan_move', args=[entry.pk]),
            data=json.dumps({'date': 'not-a-date', 'meal': 'lunch'}),
            content_type='application/json',
        )
        self.assertEqual(response.status_code, 400)

    def test_delete_entry(self):
        self.create_entry(self.pasta, self.monday, 'dinner')
        entry = MealPlanEntry.objects.get()
        response = self.client.delete(reverse('recipes:api_plan_delete', args=[entry.pk]))
        self.assertEqual(response.status_code, 200)
        self.assertFalse(MealPlanEntry.objects.filter(pk=entry.pk).exists())

    def test_unique_slot_constraint_holds_in_the_database(self):
        MealPlanEntry.objects.create(
            owner=self.alice, recipe=self.pasta, date=self.monday, meal='dinner'
        )
        from django.db import IntegrityError, transaction

        with self.assertRaises(IntegrityError):
            with transaction.atomic():
                MealPlanEntry.objects.create(
                    owner=self.alice, recipe=self.curry, date=self.monday, meal='dinner'
                )


class ShoppingListTests(BaseDataMixin, TestCase):
    def setUp(self):
        self.login(self.alice)

    def test_week_start_for_returns_monday(self):
        # 2026-12-04 is a Friday.
        self.assertEqual(week_start_for(datetime.date(2026, 12, 4)),
                         datetime.date(2026, 11, 30))
        self.assertEqual(week_start_for(datetime.date(2026, 11, 30)),
                         datetime.date(2026, 11, 30))

    def test_same_ingredient_and_unit_is_summed(self):
        pasta = self.make_recipe(self.alice, title='Pasta', servings=2)
        self.add_ingredient(pasta, 'Flour', 200, 'g')
        bread = self.make_recipe(self.alice, title='Bread', servings=2)
        self.add_ingredient(bread, 'Flour', 300, 'g')

        # One slot can only hold one meal, so use two slots in the same week.
        # Each recipe is planned for its own serving count (2), so no scaling.
        MealPlanEntry.objects.create(
            owner=self.alice, recipe=pasta, date=self.monday, meal='dinner', servings=2
        )
        MealPlanEntry.objects.create(
            owner=self.alice, recipe=bread,
            date=self.monday + datetime.timedelta(days=1), meal='dinner', servings=2,
        )

        items = aggregate_shopping_list(self.alice, self.monday)
        flour = [item for item in items if item.name == 'Flour']
        self.assertEqual(len(flour), 1)
        self.assertEqual(flour[0].quantity, Decimal('500.00'))
        self.assertEqual(flour[0].unit, 'g')

    def test_same_ingredient_different_units_stay_separate(self):
        """'2 tbsp olive oil' must not be merged with '30 ml olive oil'."""
        pasta = self.make_recipe(self.alice, title='Pasta', servings=2)
        self.add_ingredient(pasta, 'Olive oil', 2, 'tbsp')
        salad = self.make_recipe(self.alice, title='Salad', servings=2)
        self.add_ingredient(salad, 'Olive oil', 30, 'ml')

        # Two different days, so both entries coexist in the week, each
        # planned for the recipe's own serving count (2).
        MealPlanEntry.objects.create(
            owner=self.alice, recipe=pasta, date=self.monday, meal='dinner', servings=2
        )
        MealPlanEntry.objects.create(
            owner=self.alice, recipe=salad,
            date=self.monday + datetime.timedelta(days=1), meal='lunch', servings=2,
        )

        items = aggregate_shopping_list(self.alice, self.monday)
        oil = [item for item in items if item.name == 'Olive oil']
        self.assertEqual(len(oil), 2)
        self.assertEqual(
            sorted((item.quantity, item.unit) for item in oil),
            [(Decimal('2.00'), 'tbsp'), (Decimal('30.00'), 'ml')],
        )

    def test_one_serving_of_a_two_serving_recipe_is_halved(self):
        """Planning a recipe for fewer people than it serves scales down."""
        recipe = self.make_recipe(self.alice, title='Soup', servings=2)
        self.add_ingredient(recipe, 'Stock', 800, 'ml')
        MealPlanEntry.objects.create(
            owner=self.alice, recipe=recipe, date=self.monday, meal='dinner', servings=1
        )
        items = aggregate_shopping_list(self.alice, self.monday)
        self.assertEqual(items.get(name='Stock').quantity, Decimal('400.00'))

    def test_quantities_scale_with_planned_servings(self):
        """A recipe that serves 2, planned for 4 people, counts twice."""
        recipe = self.make_recipe(self.alice, title='Soup', servings=2)
        self.add_ingredient(recipe, 'Tomatoes', 500, 'g')
        MealPlanEntry.objects.create(
            owner=self.alice, recipe=recipe, date=self.monday, meal='dinner', servings=4
        )
        items = aggregate_shopping_list(self.alice, self.monday)
        self.assertEqual(items.get(name='Tomatoes').quantity, Decimal('1000.00'))

    def test_only_the_requested_week_is_aggregated(self):
        recipe = self.make_recipe(self.alice, title='Soup', servings=1)
        self.add_ingredient(recipe, 'Carrots', 100, 'g')
        MealPlanEntry.objects.create(
            owner=self.alice, recipe=recipe, date=self.monday, meal='dinner'
        )
        MealPlanEntry.objects.create(
            owner=self.alice, recipe=recipe,
            date=self.monday + datetime.timedelta(days=8), meal='dinner',
        )
        items = aggregate_shopping_list(self.alice, self.monday)
        self.assertEqual(items.count(), 1)
        self.assertEqual(items[0].quantity, Decimal('100.00'))

    def test_regeneration_removes_lines_no_longer_planned(self):
        recipe = self.make_recipe(self.alice, title='Soup', servings=1)
        self.add_ingredient(recipe, 'Carrots', 100, 'g')
        entry = MealPlanEntry.objects.create(
            owner=self.alice, recipe=recipe, date=self.monday, meal='dinner'
        )
        aggregate_shopping_list(self.alice, self.monday)
        self.assertEqual(ShoppingItem.objects.count(), 1)

        entry.delete()
        aggregate_shopping_list(self.alice, self.monday)
        self.assertEqual(ShoppingItem.objects.count(), 0)

    def test_regeneration_keeps_manual_items(self):
        recipe = self.make_recipe(self.alice, title='Soup', servings=1)
        self.add_ingredient(recipe, 'Carrots', 100, 'g')
        MealPlanEntry.objects.create(
            owner=self.alice, recipe=recipe, date=self.monday, meal='dinner'
        )
        aggregate_shopping_list(self.alice, self.monday)

        ShoppingItem.objects.create(
            owner=self.alice, week_start=self.monday, name='Bin bags',
            unit='pack', quantity=1, is_manual=True,
        )
        aggregate_shopping_list(self.alice, self.monday)
        self.assertTrue(ShoppingItem.objects.filter(name='Bin bags').exists())

    def test_other_users_ingredients_never_leak_in(self):
        mine = self.make_recipe(self.alice, title='Mine', servings=1)
        self.add_ingredient(mine, 'Rice', 100, 'g')
        theirs = self.make_recipe(self.bob, title='Theirs', servings=1)
        self.add_ingredient(theirs, 'Saffron', 1, 'g')

        MealPlanEntry.objects.create(owner=self.alice, recipe=mine, date=self.monday, meal='dinner')
        MealPlanEntry.objects.create(owner=self.bob, recipe=theirs, date=self.monday, meal='dinner')

        items = aggregate_shopping_list(self.alice, self.monday)
        self.assertEqual([item.name for item in items], ['Rice'])

    def test_api_get_generates_the_list(self):
        recipe = self.make_recipe(self.alice, title='Soup', servings=1)
        self.add_ingredient(recipe, 'Carrots', 100, 'g')
        MealPlanEntry.objects.create(
            owner=self.alice, recipe=recipe, date=self.monday, meal='dinner'
        )

        response = self.client.get(
            reverse('recipes:api_shopping_list'), {'week': self.monday.isoformat()}
        )
        payload = response.json()
        self.assertEqual(response.status_code, 200)
        self.assertEqual(payload['count'], 1)
        self.assertEqual(payload['items'][0]['name'], 'Carrots')
        self.assertEqual(payload['items'][0]['quantity_display'], '100')

    def test_toggle_persists_and_reports_progress(self):
        item = ShoppingItem.objects.create(
            owner=self.alice, week_start=self.monday, name='Flour', unit='g', quantity=500
        )
        ShoppingItem.objects.create(
            owner=self.alice, week_start=self.monday, name='Rice', unit='g', quantity=200
        )

        response = self.client.post(
            reverse('recipes:api_shopping_toggle', args=[item.pk]),
            data=json.dumps({}),
            content_type='application/json',
        )
        self.assertEqual(response.status_code, 200)
        self.assertTrue(response.json()['is_checked'])
        self.assertEqual(response.json()['checked_count'], 1)
        self.assertEqual(response.json()['total_count'], 2)

        item.refresh_from_db()
        self.assertTrue(item.is_checked)

    def test_add_manual_item_merges_with_existing_line(self):
        ShoppingItem.objects.create(
            owner=self.alice, week_start=self.monday, name='Bin bags', unit='pack',
            quantity=1, is_manual=True,
        )
        response = self.client.post(
            reverse('recipes:api_shopping_add'),
            data=json.dumps({'name': 'Bin bags', 'quantity': '2', 'unit': 'pack',
                             'week': self.monday.isoformat()}),
            content_type='application/json',
        )
        self.assertEqual(response.status_code, 200)
        self.assertFalse(response.json()['created'])
        self.assertEqual(ShoppingItem.objects.get().quantity, Decimal('3.00'))

    def test_add_manual_item_rejects_bad_quantity(self):
        for bad in ('0', '-4', 'abc'):
            with self.subTest(quantity=bad):
                response = self.client.post(
                    reverse('recipes:api_shopping_add'),
                    data=json.dumps({'name': 'Thing', 'quantity': bad,
                                     'week': self.monday.isoformat()}),
                    content_type='application/json',
                )
                self.assertEqual(response.status_code, 400)
        self.assertEqual(ShoppingItem.objects.count(), 0)

    def test_shopping_page_renders(self):
        recipe = self.make_recipe(self.alice, title='Soup', servings=1)
        self.add_ingredient(recipe, 'Carrots', 100, 'g')
        MealPlanEntry.objects.create(
            owner=self.alice, recipe=recipe, date=self.monday, meal='dinner'
        )
        response = self.client.get(reverse('recipes:shopping_list'),
                                   {'week': self.monday.isoformat()})
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, 'Carrots')


class SecurityTests(BaseDataMixin, TestCase):
    """CSRF and HTTP-method discipline on the mutable endpoints."""

    def setUp(self):
        self.alice = User.objects.create_user(username='csrf-alice', password='csrfpass123')
        self.password = 'csrfpass123'
        self.recipe = self.make_recipe(self.alice)

    def test_csrf_checks_are_enforced_on_mutations(self):
        strict = Client(enforce_csrf_checks=True)
        strict.login(username='csrf-alice', password='csrfpass123')

        url = reverse('recipes:api_recipe_favourite', args=[self.recipe.pk])
        blocked = strict.post(url, data=json.dumps({}), content_type='application/json')
        self.assertEqual(blocked.status_code, 403)

        self.recipe.refresh_from_db()
        self.assertFalse(self.recipe.is_favourite)

        # With a token it goes through.
        page = strict.get(reverse('recipes:recipe_detail', args=[self.recipe.pk]))
        token = page.cookies['csrftoken'].value
        allowed = strict.post(
            url, data=json.dumps({}), content_type='application/json',
            headers={'x-csrftoken': token},
        )
        self.assertEqual(allowed.status_code, 200)
        self.recipe.refresh_from_db()
        self.assertTrue(self.recipe.is_favourite)

    def test_plan_mutations_are_post_or_delete_only(self):
        self.login(self.alice)
        entry = MealPlanEntry.objects.create(
            owner=self.alice, recipe=self.recipe, date=self.monday, meal='dinner'
        )
        self.assertEqual(
            self.client.get(reverse('recipes:api_plan_entry')).status_code, 405
        )
        self.assertEqual(
            self.client.get(reverse('recipes:api_plan_move', args=[entry.pk])).status_code, 405
        )
        self.assertEqual(
            self.client.get(reverse('recipes:api_plan_delete', args=[entry.pk])).status_code, 405
        )

    def test_malformed_json_body_is_a_400(self):
        self.login(self.alice)
        response = self.client.post(
            reverse('recipes:api_plan_entry'),
            data='{not json at all',
            content_type='application/json',
        )
        self.assertEqual(response.status_code, 400)

    def test_html_is_escaped_in_recipe_content(self):
        """Django autoescaping must neutralise a script tag in user content."""
        hostile = self.make_recipe(self.alice, title='<script>alert(1)</script>')
        self.add_step(hostile, '<img src=x onerror=alert(1)>')
        self.login(self.alice)
        response = self.client.get(reverse('recipes:recipe_detail', args=[hostile.pk]))
        self.assertNotContains(response, '<script>alert(1)</script>')
        self.assertContains(response, '&lt;script&gt;')

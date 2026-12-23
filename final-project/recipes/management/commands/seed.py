"""``manage.py seed`` -- populate the database with demonstrable demo data.

Creates a demo user (``demo`` / ``demo12345`` by default), a handful of
realistic recipes with ingredients and steps, and a partially filled week in
the planner so the shopping list has something to aggregate.

The command is idempotent: running it twice replaces the demo user's recipes
and plan rather than duplicating them.
"""

import datetime

from django.contrib.auth import get_user_model
from django.core.management.base import BaseCommand
from django.db import transaction

from recipes.models import (
    Ingredient,
    MealPlanEntry,
    Recipe,
    Step,
    Tag,
    aggregate_shopping_list,
    week_start_for,
)

# Each recipe: title, description, servings, prep minutes, tags, ingredients
# [(name, quantity, unit)], steps [str].
RECIPES = [
    {
        'title': 'Lemon Garlic Pasta',
        'description': 'Fifteen minutes, one pan of pasta water, and a sauce that '
                       'comes together while the spaghetti cooks.',
        'servings': 2,
        'prep_minutes': 15,
        'tags': ['quick', 'vegetarian', 'pasta'],
        'ingredients': [
            ('Spaghetti', 200, 'g'),
            ('Garlic', 4, 'cloves'),
            ('Lemon', 1, 'whole'),
            ('Olive oil', 3, 'tbsp'),
            ('Parmesan', 40, 'g'),
            ('Chilli flakes', 0.5, 'tsp'),
            ('Parsley', 1, 'handful'),
        ],
        'steps': [
            'Boil the spaghetti in well-salted water until just short of al dente. '
            'Reserve a mug of the cooking water before draining.',
            'Gently fry the sliced garlic and chilli flakes in the olive oil until '
            'fragrant but not coloured, about 90 seconds.',
            'Add the drained pasta to the pan with a splash of the reserved water '
            'and toss vigorously so the starch emulsifies into a glossy sauce.',
            'Off the heat, stir through the lemon zest, lemon juice and grated '
            'parmesan. Loosen with more pasta water if it looks tight.',
            'Season, scatter with chopped parsley and serve immediately.',
        ],
    },
    {
        'title': 'Chickpea and Spinach Curry',
        'description': 'A store-cupboard curry that tastes slow-cooked. Freezes well, '
                       'so make double.',
        'servings': 4,
        'prep_minutes': 40,
        'tags': ['vegan', 'one-pot', 'batch-cook'],
        'ingredients': [
            ('Chickpeas', 800, 'g'),
            ('Spinach', 200, 'g'),
            ('Onion', 2, 'whole'),
            ('Garlic', 5, 'cloves'),
            ('Ginger', 30, 'g'),
            ('Chopped tomatoes', 400, 'g'),
            ('Coconut milk', 400, 'ml'),
            ('Curry powder', 2, 'tbsp'),
            ('Ground cumin', 1, 'tsp'),
            ('Olive oil', 2, 'tbsp'),
            ('Basmati rice', 300, 'g'),
        ],
        'steps': [
            'Soften the diced onion in the oil over a medium heat for 8 minutes, '
            'then add the crushed garlic, grated ginger and dry spices and cook '
            'for another minute until aromatic.',
            'Tip in the tomatoes, coconut milk and drained chickpeas. Simmer '
            'uncovered for 20 minutes so the sauce thickens.',
            'Stir the spinach through in handfuls until wilted, then taste and '
            'adjust the salt and heat.',
            'Meanwhile cook the rice according to the packet, and serve the curry '
            'over it with a wedge of lemon.',
        ],
    },
    {
        'title': 'Sheet-Pan Chicken and Root Vegetables',
        'description': 'Everything on one tray, roasted hard so the edges caramelise.',
        'servings': 4,
        'prep_minutes': 55,
        'tags': ['dinner', 'one-pot', 'high-protein'],
        'ingredients': [
            ('Chicken thighs', 8, 'pieces'),
            ('Potatoes', 700, 'g'),
            ('Carrots', 400, 'g'),
            ('Red onion', 2, 'whole'),
            ('Olive oil', 4, 'tbsp'),
            ('Smoked paprika', 2, 'tsp'),
            ('Dried oregano', 1, 'tbsp'),
            ('Lemon', 1, 'whole'),
        ],
        'steps': [
            'Heat the oven to 220 °C and put a large rimmed tray in to get hot.',
            'Toss the chopped potatoes, carrots and onion wedges with half the oil, '
            'the paprika, oregano and plenty of salt and pepper.',
            'Spread the vegetables on the hot tray in a single layer and roast for '
            '20 minutes.',
            'Nestle the chicken thighs among the vegetables, drizzle the remaining '
            'oil, and roast for a further 25 to 30 minutes until the skin crisps '
            'and the chicken reaches 75 °C.',
            'Squeeze over the lemon and rest for five minutes before serving.',
        ],
    },
    {
        'title': 'Overnight Oats with Berries',
        'description': 'Assembly, not cooking. Make four jars on Sunday and breakfast '
                       'is solved for the week.',
        'servings': 1,
        'prep_minutes': 10,
        'tags': ['breakfast', 'no-cook', 'meal-prep'],
        'ingredients': [
            ('Rolled oats', 60, 'g'),
            ('Milk', 150, 'ml'),
            ('Greek yoghurt', 100, 'g'),
            ('Chia seeds', 1, 'tbsp'),
            ('Honey', 1, 'tsp'),
            ('Blueberries', 80, 'g'),
        ],
        'steps': [
            'Stir the oats, milk, yoghurt, chia seeds and honey together in a jar.',
            'Cover and refrigerate overnight, or for at least four hours.',
            'Top with the berries just before eating so they stay firm.',
        ],
    },
    {
        'title': 'Thai-Style Cucumber Salad',
        'description': 'Sharp, sweet and crunchy — the thing to eat next to anything rich.',
        'servings': 4,
        'prep_minutes': 15,
        'tags': ['side', 'no-cook', 'quick'],
        'ingredients': [
            ('Cucumber', 2, 'whole'),
            ('Red onion', 1, 'whole'),
            ('Rice vinegar', 3, 'tbsp'),
            ('Soy sauce', 1, 'tbsp'),
            ('Sesame oil', 1, 'tsp'),
            ('Sugar', 2, 'tsp'),
            ('Peanuts', 40, 'g'),
            ('Coriander', 1, 'handful'),
        ],
        'steps': [
            'Slice the cucumbers thinly, salt them lightly and leave in a colander '
            'for 10 minutes, then pat dry.',
            'Whisk the vinegar, soy sauce, sesame oil and sugar until the sugar '
            'dissolves.',
            'Toss the cucumber and thinly sliced onion through the dressing.',
            'Finish with crushed peanuts and coriander just before serving.',
        ],
    },
    {
        'title': 'Mushroom Risotto',
        'description': 'Stirring is the whole recipe. Worth it.',
        'servings': 3,
        'prep_minutes': 45,
        'tags': ['vegetarian', 'comfort', 'dinner'],
        'ingredients': [
            ('Arborio rice', 300, 'g'),
            ('Mushrooms', 400, 'g'),
            ('Vegetable stock', 1200, 'ml'),
            ('Onion', 1, 'whole'),
            ('Garlic', 3, 'cloves'),
            ('Butter', 50, 'g'),
            ('Parmesan', 60, 'g'),
            ('White wine', 150, 'ml'),
        ],
        'steps': [
            'Keep the stock at a bare simmer in a pan next to where you will cook '
            'the rice.',
            'Fry the sliced mushrooms in half the butter over a high heat until '
            'golden, then set aside.',
            'Sweat the finely chopped onion and garlic in the same pan, add the '
            'rice and toast for a minute until the grains look translucent at '
            'the edges.',
            'Pour in the wine and stir until absorbed, then add the hot stock a '
            'ladle at a time, stirring, for about 18 minutes.',
            'Fold the mushrooms back in with the remaining butter and the parmesan. '
            'Rest for two minutes, then serve.',
        ],
    },
    {
        'title': 'Black Bean Quesadillas',
        'description': 'Lunch in ten minutes from things already in the cupboard.',
        'servings': 2,
        'prep_minutes': 20,
        'tags': ['lunch', 'quick', 'vegetarian'],
        'ingredients': [
            ('Tortillas', 4, 'whole'),
            ('Black beans', 400, 'g'),
            ('Cheddar', 120, 'g'),
            ('Sweetcorn', 150, 'g'),
            ('Spring onion', 3, 'whole'),
            ('Ground cumin', 1, 'tsp'),
            ('Lime', 1, 'whole'),
        ],
        'steps': [
            'Mash the drained beans roughly with the cumin, lime juice and a pinch '
            'of salt.',
            'Spread over half of each tortilla, top with cheese, sweetcorn and '
            'sliced spring onion, then fold over.',
            'Dry-fry in a hot pan for two to three minutes per side until crisp and '
            'the cheese has melted.',
            'Cut into wedges and serve with salsa or soured cream.',
        ],
    },
    {
        'title': 'Roast Tomato Soup',
        'description': 'Roasting first is what makes this taste like more than the sum '
                       'of its parts.',
        'servings': 4,
        'prep_minutes': 50,
        'tags': ['soup', 'vegan', 'batch-cook'],
        'ingredients': [
            ('Tomatoes', 1200, 'g'),
            ('Red pepper', 2, 'whole'),
            ('Onion', 2, 'whole'),
            ('Garlic', 6, 'cloves'),
            ('Olive oil', 3, 'tbsp'),
            ('Vegetable stock', 700, 'ml'),
            ('Basil', 1, 'handful'),
        ],
        'steps': [
            'Heat the oven to 200 °C. Halve the tomatoes and peppers and quarter the '
            'onions; spread everything on a tray with the unpeeled garlic.',
            'Drizzle with the oil, season generously and roast for 35 minutes until '
            'the edges blacken in places.',
            'Squeeze the garlic out of its skins and blitz everything with the hot '
            'stock until smooth.',
            'Adjust the seasoning and finish with torn basil.',
        ],
    },
]

# A deliberately partial week: Monday to Wednesday filled, the rest empty, so a
# reviewer can see both a populated grid and the "+ Add" affordance.
PLAN_TEMPLATE = [
    (0, 'breakfast', 'Overnight Oats with Berries', 2),
    (0, 'lunch', 'Black Bean Quesadillas', 2),
    (0, 'dinner', 'Chickpea and Spinach Curry', 4),
    (1, 'breakfast', 'Overnight Oats with Berries', 2),
    (1, 'dinner', 'Sheet-Pan Chicken and Root Vegetables', 4),
    (2, 'breakfast', 'Overnight Oats with Berries', 1),
    (2, 'lunch', 'Thai-Style Cucumber Salad', 4),
    (2, 'dinner', 'Lemon Garlic Pasta', 2),
    (4, 'dinner', 'Mushroom Risotto', 3),
]


class Command(BaseCommand):
    help = 'Create a demo user, sample recipes with ingredients and steps, and a partial week plan.'

    def add_arguments(self, parser):
        parser.add_argument('--username', default='demo')
        parser.add_argument('--password', default='demo12345')
        parser.add_argument(
            '--no-plan',
            action='store_true',
            help='Skip creating planner entries.',
        )

    @transaction.atomic
    def handle(self, *args, **options):
        username = options['username']
        password = options['password']

        User = get_user_model()
        user, created = User.objects.get_or_create(username=username)
        if created or not user.has_usable_password():
            user.set_password(password)
            user.save()
            self.stdout.write(f'Created user "{username}" with password "{password}".')
        else:
            self.stdout.write(f'Reusing existing user "{username}".')

        # Idempotent: clear this user's demo content and rebuild it.
        Recipe.objects.filter(owner=user).delete()
        MealPlanEntry.objects.filter(owner=user).delete()
        Tag.objects.filter(owner=user).delete()

        by_title = {}
        for spec in RECIPES:
            recipe = Recipe.objects.create(
                owner=user,
                title=spec['title'],
                description=spec['description'],
                servings=spec['servings'],
                prep_minutes=spec['prep_minutes'],
            )
            for position, (name, quantity, unit) in enumerate(spec['ingredients']):
                Ingredient.objects.create(
                    recipe=recipe,
                    name=name,
                    quantity=quantity,
                    unit=unit,
                    position=position,
                )
            for position, text in enumerate(spec['steps']):
                Step.objects.create(recipe=recipe, text=text, position=position)

            tags = [
                Tag.objects.get_or_create(owner=user, name=tag_name)[0]
                for tag_name in spec['tags']
            ]
            recipe.tags.set(tags)
            by_title[spec['title']] = recipe

        # Two favourites, so the favourites filter has something to show.
        for title in ('Lemon Garlic Pasta', 'Mushroom Risotto'):
            Recipe.objects.filter(owner=user, title=title).update(is_favourite=True)

        self.stdout.write(f'Seeded {len(by_title)} recipes with ingredients, steps and tags.')

        if options['no_plan']:
            self.stdout.write('Skipped planner entries (--no-plan).')
            return

        today = datetime.date.today()
        week_start = week_start_for(today)
        for offset, meal, title, servings in PLAN_TEMPLATE:
            recipe = by_title.get(title)
            if not recipe:
                continue
            MealPlanEntry.objects.update_or_create(
                owner=user,
                date=week_start + datetime.timedelta(days=offset),
                meal=meal,
                defaults={'recipe': recipe, 'servings': servings},
            )

        items = aggregate_shopping_list(user, week_start)
        self.stdout.write(
            f'Planned {len(PLAN_TEMPLATE)} meals for the week of {week_start} and '
            f'generated {len(items)} shopping-list lines.'
        )
        self.stdout.write(self.style.SUCCESS(
            f'Done. Log in as "{username}" / "{password}" to explore.'
        ))

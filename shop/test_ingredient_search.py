"""Recorded ingredient lists participate in the existing conservative search."""
from django.test import TestCase, override_settings
from django.urls import reverse

from .models import Category, Product


@override_settings(SECURE_SSL_REDIRECT=False)
class IngredientSearchTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.category = Category.objects.create(title='شیرینی', slug='ingredient-search')
        cls.recorded = cls.product('recorded', 'مغز بادام\nشکر\nگل محمدی')
        cls.unknown = cls.product('unknown', '')

    @classmethod
    def product(cls, slug, ingredients, description='محصول سنتی', **kwargs):
        return Product.objects.create(
            category=cls.category, title='محصول ویژه', slug=slug,
            price=10000, stock=2, ingredients=ingredients, description=description,
            **kwargs,
        )

    def matches(self, query):
        return set(Product.objects.search(query).values_list('pk', flat=True))

    def test_bare_ingredients_match_regular_and_explicit_queries(self):
        for query in ('بادام', 'شکر', 'حاوی بادام', 'با شکر', 'بادام دار',
                      'با بادام و شکر', 'حاوی گل محمدی', '«گل محمدی»'):
            with self.subTest(query=query):
                self.assertEqual(self.matches(query), {self.recorded.pk})
        self.assertFalse(self.matches('حاوی بادام و پسته'))

    def test_english_and_comma_lists_supply_recorded_ingredient_evidence(self):
        english = self.product('english-list', 'whole almond, sugar and milk')
        persian = self.product('persian-list', 'شکر، بادام و شیر')
        self.assertEqual(self.matches('contains almond and sugar'), {english.pk})
        self.assertEqual(self.matches('با بادام و شیر'), {persian.pk})

    def test_missing_ingredients_do_not_establish_absence(self):
        self.assertFalse(self.matches('بدون شکر'))
        free = self.product('explicit-free', 'بادام', description='بدون شکر')
        self.assertEqual(self.matches('بادام بدون شکر'), {free.pk})
        self.assertNotIn(self.unknown.pk, self.matches('بدون بادام'))

    def test_typical_recipe_is_searchable_but_does_not_confirm_ingredients(self):
        description = 'این شیرینی معمولاً با نشاسته، شکر و گلاب تهیه می‌شود.'
        note = 'نشاسته، شکر و گلاب در دستور رایج باسلوق به کار می‌روند.'
        typical = self.product('typical', note, description, ingredients_partial=True)
        recorded = self.product('confirmed', 'نشاسته، شکر و گلاب', description)
        separate = self.product('other-ingredient', note + '\nپسته')
        self.assertIn(typical.pk, self.matches('نشاسته'))
        for query in ('حاوی نشاسته', 'حاوی شکر', 'با گلاب'):
            with self.subTest(query=query):
                matches = self.matches(query)
                self.assertNotIn(typical.pk, matches)
                self.assertNotIn(separate.pk, matches)
                self.assertIn(recorded.pk, matches)
        self.assertIn(separate.pk, self.matches('حاوی پسته'))

    def test_common_recipe_only_is_not_a_confirmed_ingredient(self):
        product = self.product('general-recipe', 'شکر\nمغز گردو', 'حاوی زعفران', ingredients_partial=True)
        self.assertIn(product.pk, self.matches('گردو'))
        self.assertIn(product.pk, self.matches('حاوی زعفران'))
        self.assertNotIn(product.pk, self.matches('حاوی گردو'))
        self.assertNotIn(product.pk, self.matches('بدون گردو'))
        self.assertNotIn(product.pk, self.matches('با شکر'))
        product.ingredients_partial = False
        product.save(update_fields=['ingredients_partial'])
        self.assertIn(product.pk, self.matches('حاوی گردو'))

    def test_cross_field_contradictions_are_excluded(self):
        contradiction = self.product('contradictory-ingredients', 'شکر', description='بدون شکر')
        reverse = self.product('contradictory-description', 'بدون شکر', description='حاوی شکر')
        for query in ('شکر', 'حاوی شکر', 'بدون شکر'):
            with self.subTest(query=query):
                self.assertFalse({contradiction.pk, reverse.pk} & self.matches(query))

    def test_uncertain_and_negative_items_are_not_confirmed_presence(self):
        uncertain = self.product('uncertain-ingredients', 'ممکن است حاوی بادام و شکر باشد')
        negative = self.product('negative-ingredients', 'بدون بادام، شکر')
        for query in ('بادام', 'حاوی بادام', 'شکر', 'با شکر'):
            with self.subTest(query=query):
                self.assertFalse({uncertain.pk, negative.pk} & self.matches(query))

    def test_qualified_nuts_and_flavors_do_not_establish_almond_presence(self):
        peanut = self.product('peanut-ingredients', 'بادام زمینی')
        cashew = self.product('cashew-ingredients', 'بادام هندی')
        persian_flavor = self.product('persian-flavor', 'اسانس بادام')
        english_flavor = self.product('english-flavor', 'natural almond flavor')
        for query in ('با بادام', 'حاوی بادام', 'بادام دار'):
            with self.subTest(query=query):
                self.assertFalse({peanut.pk, cashew.pk, persian_flavor.pk} & self.matches(query))
        self.assertNotIn(english_flavor.pk, self.matches('contains almond'))
        self.assertEqual(self.matches('حاوی بادام زمینی'), {peanut.pk})
        self.assertEqual(self.matches('حاوی بادام هندی'), {cashew.pk})

    def test_public_routes_and_suggestions_share_ingredient_results(self):
        query = 'با بادام و شکر'
        for route, kwargs in (
            ('shop:search', {}), ('shop:product_list', {}),
            ('shop:category_detail', {'slug': self.category.slug}),
        ):
            with self.subTest(route=route):
                response = self.client.get(reverse(route, kwargs=kwargs), {'q': query})
                self.assertEqual({item.pk for item in response.context['products']}, {self.recorded.pk})
        suggestions = self.client.get(reverse('shop:search_suggest'), {'q': query}).json()
        self.assertEqual(suggestions['total'], 1)
        self.assertEqual([item['url'] for item in suggestions['products']], [self.recorded.get_absolute_url()])

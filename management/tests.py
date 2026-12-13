from unittest.mock import patch

from django.contrib.auth import get_user_model
from django.test import TestCase, override_settings
from django.urls import reverse

from shop.models import Category, Product, ProductWeightVariant


@override_settings(SECURE_SSL_REDIRECT=False, SESSION_COOKIE_SECURE=False)
class ProductEditingTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.manager = get_user_model().objects.create_user(
            first_name='مدیر', last_name='فروشگاه', email='manager@example.com',
            username='manager', password='test-password', phone='09123456789', birthday='1990-01-01',
        )
        cls.manager.role = 'manager'
        cls.manager.save(update_fields=['role'])
        cls.category = Category.objects.create(title='نقل', slug='management-noghl')
        cls.product = Product.objects.create(
            category=cls.category, title='نقل', slug='management-product',
            description='ترکیبات: بادام و گلاب', price=200000, stock=5,
            ingredients='بادام\nشکر\nگلاب',
        )
        cls.variant = ProductWeightVariant.objects.create(
            product=cls.product, weight_grams=250, price_toman=120000,
        )

    def setUp(self):
        self.client.force_login(self.manager)

    def data(self, **overrides):
        return {
            'title': self.product.title, 'slug': self.product.slug,
            'category': self.category.pk, 'description': self.product.description,
            'ingredients': self.product.ingredients,
            'price': 200000, 'stock': 5, 'weight': 250, 'is_active': 'on',
            'variant_id[]': [str(self.variant.pk)],
            'variant_weight[]': ['250'], 'variant_price[]': ['120000'], **overrides,
        }

    def test_add_and_edit_full_description_with_ingredients_and_variants(self):
        data = self.data(**{
            'slug': 'management-created', 'description': 'شرح محصول\nترکیبات: گردو، شکر و گلاب',
            'ingredients': '  گردو\nشکر\nگلاب  ', 'ingredients_partial': 'on',
            'variant_id[]': [''], 'variant_weight[]': ['500'], 'variant_price[]': ['240000'],
        })
        response = self.client.post(reverse('management:product_add'), data)
        self.assertEqual(response.status_code, 302)
        product = Product.objects.get(slug='management-created')
        self.assertEqual(product.description, data['description'])
        self.assertEqual(product.ingredients, 'گردو\nشکر\nگلاب')
        self.assertTrue(product.ingredients_partial)
        variant = product.weight_variants.get()
        self.assertEqual((variant.weight_grams, variant.price_toman), (500, 240000))
        data.update({'description': 'اطلاعات کامل تازه\nترکیبات: گردو و شکر',
                     'ingredients': ' گردو\nشکر ',
                     'variant_id[]': [str(variant.pk)], 'variant_price[]': ['250000']})
        response = self.client.post(reverse('management:product_edit', args=[product.pk]), data)
        self.assertEqual(response.status_code, 302)
        product.refresh_from_db()
        variant.refresh_from_db()
        self.assertEqual(product.description, data['description'])
        self.assertEqual(product.ingredients, 'گردو\nشکر')
        self.assertEqual(variant.price_toman, 250000)
        response = self.client.get(reverse('management:product_edit', args=[product.pk]))
        self.assertContains(response, 'name="description"')
        self.assertContains(response, 'name="ingredients"')
        self.assertContains(response, 'گردو\nشکر')
        self.assertNotContains(response, 'short_description')

    def test_invalid_add_and_edit_preserve_and_escape_submitted_ingredients(self):
        ingredients = 'گردو\n</textarea><script>alert(1)</script>'
        for action, args in (('product_add', []), ('product_edit', [self.product.pk])):
            with self.subTest(action=action):
                response = self.client.post(reverse(f'management:{action}', args=args), self.data(
                    title='', ingredients=ingredients, ingredients_partial='on',
                ))
                self.assertEqual(response.status_code, 200)
                self.assertEqual(response.context['ingredients'], ingredients)
                self.assertTrue(response.context['ingredients_partial'])
                self.assertContains(response, '&lt;/textarea&gt;&lt;script&gt;alert(1)&lt;/script&gt;')
                self.assertNotContains(response, '</textarea><script>alert(1)</script>')
                self.product.refresh_from_db()
                self.assertEqual(self.product.ingredients, 'بادام\nشکر\nگلاب')

    def test_edit_omitted_ingredients_preserves_existing_value_and_blank_clears_it(self):
        self.product.ingredients_partial = True
        self.product.save(update_fields=['ingredients_partial'])
        data = self.data()
        del data['ingredients']
        url = reverse('management:product_edit', args=[self.product.pk])
        self.assertEqual(self.client.post(url, data).status_code, 302)
        self.product.refresh_from_db()
        self.assertEqual(self.product.ingredients, 'بادام\nشکر\nگلاب')
        self.assertTrue(self.product.ingredients_partial)
        data['ingredients'] = '  '
        self.assertEqual(self.client.post(url, data).status_code, 302)
        self.product.refresh_from_db()
        self.assertEqual(self.product.ingredients, '')
        self.assertFalse(self.product.ingredients_partial)

    def test_manager_completes_a_partial_list_after_an_invalid_edit(self):
        url = reverse('management:product_edit', args=[self.product.pk])
        detail = self.product.get_absolute_url()
        partial = self.data(ingredients='بادام', ingredients_partial='on')
        self.assertEqual(self.client.post(url, partial).status_code, 302)
        self.assertTrue(self.client.get(url).context['ingredients_partial'])
        self.assertContains(self.client.get(detail), 'ترکیبات رایج')

        complete = self.data(ingredients='بادام\nگلاب')
        invalid = self.client.post(url, {**complete, 'title': ''})
        self.assertFalse(invalid.context['ingredients_partial'])
        self.assertEqual(invalid.context['ingredients'], complete['ingredients'])
        self.product.refresh_from_db()
        self.assertTrue(self.product.ingredients_partial)
        self.assertEqual(self.product.ingredients, 'بادام')

        self.assertEqual(self.client.post(url, complete).status_code, 302)
        self.product.refresh_from_db()
        self.assertFalse(self.product.ingredients_partial)
        self.assertEqual(self.product.ingredients, complete['ingredients'])
        self.assertNotContains(self.client.get(detail), 'ترکیبات رایج')
        self.assertContains(self.client.get(detail), 'بادام، گلاب')

    def test_invalid_variant_keeps_database_and_submitted_rows(self):
        for weight, price in (('0', '120000'), ('250', '0'), ('bad', '120000'), ('250', '')):
            with self.subTest(weight=weight, price=price):
                response = self.client.post(reverse('management:product_edit', args=[self.product.pk]),
                    self.data(**{'title': 'نباید ذخیره شود', 'variant_weight[]': [weight], 'variant_price[]': [price]}))
                self.assertEqual(response.status_code, 200)
                self.product.refresh_from_db()
                self.variant.refresh_from_db()
                self.assertEqual(self.product.title, 'نقل')
                self.assertEqual((self.variant.weight_grams, self.variant.price_toman), (250, 120000))
                self.assertEqual(str(response.context['weight_variants'][0]['weight_grams']), weight)
                self.assertEqual(str(response.context['weight_variants'][0]['price_toman']), price)

    def test_duplicate_weights_and_ids_are_rejected_before_save(self):
        for ids, weights in (([str(self.variant.pk), ''], ['250', '250']),
                             ([str(self.variant.pk), str(self.variant.pk)], ['250', '500'])):
            with self.subTest(ids=ids):
                response = self.client.post(reverse('management:product_edit', args=[self.product.pk]),
                    self.data(**{'variant_id[]': ids, 'variant_weight[]': weights,
                                 'variant_price[]': ['120000', '200000']}))
                self.assertEqual(response.status_code, 200)
                self.assertEqual(self.product.weight_variants.count(), 1)
                self.variant.refresh_from_db()
                self.assertEqual(self.variant.weight_grams, 250)

    def test_foreign_or_malformed_id_cannot_update_or_delete_variants(self):
        other = Product.objects.create(category=self.category, title='دیگر', slug='management-other',
                                       description='ترکیبات: شکر', price=10000)
        foreign = ProductWeightVariant.objects.create(product=other, weight_grams=500, price_toman=200000)
        for overrides in ({'variant_id[]': [str(foreign.pk)]}, {'variant_id[]': ['malformed']},
                          {'variant_delete[]': [str(foreign.pk)]}):
            with self.subTest(overrides=overrides):
                response = self.client.post(reverse('management:product_edit', args=[self.product.pk]),
                                            self.data(**overrides))
                self.assertEqual(response.status_code, 200)
                self.assertEqual(self.product.weight_variants.count(), 1)
                self.assertTrue(ProductWeightVariant.objects.filter(pk=foreign.pk).exists())

    def test_invalid_add_creates_no_product_and_preserves_new_row(self):
        response = self.client.post(reverse('management:product_add'), self.data(**{
            'slug': 'invalid-new-product', 'variant_id[]': [''], 'variant_price[]': ['0'],
        }))
        self.assertEqual(response.status_code, 200)
        self.assertFalse(Product.objects.filter(slug='invalid-new-product').exists())
        self.assertEqual(response.context['weight_variants'][0]['price_toman'], '0')

    def test_omitted_variants_are_preserved_and_explicit_deletion_works(self):
        data = self.data(**{'variant_id[]': [], 'variant_weight[]': [], 'variant_price[]': []})
        url = reverse('management:product_edit', args=[self.product.pk])
        self.assertEqual(self.client.post(url, data).status_code, 302)
        self.assertTrue(self.product.weight_variants.filter(pk=self.variant.pk).exists())
        data['variant_delete[]'] = [str(self.variant.pk)]
        self.assertEqual(self.client.post(url, data).status_code, 302)
        self.assertFalse(self.product.weight_variants.exists())

    def test_weight_swap_preserves_variant_ids(self):
        second = ProductWeightVariant.objects.create(product=self.product, weight_grams=500, price_toman=230000)
        response = self.client.post(reverse('management:product_edit', args=[self.product.pk]), self.data(**{
            'variant_id[]': [str(self.variant.pk), str(second.pk)],
            'variant_weight[]': ['500', '250'], 'variant_price[]': ['240000', '130000'],
        }))
        self.assertEqual(response.status_code, 302)
        self.variant.refresh_from_db()
        second.refresh_from_db()
        self.assertEqual((self.variant.weight_grams, second.weight_grams), (500, 250))

    def test_variant_save_failure_rolls_back_product_changes(self):
        with patch('management.views._save_weight_variants', side_effect=RuntimeError('save failed')):
            with self.assertLogs('django.request', level='ERROR'):
                with self.assertRaises(RuntimeError):
                    self.client.post(reverse('management:product_edit', args=[self.product.pk]),
                                     self.data(title='نباید ذخیره شود'))
        self.product.refresh_from_db()
        self.assertEqual(self.product.title, 'نقل')

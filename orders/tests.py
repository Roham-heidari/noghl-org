from django.test import TestCase, override_settings
from django.urls import reverse

from shop.models import Category, Product, ProductWeightVariant
from .models import CartItem, Order


@override_settings(SECURE_SSL_REDIRECT=False, SESSION_COOKIE_SECURE=False)
class ProductWeightPurchaseTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.category = Category.objects.create(title='نقل', slug='noghl')
        cls.product = Product.objects.create(
            category=cls.category, title='نقل بادام', slug='almond',
            description='ترکیبات: بادام و شکر', price=999000, weight=500, stock=10,
        )
        cls.small = ProductWeightVariant.objects.create(
            product=cls.product, weight_grams=250, price_toman=120000,
        )
        cls.large = ProductWeightVariant.objects.create(
            product=cls.product, weight_grams=500, price_toman=230000,
        )
        cls.other = Product.objects.create(
            category=cls.category, title='حلوا', slug='halva',
            description='ترکیبات: گردو', price=300000, stock=10,
        )
        cls.foreign_variant = ProductWeightVariant.objects.create(
            product=cls.other, weight_grams=500, price_toman=300000,
        )

    def add(self, product=None, **values):
        data = {'product_id': (product or self.product).pk, 'quantity': 1, **values}
        return self.client.post(
            reverse('orders:cart_add'), data,
            HTTP_X_REQUESTED_WITH='XMLHttpRequest',
        )

    def test_missing_selection_uses_product_weight_default(self):
        response = self.add()
        self.assertEqual(response.status_code, 200)
        item = CartItem.objects.get()
        self.assertEqual(item.weight_variant, self.large)
        self.assertEqual(item.unit_price, self.large.price_toman)

    def test_unmatched_default_uses_smallest_valid_variant(self):
        self.product.weight = 750
        self.product.save(update_fields=['weight'])
        self.add()
        item = CartItem.objects.get()
        self.assertEqual(item.weight_variant, self.small)
        self.assertEqual(item.unit_price, self.small.price_toman)

    def test_selected_weights_keep_their_own_server_prices(self):
        for variant in (self.small, self.large):
            response = self.add(
                weight_option_id=variant.pk, price=1, weight_price=1, price_toman=1,
            )
            self.assertEqual(response.status_code, 200)
        items = CartItem.objects.order_by('weight_variant__weight_grams')
        self.assertEqual(
            [(item.weight_variant_id, item.unit_price) for item in items],
            [(self.small.pk, 120000), (self.large.pk, 230000)],
        )

    def test_invalid_foreign_and_malformed_selections_do_not_use_base_price(self):
        for variant_id in ('missing', '-1', '9999999999999999999999999', self.foreign_variant.pk):
            with self.subTest(variant_id=variant_id):
                response = self.add(weight_option_id=variant_id)
                self.assertEqual(response.status_code, 400)
                self.assertFalse(response.json()['success'])
                self.assertFalse(CartItem.objects.exists())

    def test_zero_weight_and_zero_price_variants_are_not_purchasable(self):
        zero_weight = ProductWeightVariant.objects.create(
            product=self.product, weight_grams=0, price_toman=100000,
        )
        zero_price = ProductWeightVariant.objects.create(
            product=self.product, weight_grams=1000, price_toman=0,
        )
        for variant in (zero_weight, zero_price):
            with self.subTest(variant=variant.pk):
                self.assertEqual(self.add(weight_option_id=variant.pk).status_code, 400)
        self.assertFalse(CartItem.objects.exists())

    def test_invalid_variant_catalog_does_not_fall_back_to_base_price(self):
        self.product.weight_variants.update(price_toman=0)
        self.assertEqual(self.add().status_code, 400)
        self.assertFalse(CartItem.objects.exists())

    def test_single_price_products_retain_base_discount_price(self):
        self.other.weight_variants.all().delete()
        self.other.discount_price = 250000
        self.other.save(update_fields=['discount_price'])
        response = self.add(self.other)
        self.assertEqual(response.status_code, 200)
        item = CartItem.objects.get()
        self.assertIsNone(item.weight_variant)
        self.assertEqual(item.unit_price, 250000)

    def test_missing_price_and_out_of_stock_products_do_not_create_empty_items(self):
        self.other.weight_variants.all().delete()
        self.other.price = 0
        self.other.save(update_fields=['price'])
        self.assertEqual(self.add(self.other).status_code, 400)
        self.product.stock = 0
        self.product.save(update_fields=['stock'])
        self.assertEqual(self.add().status_code, 400)
        self.assertFalse(CartItem.objects.exists())

    def test_adding_existing_weight_refreshes_its_price_from_database(self):
        self.add(weight_option_id=self.small.pk)
        self.small.price_toman = 130000
        self.small.save(update_fields=['price_toman'])
        self.add(weight_option_id=self.small.pk)
        item = CartItem.objects.get()
        self.assertEqual(item.quantity, 2)
        self.assertEqual(item.unit_price, 130000)

    def test_non_ajax_invalid_selection_redirects_back_without_adding(self):
        response = self.client.post(reverse('orders:cart_add'), {
            'product_id': self.product.pk, 'weight_option_id': self.foreign_variant.pk,
        })
        self.assertRedirects(response, self.product.get_absolute_url(), fetch_redirect_response=False)
        self.assertFalse(CartItem.objects.exists())

    def test_checkout_preserves_selected_weight_and_price(self):
        self.add(weight_option_id=self.small.pk, quantity=2)
        response = self.client.post(reverse('orders:checkout'), {
            'first_name': 'مشتری', 'last_name': 'آزمایشی', 'email': 'buyer@example.com',
            'phone': '09123456789', 'address': 'ارومیه', 'payment_method': 'cod',
        })
        self.assertEqual(response.status_code, 302)
        order = Order.objects.get()
        item = order.items.get()
        self.assertEqual(item.weight_variant, self.small)
        self.assertEqual(item.unit_price, 120000)
        self.assertEqual(item.quantity, 2)
        self.assertEqual(item.line_total, 240000)
        self.assertEqual(order.subtotal, 240000)
        self.assertFalse(CartItem.objects.exists())

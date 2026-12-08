from django.test import TestCase, override_settings
from django.urls import reverse

from home.templatetags.persian import persian_number
from .models import Category, Product, ProductWeightVariant
from .pricing import get_purchase_options


@override_settings(SECURE_SSL_REDIRECT=False)
class ProductPurchaseTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.category = Category.objects.create(title='نقل', slug='detail-sweets')
        cls.product = Product.objects.create(
            category=cls.category, title='نقل گردویی', slug='detail-walnut',
            description='ترکیبات: گردو، شکر و گلاب\nتوضیحات کامل محصول',
            weight=500, price=999999, stock=5,
        )
        cls.small = ProductWeightVariant.objects.create(
            product=cls.product, weight_grams=250, price_toman=135000,
        )
        cls.default = ProductWeightVariant.objects.create(
            product=cls.product, weight_grams=500, price_toman=260000,
        )

    def detail(self, product=None):
        return self.client.get((product or self.product).get_absolute_url())

    def test_server_default_matches_product_weight_and_its_actual_variant_price(self):
        response = self.detail()
        purchase = response.context['purchase']
        self.assertEqual(purchase.selected_variant, self.default)
        self.assertEqual((purchase.weight, purchase.price), (500, 260000))
        self.assertContains(response, f'id="currentPrice">{persian_number(260000)} تومان')
        self.assertContains(response, f'id="selectedWeight">{persian_number(500)} گرم')
        self.assertNotContains(response, persian_number(999999))
        self.assertContains(response, 'name="weight_option_id" id="weightOptionSelect"')
        self.assertContains(response, f'data-price="260000" selected')
        self.assertNotContains(response, 'weightOptionInput')

    def test_smallest_valid_variant_is_default_when_base_weight_has_no_match(self):
        self.product.weight = 1000
        self.product.save(update_fields=['weight'])
        purchase = get_purchase_options(self.product)
        self.assertEqual(purchase.selected_variant, self.small)
        self.assertEqual((purchase.weight, purchase.price), (250, 135000))

    def test_legacy_product_uses_its_own_discount_and_graceful_unknown_weight(self):
        self.product.weight_variants.all().delete()
        self.product.weight = 0
        self.product.discount_price = 450000
        self.product.save(update_fields=['weight', 'discount_price'])
        response = self.detail()
        self.assertEqual(response.context['purchase'].price, 450000)
        self.assertContains(response, 'وزن ثبت نشده')
        self.assertNotContains(response, 'id="weightOptionSelect"')

    def test_zero_weight_and_price_variants_are_not_offered(self):
        ProductWeightVariant.objects.create(product=self.product, weight_grams=0, price_toman=10)
        ProductWeightVariant.objects.create(product=self.product, weight_grams=1000, price_toman=0)
        self.assertEqual(get_purchase_options(self.product).variants, (self.small, self.default))

    def test_configured_but_unpriced_variants_do_not_offer_unrelated_base_price(self):
        self.product.weight_variants.all().update(price_toman=0)
        response = self.detail()
        self.assertIsNone(response.context['purchase'].price)
        self.assertContains(response, 'قیمت نامشخص')
        self.assertContains(response, 'قیمت معتبر ثبت نشده')
        self.assertNotContains(response, 'class="quantity-form"')

    def test_out_of_stock_product_still_shows_weight_and_price_options(self):
        self.product.stock = 0
        self.product.save(update_fields=['stock'])
        response = self.detail()
        self.assertContains(response, 'id="weightOptionSelect"')
        self.assertContains(response, 'ناموجود در انبار')
        self.assertFalse(response.context['purchase'].can_purchase)

    def test_full_description_includes_ingredients_without_a_short_section(self):
        response = self.detail()
        self.assertContains(response, self.product.description)
        self.assertContains(response, 'توضیحات کامل محصول')
        self.assertNotContains(response, 'توضیحات کوتاه')
        self.assertNotContains(response, 'specifications-subtitle')

    def test_another_products_variants_never_enter_selector(self):
        other = Product.objects.create(
            category=self.category, title='دیگر', slug='detail-other',
            description='ترکیبات: بادام', price=100, stock=2,
        )
        foreign = ProductWeightVariant.objects.create(product=other, weight_grams=800, price_toman=870000)
        response = self.detail()
        self.assertNotIn(foreign, response.context['weight_variants'])
        self.assertNotContains(response, 'data-price="870000"')

    def test_catalog_and_autocomplete_share_detail_default_price(self):
        listing = self.client.get(reverse('shop:product_list'))
        self.assertContains(listing, f'{persian_number(260000)} تومان')
        self.assertContains(listing, f'name="weight_option_id" value="{self.default.pk}"')
        self.assertNotContains(listing, 'product-short-desc')
        response = self.client.get(reverse('shop:search_suggest'), {'q': 'گردویی'})
        self.assertEqual(response.json()['products'][0]['price'], persian_number(260000))

    def test_autocomplete_missing_price_omits_currency(self):
        self.product.weight_variants.all().update(price_toman=0)
        response = self.client.get(reverse('shop:search_suggest'), {'q': 'گردویی'})
        item = response.json()['products'][0]
        self.assertEqual(item['price'], 'قیمت نامشخص')
        self.assertEqual(item['unit'], '')
        self.assertFalse(item['can_purchase'])

    def test_price_sort_uses_selected_variant_and_smallest_weight_fallback(self):
        base_only = Product.objects.create(
            category=self.category, title='نقل ساده', slug='sort-base',
            description='ترکیبات: شکر', price=500000, discount_price=300000, stock=2,
        )
        fallback = Product.objects.create(
            category=self.category, title='نقل بدون وزن پیش‌فرض', slug='sort-fallback',
            description='ترکیبات: شکر', price=1, weight=1000, stock=2,
        )
        ProductWeightVariant.objects.create(product=fallback, weight_grams=250, price_toman=275000)
        ProductWeightVariant.objects.create(product=fallback, weight_grams=500, price_toman=200000)
        ProductWeightVariant.objects.create(product=fallback, weight_grams=0, price_toman=5)
        ProductWeightVariant.objects.create(product=fallback, weight_grams=1000, price_toman=0)
        expected = [self.product.pk, fallback.pk, base_only.pk]
        for sort, ordered in (('price_asc', expected), ('price_desc', expected[::-1])):
            with self.subTest(sort=sort):
                response = self.client.get(reverse('shop:product_list'), {'sort': sort})
                products = list(response.context['products'])
                self.assertEqual([product.pk for product in products], ordered)
                self.assertEqual(
                    [product.purchase_options.price for product in products],
                    sorted([260000, 275000, 300000], reverse=sort == 'price_desc'),
                )

    def test_price_sort_places_unpriced_products_last_in_both_directions(self):
        unpriced = Product.objects.create(
            category=self.category, title='نقل بی‌قیمت', slug='sort-unpriced',
            description='ترکیبات: شکر', price=0, stock=2,
        )
        invalid_variants = Product.objects.create(
            category=self.category, title='نقل با وزن نامعتبر', slug='sort-invalid-variants',
            description='ترکیبات: شکر', price=1, stock=2,
        )
        ProductWeightVariant.objects.create(product=invalid_variants, weight_grams=500, price_toman=0)
        for descending in (False, True):
            with self.subTest(descending=descending):
                products = list(Product.objects.order_by_sale_price(descending))
                self.assertEqual(
                    [product.pk for product in products],
                    [self.product.pk, invalid_variants.pk, unpriced.pk],
                )
                self.assertEqual([product.purchase_options.price for product in products], [260000, None, None])

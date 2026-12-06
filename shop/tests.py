from urllib.parse import parse_qs

from django.test import TestCase, override_settings
from django.urls import reverse

from .models import Category, MAX_SEARCH_TERMS, Product, ProductImage, search_terms


@override_settings(SECURE_SSL_REDIRECT=False)
class SearchTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.noghl = Category.objects.create(title='نقل', slug='noghl')
        cls.halva = Category.objects.create(title='حلوا', slug='halva')
        cls.hidden_category = Category.objects.create(title='محصولات پنهان', slug='hidden', is_active=False)
        cls.zafferan = cls.product('نقل زعفرانی', 'zafferan', price=100000, discount_price=20000)
        cls.rose = cls.product('نقل گل محمدی', 'rose', price=50000)
        cls.walnut = cls.product('حلوای گردو', 'walnut', category=cls.halva, price=40000)
        cls.mixed = cls.product('نقل كیوی', 'mixed', short_description='بسته\u200cبندی هدیه')
        cls.description_match = cls.product('سوغات ویژه', 'description-match', description='نقل زعفرانی تازه')
        cls.inactive = cls.product('نقل غیرفعال', 'inactive', is_active=False)
        cls.hidden = cls.product('نقل پنهان', 'hidden-product', category=cls.hidden_category)

    @classmethod
    def product(cls, title, slug, **kwargs):
        defaults = {'category': cls.noghl, 'description': 'محصول سنتی', 'price': 70000, 'stock': 3}
        defaults.update(kwargs)
        return Product.objects.create(title=title, slug=slug, **defaults)

    def search(self, **params):
        return self.client.get(reverse('shop:search'), params)

    def suggest(self, query):
        return self.client.get(reverse('shop:search_suggest'), {'q': query}).json()

    def test_mixed_arabic_persian_spellings_match_both_directions(self):
        for query in ('كيوي', 'کیوی', 'كيوی', 'کيوى'):
            with self.subTest(query=query):
                self.assertIn(self.mixed, Product.objects.search(query))
        self.mixed.title = 'نقل کیوي'
        self.mixed.save(update_fields=['title'])
        self.assertIn(self.mixed, Product.objects.search('كيوي'))

    def test_words_can_match_different_fields_and_zwnj(self):
        self.assertIn(self.mixed, Product.objects.search('كيوي   بسته بندی'))
        self.assertIn(self.walnut, Product.objects.search('حلوا گردو'))
        self.assertNotIn(self.zafferan, Product.objects.search('زعفرانی گردو'))

    def test_title_relevance_precedes_newer_description_only_match(self):
        matches = list(Product.objects.search('نقل زعفرانی'))
        self.assertLess(matches.index(self.zafferan), matches.index(self.description_match))
        response = self.client.get(reverse('shop:product_list'), {'q': 'نقل زعفرانی'})
        self.assertEqual(response.context['sort'], 'relevance')
        self.assertEqual(response.context['products'][0], self.zafferan)
        self.assertContains(response, 'value="relevance" selected')

    def test_empty_and_punctuation_queries_do_not_return_catalog(self):
        for query in ('', ' \u200c ', '%___!!!؟'):
            with self.subTest(query=query):
                self.assertFalse(Product.objects.search(query).exists())
                response = self.search(q=query)
                self.assertEqual(response.context['result_count'], 0)
                self.assertEqual(self.suggest(query)['total'], 0)

    def test_query_terms_are_bounded_and_unique(self):
        self.assertEqual(search_terms('نقل نقل\u200cزعفرانی'), ['نقل', 'زعفرانی'])
        self.assertEqual(len(search_terms(' '.join(f'word{i}' for i in range(20)))), MAX_SEARCH_TERMS)
        response = self.search(q='a' * 200)
        self.assertEqual(len(response.context['q']), 100)
        self.assertEqual(len(self.suggest('a' * 200)['query']), 100)

    def test_search_routes_hide_inactive_products_and_categories(self):
        matches = list(self.search(q='نقل').context['products'])
        self.assertNotIn(self.inactive, matches)
        self.assertNotIn(self.hidden, matches)
        suggestion_urls = [item['url'] for item in self.suggest('نقل')['products']]
        self.assertNotIn(self.inactive.get_absolute_url(), suggestion_urls)
        self.assertNotIn(self.hidden.get_absolute_url(), suggestion_urls)
        self.assertEqual(self.suggest('پنهان')['categories'], [])

    def test_sale_price_sort_matches_displayed_discount_and_ignores_invalid_discounts(self):
        invalid = self.product('نقل قیمت نامعتبر', 'invalid-discount', price=30000, discount_price=90000)
        response = self.search(q='نقل', sort='price_asc')
        products = list(response.context['products'])
        self.assertLess(products.index(self.zafferan), products.index(invalid))
        self.assertLess(products.index(invalid), products.index(self.rose))
        descending = list(self.search(q='نقل', sort='price_desc').context['products'])
        self.assertEqual([p.unit_price for p in products], sorted(p.unit_price for p in products))
        self.assertEqual([p.unit_price for p in descending], sorted((p.unit_price for p in descending), reverse=True))

    def test_equal_prices_have_stable_primary_key_order(self):
        first = self.product('برابر اول', 'equal-first', price=12345)
        second = self.product('برابر دوم', 'equal-second', price=12345)
        products = list(self.search(q='برابر', sort='price_asc').context['products'])
        self.assertEqual(products, [second, first])

    def test_category_counts_describe_all_matches_while_results_are_filtered(self):
        self.walnut.short_description = 'نقل'
        self.walnut.save(update_fields=['short_description'])
        response = self.search(q='نقل', category='halva', sort='price_asc')
        self.assertEqual(list(response.context['products']), [self.walnut])
        self.assertEqual(response.context['result_count'], 1)
        counts = {row['category__slug']: row['total'] for row in response.context['categories']}
        self.assertEqual(counts['halva'], 1)
        self.assertEqual(counts['noghl'], 4)
        self.assertEqual(response.context['total_count'], 5)
        self.assertEqual(parse_qs(response.context['pagination_query']), {
            'q': ['نقل'], 'category': ['halva'], 'sort': ['price_asc'],
        })

    def test_invalid_category_and_sort_fall_back_to_relevant_results(self):
        response = self.search(q='نقل', category='missing', sort='invalid')
        self.assertEqual(response.context['current_category'], '')
        self.assertEqual(response.context['sort'], 'relevance')
        self.assertGreater(response.context['result_count'], 0)

    def test_pagination_preserves_total_and_handles_invalid_pages(self):
        for index in range(14):
            self.product(f'آزمایش صفحه {index}', f'page-{index}')
        first = self.search(q='آزمایش صفحه', page='bad')
        second = self.search(q='آزمایش صفحه', page=2)
        beyond = self.search(q='آزمایش صفحه', page=999)
        self.assertEqual(first.context['page_obj'].number, 1)
        self.assertEqual(len(first.context['products']), 12)
        self.assertEqual(len(second.context['products']), 2)
        self.assertEqual(first.context['result_count'], 14)
        self.assertEqual(beyond.context['page_obj'].number, 2)
        self.assertFalse(set(first.context['products']) & set(second.context['products']))

    def test_suggestions_are_bounded_but_total_is_not(self):
        for index in range(8):
            category = Category.objects.create(title=f'پیشنهاد دسته {index}', slug=f'suggest-category-{index}')
            self.product(f'پیشنهاد محصول {index}', f'suggest-product-{index}', category=category)
        data = self.suggest('پیشنهاد')
        self.assertEqual(data['total'], 8)
        self.assertEqual(len(data['products']), 6)
        self.assertEqual(len(data['categories']), 4)

    def test_suggestion_gallery_fallback_price_and_stock(self):
        ProductImage.objects.create(product=self.zafferan, image='images/products/fallback.jpg', is_main=True)
        self.zafferan.stock = 0
        self.zafferan.save(update_fields=['stock'])
        data = self.suggest('نقل زعفرانی')
        product = next(item for item in data['products'] if item['url'] == self.zafferan.get_absolute_url())
        self.assertTrue(product['image'].endswith('/images/products/fallback.jpg'))
        self.assertEqual(product['price'], '۲۰,۰۰۰')
        self.assertEqual(product['unit'], 'تومان')
        self.assertFalse(product['in_stock'])

    def test_category_suggestions_normalize_mixed_script(self):
        category = Category.objects.create(title='كيک سنتی', slug='cake')
        self.assertIn({'title': category.title, 'url': category.get_absolute_url()}, self.suggest('کیک')['categories'])

    def test_query_is_escaped_in_search_markup_and_preserved_in_links(self):
        query = '<script>alert("search")</script>'
        response = self.search(q=query)
        self.assertNotContains(response, query)
        self.assertContains(response, '&lt;script&gt;alert(&quot;search&quot;)&lt;/script&gt;')
        self.assertEqual(parse_qs(response.context['pagination_query'])['q'], [query])

    def test_shared_search_form_renders_without_a_query(self):
        for route in ('home:home', 'shop:product_list', 'shop:search', 'account:login'):
            with self.subTest(route=route):
                response = self.client.get(reverse(route))
                self.assertEqual(response.status_code, 200)
                self.assertContains(response, 'data-suggest-url=')
                self.assertContains(response, 'search.css')

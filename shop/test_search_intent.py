"""Adversarial fixtures: every returned product must satisfy the whole request."""
from django.test import TestCase, override_settings
from django.urls import reverse

from .models import Category, Product, ProductWeightVariant


@override_settings(SECURE_SSL_REDIRECT=False)
class FeatureIntentSearchTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.category = Category.objects.create(title='شیرینی', slug='sweets')
        cls.almond_sugar = cls.product('نقل بادام', 'almond-sugar', 'حاوی بادام و شکر')
        cls.almond_free = cls.product('نقل بادام ویژه', 'almond-free', 'حاوی بادام. بدونِ شکر', weight=500)
        cls.peanut_free = cls.product('نقل بادام زمینی', 'peanut-free', 'فاقد شکر')
        cls.cashew_free = cls.product('نقل بادام هندی', 'cashew-free', 'بدون شکر')
        cls.unknown = cls.product('نقل ساده', 'unknown', 'شیرینی سنتی با بسته بندی هدیه')
        cls.no_almond = cls.product('نقل بی مغز', 'no-almond', 'بدون بادام و شکر')
        cls.milk = cls.product('شکلات شیری', 'milk', 'حاوی شیر. فاقد بادام')
        cls.english_sugar = cls.product('Traditional sweet', 'english-sugar', 'Contains almond and sugar.')
        cls.english_free = cls.product('Traditional treat', 'english-free', 'Contains almond. Sugar-free.')

    @classmethod
    def product(cls, title, slug, description='', **kwargs):
        values = dict(category=cls.category, price=10000, stock=2, description=description)
        values.update(kwargs)
        return Product.objects.create(title=title, slug=slug, **values)

    def matches(self, query):
        return set(Product.objects.search(query).values_list('pk', flat=True))

    def test_whole_words_do_not_match_larger_words(self):
        self.assertEqual(self.matches('شیر'), {self.milk.pk})
        self.assertNotIn(self.unknown.pk, self.matches('شیر'))
        self.assertFalse(self.matches('شکلا'))

    def test_reviewed_culinary_adjectives_are_exact_aliases(self):
        for base, adjective in (('گردو', 'گردویی'), ('زعفران', 'زعفرانی'), ('دارچین', 'دارچینی'), ('شیر', 'شیری')):
            with self.subTest(base=base):
                product = self.product(f'محصول {adjective}', f'adjective-{base}', 'محصول سنتی')
                self.assertIn(product.pk, self.matches(base))
                self.assertNotIn(self.unknown.pk, self.matches(base))
        self.assertNotIn(self.unknown.pk, self.matches('شیر'))

    def test_almond_is_not_a_peanut_or_cashew(self):
        self.assertEqual(self.matches('بادام'), {self.almond_sugar.pk, self.almond_free.pk})
        self.assertEqual(self.matches('بادام زمینی'), {self.peanut_free.pk})
        self.assertEqual(self.matches('"بادام زمینی"'), {self.peanut_free.pk})
        both = self.product('نقل بادام و بادام زمینی', 'both-almond-peanut', 'با دو نوع مغز')
        self.assertIn(both.pk, self.matches('بادام'))

    def test_all_feature_criteria_are_required_and_negatives_are_not_presence(self):
        self.assertEqual(self.matches('نقل بادام شکر'), {self.almond_sugar.pk})
        self.assertEqual(self.matches('نقل بادام بدون شکر'), {self.almond_free.pk})
        self.assertFalse(self.matches('نقل بادام بدون شکر پسته'))
        for query in ('حاوی شکر', 'شکر دار', 'با شکر'):
            with self.subTest(query=query):
                self.assertEqual(self.matches(query), {self.almond_sugar.pk})

    def test_absence_requires_explicit_evidence_not_missing_keywords(self):
        expected = {self.almond_free.pk, self.peanut_free.pk, self.cashew_free.pk, self.no_almond.pk}
        for query in ('بدون شکر', 'فاقد شکر', 'بدونِ شکر'):
            with self.subTest(query=query):
                self.assertEqual(self.matches(query), expected)
                self.assertNotIn(self.unknown.pk, self.matches(query))

    def test_english_presence_and_absence_intents(self):
        self.assertEqual(self.matches('almond sugar'), {self.english_sugar.pk})
        for query in ('almond without sugar', 'almond no sugar', 'almond sugar-free', 'almond free of sugar'):
            with self.subTest(query=query):
                self.assertEqual(self.matches(query), {self.english_free.pk})

    def test_explicit_ingredient_requests_reject_flavor_only_evidence(self):
        flavor = self.product('نقل بادامی با طعم بادام', 'almond-flavor', 'با طعم طبیعی بادام، حاوی اسانس بادام')
        english_flavor = self.product('Almond flavored sweet', 'english-flavor', 'Contains natural almond flavor')
        actual = self.product('نقل مغزدار', 'actual-almond', 'با مغز بادام')
        ingredient_list = self.product('نقل فهرست مواد', 'ingredient-list', 'مواد تشکیل\u200cدهنده: بادام، شکر')
        self.assertIn(flavor.pk, self.matches('بادام'))
        self.assertIn(english_flavor.pk, self.matches('almond'))
        for query in ('حاوی بادام', 'با بادام', 'بادام دار'):
            with self.subTest(query=query):
                matches = self.matches(query)
                self.assertNotIn(flavor.pk, matches)
                self.assertIn(actual.pk, matches)
                self.assertIn(ingredient_list.pk, matches)
        self.assertNotIn(english_flavor.pk, self.matches('contains almond'))
        self.assertIn(self.english_sugar.pk, self.matches('contains almond'))

    def test_contradictory_records_are_excluded_for_both_intents(self):
        contradictory = self.product('نقل آزمایشی', 'contradictory', 'فاقد شکر. حاوی شکر')
        bare_contradiction = self.product('نقل شکر', 'bare-contradiction', 'بدون شکر')
        for query in ('شکر', 'بدون شکر'):
            with self.subTest(query=query):
                self.assertNotIn(contradictory.pk, self.matches(query))
                self.assertNotIn(bare_contradiction.pk, self.matches(query))

    def test_direct_generic_feature_negations_are_not_positive_evidence(self):
        for index, (query, description) in enumerate((
            ('organic', 'This product is not organic'),
            ('vegan', 'This product is not vegan'),
            ('organic', 'This is not an organic product'),
            ('organic', 'A non-organic product'),
            ('organic', 'A non organic product'),
            ('ارگانیک', 'این محصول غیر ارگانیک است'),
        )):
            with self.subTest(description=description):
                product = self.product('محصول آزمایشی', f'direct-negative-{index}', description)
                self.assertNotIn(product.pk, self.matches(query))
        contradictory = self.product('Organic sweet', 'contradictory-organic', 'This product is not organic')
        self.assertNotIn(contradictory.pk, self.matches('organic'))
        positive = self.product('Special sweet', 'not-only-organic', 'Not only organic, also vegan')
        self.assertIn(positive.pk, self.matches('organic'))
        unknown = self.product('Unknown attributes', 'unknown-organic', 'Traditional sweet')
        self.assertNotIn(unknown.pk, self.matches('without organic'))

    def test_uncertain_feature_mentions_are_not_confirmed_presence(self):
        persian = self.product('نقل هشدار', 'persian-warning', 'ممکن است حاوی بادام باشد')
        english = self.product('Sweet warning', 'english-warning', 'May contain almond')
        self.assertNotIn(persian.pk, self.matches('بادام'))
        self.assertNotIn(english.pk, self.matches('almond'))
        kernel_warning = self.product('هشدار مغز', 'kernel-warning', 'ممکن است حاوی مغز بادام باشد')
        self.assertNotIn(kernel_warning.pk, self.matches('حاوی بادام'))
        no_kernel = self.product('فاقد مغز', 'no-kernel', 'بدون مغز بادام')
        self.assertNotIn(no_kernel.pk, self.matches('بادام'))
        self.assertIn(no_kernel.pk, self.matches('بدون بادام'))

    def test_uncertainty_applies_to_every_coordinated_ingredient(self):
        persian = self.product('نقل هشدار ترکیبی', 'uncertain-list-fa', 'ممکن است حاوی بادام و شکر باشد')
        english = self.product('Combined warning', 'uncertain-list-en', 'May contain almond and sugar')
        for query in ('شکر', 'حاوی شکر'):
            with self.subTest(query=query):
                self.assertNotIn(persian.pk, self.matches(query))
        for query in ('sugar', 'contains sugar'):
            with self.subTest(query=query):
                self.assertNotIn(english.pk, self.matches(query))

    def test_uncertain_generic_features_are_not_confirmed_attributes(self):
        for index, (query, description) in enumerate((
            ('organic', 'This product may be organic'),
            ('organic', 'This might be an organic product'),
            ('vegan', 'This product could be organic and vegan'),
            ('ارگانیک', 'ممکن است ارگانیک باشد'),
            ('ارگانیک', 'شاید ارگانیک باشد'),
            ('وگان', 'احتمال دارد ارگانیک، وگان باشد'),
        )):
            with self.subTest(description=description):
                product = self.product('محصول آزمایشی', f'uncertain-attribute-{index}', description)
                self.assertNotIn(product.pk, self.matches(query))
        confirmed = self.product('Organic sweet', 'confirmed-organic', 'May be suitable for gifting')
        separate = self.product('Special sweet', 'separate-organic', 'May be vegan. Organic ingredients')
        self.assertTrue({confirmed.pk, separate.pk} <= self.matches('organic'))

    def test_persian_uncertainty_does_not_establish_ingredient_presence(self):
        for index, prefix in enumerate(('شاید حاوی', 'احتمال دارد حاوی', 'ممکن است دارای')):
            product = self.product('محصول احتمالی', f'possible-ingredient-{index}', f'{prefix} بادام، شکر باشد')
            for query in ('بادام', 'حاوی بادام', 'شکر', 'حاوی شکر'):
                with self.subTest(prefix=prefix, query=query):
                    self.assertNotIn(product.pk, self.matches(query))

    def test_comma_and_or_absence_lists_apply_to_each_ingredient(self):
        for index, description in enumerate((
            'بدون بادام، شکر و شیر', 'فاقد بادام، شکر، یا شیر',
            'No almond, sugar or milk', 'Without almond, sugar, and milk',
        )):
            product = self.product('محصول فاقد مواد', f'absent-list-{index}', description)
            words = ('بادام', 'شکر', 'شیر') if index < 2 else ('almond', 'sugar', 'milk')
            for word in words:
                with self.subTest(description=description, word=word):
                    self.assertNotIn(product.pk, self.matches(word))
                    self.assertIn(product.pk, self.matches(f'without {word}'))
        separate = self.product('Separate ingredients', 'separate-absence', 'No almond. Contains sugar')
        self.assertIn(separate.pk, self.matches('contains sugar'))
        self.assertNotIn(separate.pk, self.matches('without sugar'))

    def test_uncertain_comma_lists_do_not_establish_presence_or_absence(self):
        for index, description in enumerate((
            'May contain almond, sugar or milk', 'May be almond, sugar and milk free',
            'ممکن است حاوی بادام، شکر و شیر باشد', 'ممکن است بدون بادام، شکر و شیر باشد',
        )):
            product = self.product('محصول نامشخص', f'uncertain-comma-{index}', description)
            words = ('almond', 'sugar', 'milk') if index < 2 else ('بادام', 'شکر', 'شیر')
            for word in words:
                with self.subTest(description=description, word=word):
                    self.assertNotIn(product.pk, self.matches(word))
                    self.assertNotIn(product.pk, self.matches(f'without {word}'))

    def test_uncertain_absence_is_not_confirmed_absence(self):
        persian = self.product('نقل احتمال', 'uncertain-free-fa', 'ممکن است بدون شکر باشد')
        english = self.product('Possible free claim', 'uncertain-free-en', 'This product may be sugar-free')
        self.assertNotIn(persian.pk, self.matches('بدون شکر'))
        self.assertNotIn(english.pk, self.matches('without sugar'))

    def test_disputed_coordinated_absence_does_not_establish_any_absence(self):
        product = self.product('نقل ادعای ترکیبی', 'disputed-absence-list', 'این محصول بدون بادام و شکر نیست')
        for query in ('بدون بادام', 'بدون شکر'):
            with self.subTest(query=query):
                self.assertNotIn(product.pk, self.matches(query))

    def test_negated_absence_is_not_evidence_of_absence(self):
        persian = self.product('نقل ادعای منفی', 'not-sugar-free', 'این محصول بدون شکر نیست')
        english = self.product('Sweet negative claim', 'not-free-english', 'This product is not sugar-free')
        self.assertNotIn(persian.pk, self.matches('بدون شکر'))
        self.assertNotIn(english.pk, self.matches('without sugar'))
        not_without = self.product('Not without', 'not-without', 'This product is not without sugar')
        self.assertNotIn(not_without.pk, self.matches('without sugar'))

    def test_english_does_not_contain_is_explicit_absence_evidence(self):
        product = self.product('Explicit English absence', 'does-not-contain', 'Does not contain sugar')
        self.assertIn(product.pk, self.matches('without sugar'))
        self.assertNotIn(product.pk, self.matches('contains sugar'))

    def test_no_added_sugar_is_not_a_sugar_free_claim_or_presence_evidence(self):
        persian = self.product('نقل با ادعای محدود', 'no-added-persian', 'بدون شکر افزوده')
        english = self.product('Sweet with limited claim', 'no-added-english', 'No added sugar')
        self.assertNotIn(persian.pk, self.matches('بدون شکر'))
        self.assertNotIn(english.pk, self.matches('without sugar'))
        self.assertNotIn(persian.pk, self.matches('حاوی شکر'))
        self.assertNotIn(english.pk, self.matches('contains sugar'))
        self.assertIn(persian.pk, self.matches('بدون شکر افزوده'))
        self.assertIn(english.pk, self.matches('no added sugar'))

    def test_quoted_phrase_is_adjacent_in_one_field(self):
        exact = self.product('نقل گل محمدی', 'exact', 'سنتی')
        separated = self.product('نقل گل', 'separated', 'عطر محمدی')
        reordered = self.product('نقل محمدی گل', 'reordered', 'سنتی')
        distant = self.product('نقل گل خشک محمدی', 'distant', 'سنتی')
        self.assertEqual(self.matches('"گل محمدی"'), {exact.pk})
        self.assertFalse({separated.pk, reordered.pk, distant.pk} & self.matches('«گل محمدی»'))

    def test_unclosed_or_mismatched_quotes_do_not_relax_phrase_matching(self):
        self.product('نقل گل', 'loose-phrase', 'عطر محمدی')
        for query in ('"گل محمدی', 'گل محمدی"', '«گل محمدی', '“گل محمدی»'):
            with self.subTest(query=query):
                self.assertFalse(self.matches(query))

    def test_coordinated_ingredient_requests_require_evidence_for_each_ingredient(self):
        title_only = self.product('نقل شکر', 'sugar-title-only', 'حاوی بادام')
        english_title_only = self.product('Sugar sweet', 'english-sugar-title', 'Contains almond')
        for query in ('با بادام و شکر', 'حاوی بادام و شکر'):
            with self.subTest(query=query):
                matches = self.matches(query)
                self.assertIn(self.almond_sugar.pk, matches)
                self.assertNotIn(title_only.pk, matches)
        self.assertIn(self.english_sugar.pk, self.matches('contains almond and sugar'))
        self.assertNotIn(english_title_only.pk, self.matches('contains almond and sugar'))

    def test_persian_arabic_diacritics_and_joiners_normalize_symmetrically(self):
        product = self.product('کیک ويژه', 'normalized', 'بسته\u200cبندی تازه با كاكائو')
        self.assertIn(product.pk, self.matches('كِيك ویژه بسته بندی'))
        self.assertIn(product.pk, self.matches('"بسته بندی" کاکائو'))

    def test_weight_uses_actual_weight_and_variants_not_unrelated_text(self):
        variant_product = self.product('نقل وزنی', 'variant-product', 'بدون شکر', weight=1000)
        ProductWeightVariant.objects.create(product=variant_product, weight_grams=500, price_toman=12000)
        ProductWeightVariant.objects.create(product=variant_product, weight_grams=250, price_toman=7000)
        text_decoy = self.product('نقل شماره ۵۰۰ گرم', 'weight-decoy', 'بسته بندی هدیه', weight=250)
        expected = {self.almond_free.pk, variant_product.pk}
        for query in ('نقل ۵۰۰ گرم', 'نقل ٥٠٠g', 'نقل 500گرمی'):
            with self.subTest(query=query):
                self.assertEqual(self.matches(query), expected)
                self.assertNotIn(text_decoy.pk, self.matches(query))
        self.assertEqual(self.matches('نقل 500g 250g'), {variant_product.pk})
        self.assertEqual(Product.objects.search('نقل 500g').filter(pk=variant_product.pk).count(), 1)

    def test_overlimit_or_incomplete_queries_do_not_relax_requirements(self):
        for query in ('بدون', 'حاوی', 'free of', 'بادام و', 'بادام و و شکر',
                      'almond and and sugar', '500g free', 'a b c d e f g h i'):
            with self.subTest(query=query):
                self.assertFalse(self.matches(query))

    def test_decimal_weights_match_recorded_grams_without_splitting_the_number(self):
        exact = self.product('نقل وزنی', 'decimal-weight', 'بدون شکر', weight=500)
        decoy = self.product('نقل شماره ۰', 'decimal-weight-decoy', 'بدون شکر', weight=5000)
        for query in ('نقل 0.5kg', 'نقل ۰٫۵ کیلوگرم', 'نقل 500.0g'):
            with self.subTest(query=query):
                self.assertIn(exact.pk, self.matches(query))
                self.assertNotIn(decoy.pk, self.matches(query))
        for query in ('نقل 0.5g', 'نقل 0.0001kg', 'نقل 0.50000000000000000000000000001kg'):
            with self.subTest(query=query):
                self.assertFalse(self.matches(query))

    def test_uncertain_and_excluded_features_are_filtered_on_every_public_route(self):
        exact = self.product('Special sweet', 'public-organic', 'Organic ingredients. No almond, sugar or milk')
        self.product('Uncertain sweet', 'public-uncertain-organic', 'May be organic. No sugar')
        self.product('Sugar sweet', 'public-sugar-organic', 'Organic ingredients. Contains sugar')
        query = 'organic without sugar'
        for route, kwargs in (
            ('shop:search', {}), ('shop:product_list', {}),
            ('shop:category_detail', {'slug': self.category.slug}),
        ):
            for sort in ('relevance', 'price_asc', 'price_desc', '-created_at'):
                with self.subTest(route=route, sort=sort):
                    response = self.client.get(reverse(route, kwargs=kwargs), {'q': query, 'sort': sort})
                    self.assertEqual({item.pk for item in response.context['products']}, {exact.pk})
        suggestions = self.client.get(reverse('shop:search_suggest'), {'q': query}).json()
        self.assertEqual(suggestions['total'], 1)
        self.assertEqual([item['url'] for item in suggestions['products']], [exact.get_absolute_url()])

    def test_oversized_queries_never_drop_the_final_requirement_on_public_routes(self):
        query = 'بادام ' + (' ' * 100) + 'پسته'
        self.assertFalse(self.matches(query))
        for route, kwargs in (
            ('shop:search', {}), ('shop:product_list', {}),
            ('shop:category_detail', {'slug': self.category.slug}),
        ):
            with self.subTest(route=route):
                response = self.client.get(reverse(route, kwargs=kwargs), {'q': query})
                self.assertFalse(list(response.context['products']))
                self.assertEqual(response.context['query_error'], 'too_long')
        suggestions = self.client.get(reverse('shop:search_suggest'), {'q': query}).json()
        self.assertEqual(suggestions['total'], 0)
        self.assertEqual(suggestions['products'], [])
        self.assertEqual(suggestions['categories'], [])
        self.assertEqual(suggestions['query_error'], 'too_long')

    def test_invalid_query_guidance_is_consistent_on_public_routes(self):
        for route, kwargs in (
            ('shop:search', {}), ('shop:product_list', {}),
            ('shop:category_detail', {'slug': self.category.slug}),
        ):
            with self.subTest(route=route):
                response = self.client.get(reverse(route, kwargs=kwargs), {'q': 'بادام بدون'})
                self.assertFalse(list(response.context['products']))
                self.assertEqual(response.context['query_error'], 'invalid')
        response = self.client.get(reverse('shop:search_suggest'), {'q': 'بادام بدون'}).json()
        self.assertEqual(response['query_error'], 'invalid')
        self.assertEqual(response['products'], [])
        self.assertEqual(self.client.get(reverse('shop:search_suggest')).json()['query_error'], '')

    def test_all_public_search_routes_apply_the_same_criteria(self):
        query = 'بادام بدون شکر'
        expected = {self.almond_free.pk}
        for route, kwargs in (
            ('shop:search', {}), ('shop:product_list', {}),
            ('shop:category_detail', {'slug': self.category.slug}),
        ):
            with self.subTest(route=route):
                response = self.client.get(reverse(route, kwargs=kwargs), {'q': query})
                self.assertEqual(response.status_code, 200)
                self.assertEqual({item.pk for item in response.context['products']}, expected)
        suggestions = self.client.get(reverse('shop:search_suggest'), {'q': query}).json()
        self.assertEqual([item['url'] for item in suggestions['products']], [self.almond_free.get_absolute_url()])

    def test_combined_flavor_absence_and_weight_are_required_on_every_public_route(self):
        exact = self.product('نقل گردویی زعفرانی', 'complete-criteria', 'حاوی گردو و زعفران. بدون شکر', weight=500)
        self.product('نقل گردویی', 'missing-saffron', 'حاوی گردو. بدون شکر', weight=500)
        self.product('نقل زعفرانی', 'missing-walnut', 'حاوی زعفران. بدون شکر', weight=500)
        self.product('نقل گردویی زعفرانی', 'unknown-sugar', 'حاوی گردو و زعفران', weight=500)
        self.product('نقل گردویی زعفرانی ۵۰۰ گرم', 'wrong-recorded-weight', 'بدون شکر', weight=250)
        self.product('نقل گردویی زعفرانی', 'inactive-exact', 'بدون شکر', weight=500, is_active=False)
        query = 'نقل گردو زعفران بدون شکر ۵۰۰ گرم'
        for route, kwargs in (
            ('shop:search', {}), ('shop:product_list', {}),
            ('shop:category_detail', {'slug': self.category.slug}),
        ):
            for sort in ('relevance', 'price_asc', 'price_desc', '-created_at'):
                with self.subTest(route=route, sort=sort):
                    response = self.client.get(reverse(route, kwargs=kwargs), {'q': query, 'sort': sort})
                    self.assertEqual({item.pk for item in response.context['products']}, {exact.pk})
        suggestions = self.client.get(reverse('shop:search_suggest'), {'q': query}).json()
        self.assertEqual(suggestions['total'], 1)
        self.assertEqual([item['url'] for item in suggestions['products']], [exact.get_absolute_url()])

    def test_matching_is_lazy_and_runs_as_a_database_query(self):
        with self.assertNumQueries(0):
            products = Product.objects.search('بادام بدون شکر')
        with self.assertNumQueries(1):
            self.assertEqual(set(products.values_list('pk', flat=True)), {self.almond_free.pk})


@override_settings(SECURE_SSL_REDIRECT=False)
class SingleLetterSearchTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.category = Category.objects.create(title='نقل', slug='plain-letter')
        cls.letter_category = Category.objects.create(title='زعفران', slug='saffron-letter')
        cls.starts = cls.product('زعفران', 'letter-start')
        cls.title_match = cls.product('نقل زعفران', 'letter-title')
        cls.additional_description_match = cls.product('حلوا', 'letter-additional-description', description='مزه')
        cls.description_match = cls.product('گلاب', 'letter-description', description='با عطر زعفران')
        cls.category_match = cls.product('باسلوق', 'letter-category', category=cls.letter_category)
        cls.negated_text = cls.product('نقل ساده', 'letter-negated', description='بدون زعفران')
        cls.decoy = cls.product('نقل ساده', 'letter-nonmatch')
        cls.expected = {
            cls.starts.pk, cls.title_match.pk, cls.additional_description_match.pk,
            cls.description_match.pk, cls.category_match.pk, cls.negated_text.pk,
        }

    @classmethod
    def product(cls, title, slug, **kwargs):
        values = dict(category=cls.category, description='خالص', price=10000, stock=2)
        values.update(kwargs)
        return Product.objects.create(title=title, slug=slug, **values)

    def matches(self, query):
        return set(Product.objects.search(query).values_list('pk', flat=True))

    def test_single_letter_matches_inside_each_catalog_text_field_only(self):
        self.assertEqual(self.matches('ز'), self.expected)
        self.assertNotIn(self.decoy.pk, self.matches('ز'))

    def test_single_letter_normalizes_arabic_persian_letters_and_diacritics(self):
        for index, (titles, queries) in enumerate((
            (('کاکائو', 'كِاكائو'), ('ک', 'ك', ' كِ ')),
            (('سینی', 'سِيني'), ('ی', 'ي', 'ى', ' یِ ')),
        )):
            expected = set()
            category_urls = set()
            for variant, title in enumerate(titles):
                expected.add(self.product(title, f'letter-normalized-{index}-{variant}').pk)
                category = Category.objects.create(title=title, slug=f'letter-category-{index}-{variant}')
                category_urls.add(category.get_absolute_url())
            for query in queries:
                with self.subTest(query=query):
                    self.assertEqual(self.matches(query), expected)
                    suggestions = self.client.get(reverse('shop:search_suggest'), {'q': query}).json()
                    self.assertEqual({item['url'] for item in suggestions['categories']}, category_urls)

    def test_only_a_lone_letter_uses_substring_matching(self):
        self.product('بسته ۵۰۰', 'letter-number-decoy')
        for query in ('"ز"', 'ز!', 'ز ز', 'زعف', '۵', 'بدون ز'):
            with self.subTest(query=query):
                self.assertFalse(self.matches(query))

    def test_lone_connector_letter_is_literal(self):
        self.assertEqual(self.matches('و'), {
            self.additional_description_match.pk, self.category_match.pk, self.negated_text.pk,
        })

    def test_single_letter_is_consistent_on_public_routes_and_suggestions(self):
        self.product('زعفران', 'inactive-letter', is_active=False)
        hidden_category = Category.objects.create(title='زعفران', slug='hidden-letter', is_active=False)
        self.product('زعفران', 'hidden-category-letter', category=hidden_category)
        for route, kwargs, expected in (
            ('shop:search', {}, self.expected),
            ('shop:product_list', {}, self.expected),
            ('shop:category_detail', {'slug': self.category.slug}, self.expected - {self.category_match.pk}),
        ):
            for sort in ('relevance', 'price_asc', 'price_desc', '-created_at'):
                with self.subTest(route=route, sort=sort):
                    response = self.client.get(reverse(route, kwargs=kwargs), {'q': 'ز', 'sort': sort})
                    self.assertEqual({item.pk for item in response.context['products']}, expected)
                    self.assertEqual(response.context['query_error'], '')
        suggestions = self.client.get(reverse('shop:search_suggest'), {'q': 'ز'}).json()
        self.assertEqual(suggestions['total'], len(self.expected))
        expected_urls = {product.get_absolute_url() for product in Product.objects.filter(pk__in=self.expected)}
        self.assertEqual({item['url'] for item in suggestions['products']}, expected_urls)
        self.assertEqual(suggestions['categories'], [{
            'title': self.letter_category.title, 'url': self.letter_category.get_absolute_url(),
        }])
        self.assertEqual(suggestions['query_error'], '')

    def test_single_letter_ranks_title_and_title_prefix_matches_first(self):
        products = list(Product.objects.search('ز'))
        self.assertEqual(products[:2], [self.starts, self.title_match])
        self.assertLess(products.index(self.title_match), products.index(self.description_match))

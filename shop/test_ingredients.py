from django.test import TestCase, override_settings

from .models import Category, Product


@override_settings(SECURE_SSL_REDIRECT=False)
class ProductIngredientsTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        category = Category.objects.create(title='نقل', slug='ingredient-details')
        cls.walnut = Product.objects.create(
            category=category, title='نقل ویژه', slug='walnut-detail', price=10000,
            description='شیرینی سنتی', ingredients='  مغز گردو  \r\n  \r\nگلاب\n',
        )
        cls.almond = Product.objects.create(
            category=category, title='نقل ساده', slug='almond-detail', price=12000,
            description='مناسب پذیرایی', ingredients='بادام\n<script>example()</script>',
        )

    def test_description_lists_only_this_products_ingredients_in_order(self):
        response = self.client.get(self.walnut.get_absolute_url())
        self.assertContains(response, self.walnut.description)
        self.assertRegex(response.content.decode(),
                         r'(?s)class="product-description[^"]*"(?:(?!</div>).)*<h3[^>]*>ترکیبات</h3>')
        self.assertContains(response, '<p class="product-ingredients-list">مغز گردو، گلاب</p>', html=True)
        self.assertNotContains(response, 'بادام')

        response = self.client.get(self.almond.get_absolute_url())
        self.assertContains(response, 'بادام، ')
        self.assertNotContains(response, 'مغز گردو')
        self.assertContains(response, '&lt;script&gt;example()&lt;/script&gt;')
        self.assertNotContains(response, '<script>example()</script>')

    def test_common_recipe_has_a_short_heading_and_no_notice(self):
        self.walnut.ingredients_partial = True
        self.walnut.save(update_fields=['ingredients_partial'])
        response = self.client.get(self.walnut.get_absolute_url())
        self.assertContains(response, '<h3 id="ingredients-title">ترکیبات رایج</h3>', html=True)
        self.assertContains(response, 'مغز گردو، گلاب')
        self.assertNotContains(response, 'این فهرست کامل نیست')

    def test_missing_ingredients_do_not_render_an_empty_section(self):
        for value in ('', '  \r\n\t'):
            with self.subTest(ingredients=value):
                self.walnut.ingredients = value
                self.walnut.save(update_fields=['ingredients'])
                response = self.client.get(self.walnut.get_absolute_url())
                self.assertNotContains(response, 'ingredients-title')
                self.assertNotContains(response, 'class="product-ingredients-list"')

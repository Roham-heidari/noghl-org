from datetime import date

from django.contrib.auth import get_user_model
from django.test import Client, TestCase, override_settings
from django.urls import reverse

from .models import Category, Favorite, Product


@override_settings(SECURE_SSL_REDIRECT=False)
class FavoriteTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.user = get_user_model().objects.create_user(
            first_name='Sara', last_name='Test', email='customer@example.com', username='customer',
            password='test-password', phone='09000000000', birthday=date(1996, 1, 1),
        )
        category = Category.objects.create(title='نقل', slug='noghl')
        cls.first = Product.objects.create(
            category=category, title='نقل گردویی', slug='walnut', price=40000, stock=0,
            is_featured=True, is_bestseller=True,
        )
        cls.second = Product.objects.create(
            category=category, title='نقل بادامی', slug='almond', price=60000, stock=2,
        )
        cls.favorites = reverse('shop:favorite_list')
        cls.update = reverse('shop:update_favorite', args=[cls.first.pk])

    def test_guest_can_save_remove_and_return_to_a_filtered_listing_without_js(self):
        listing = reverse('shop:product_list') + '?category=noghl&sort=price_asc'
        response = self.client.post(self.update, {'intent': 'save', 'next': listing}, follow=True)
        self.assertRedirects(response, listing)
        self.assertContains(response, 'aria-pressed="true"', count=1)
        self.assertContains(response, 'aria-pressed="false"', count=1)
        self.assertContains(response, f'href="{self.favorites}"')
        self.assertEqual(self.client.get(self.favorites).context['products'], [self.first])
        self.assertEqual(Client().get(self.favorites).context['products'], [])
        self.assertFalse(Favorite.objects.exists())
        response = self.client.post(self.update, {'intent': 'remove'}, follow=True)
        self.assertContains(response, 'هنوز محصولی ذخیره نکرده‌اید')
        self.assertNotContains(response, 'data-product-id=')

    def test_login_merges_guest_choices_with_existing_favorites_and_keeps_them_private(self):
        Favorite.objects.create(user=self.user, product=self.first)
        for product in (self.first, self.second):
            url = reverse('shop:update_favorite', args=[product.pk])
            self.client.post(url, {'intent': 'save'})
        self.client.post(reverse('account:login'), {
            'login_identifier': self.user.email, 'password': 'test-password',
        })
        self.assertEqual(self.user.favorites.count(), 2)
        self.client.logout()
        self.assertEqual(self.client.get(self.favorites).context['products'], [])
        other_browser = Client()
        other_browser.force_login(self.user)
        self.assertEqual(other_browser.get(self.favorites).context['products'], [self.second, self.first])

    def test_async_requests_are_idempotent_and_all_repeated_cards_render_the_same_state(self):
        self.client.force_login(self.user)
        for intent, expected in [('save', True), ('remove', False)]:
            for _ in range(2):
                response = self.client.post(self.update, {'intent': intent}, HTTP_ACCEPT='application/json')
                self.assertEqual(response.json()['saved'], expected)
            response = self.client.get(reverse('home:home'))
            copies = response.content.count(f'data-product-id="{self.first.pk}"'.encode())
            self.assertGreater(copies, 1)
            self.assertContains(response, 'aria-pressed="true"', count=copies if expected else 0)
            self.assertEqual(Favorite.objects.count(), int(expected))

    def test_inactive_or_deleted_products_disappear_and_do_not_break_login(self):
        self.client.post(self.update, {'intent': 'save'})
        second_url = reverse('shop:update_favorite', args=[self.second.pk])
        self.client.post(second_url, {'intent': 'save'})
        Product.objects.filter(pk=self.first.pk).update(is_active=False)
        self.second.delete()
        self.assertEqual(self.client.get(self.favorites).context['products'], [])
        self.assertEqual(self.client.post(self.update, {'intent': 'save'}).status_code, 404)
        self.client.force_login(self.user)
        self.assertFalse(Favorite.objects.exists())

    def test_only_valid_csrf_protected_posts_can_change_favorites_and_return_urls_stay_local(self):
        self.assertEqual(self.client.get(self.update).status_code, 405)
        self.assertEqual(self.client.post(self.update, {'intent': 'unknown'}).status_code, 400)
        browser = Client(enforce_csrf_checks=True)
        self.assertEqual(browser.post(self.update, {'intent': 'save'}).status_code, 403)
        response = self.client.post(self.update, {'intent': 'save', 'next': '//example.com/other/'})
        self.assertRedirects(response, self.favorites)

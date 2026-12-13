from django.contrib.auth import get_user_model
from django.test import Client, TestCase, override_settings
from django.urls import reverse

from .models import Category, Product, ProductReview


@override_settings(SECURE_SSL_REDIRECT=False)
class ProductReviewTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        category = Category.objects.create(title='نقل', slug='noghl')
        cls.product = Product.objects.create(
            category=category, title='نقل گردویی', slug='نقل-گردویی', price=100000,
        )
        cls.detail = cls.product.get_absolute_url()
        cls.submit = reverse('shop:add_review', kwargs={'slug': cls.product.slug})
        cls.queue = reverse('management:product_review_list')
        cls.customer = get_user_model().objects.create(
            first_name='مریم', last_name='احمدی', email='customer@example.com',
            username='customer', phone='09123456789', birthday='1990-01-01',
        )
        cls.manager = get_user_model().objects.create(
            first_name='مدیر', last_name='فروشگاه', email='manager@example.com',
            username='manager', phone='09123456780', birthday='1990-01-01', role='manager',
        )

    def test_guest_comment_is_private_until_manager_approval_and_can_be_hidden_again(self):
        page = self.client.get(self.detail)
        self.assertContains(page, 'name="name"')
        self.assertContains(page, 'name="rating"', count=5)
        self.assertContains(page, 'name="comment"')
        self.assertNotContains(page, 'برای ثبت نظر <a')

        comment = 'نقل خوشمزه‌ای بود. ' * 10 + 'پایان نظر مهمان'
        posted = self.client.post(self.submit, {
            'name': '  سحر ', 'rating': 4, 'comment': comment,
            'is_approved': 'on', 'user': self.manager.pk,
        }, follow=True)
        review = ProductReview.objects.get()
        self.assertIsNone(review.user_id)
        self.assertEqual(review.product, self.product)
        self.assertEqual(review.name, 'سحر')
        self.assertFalse(review.is_approved)
        self.assertContains(posted, 'نظر شما ثبت شد')
        self.assertNotContains(posted, comment)
        self.assertEqual(posted.context['review_count'], 0)
        self.assertEqual(posted.context['avg_rating'], 0)
        self.assertEqual(posted.context['rating_stars'], 0)

        update = reverse('management:product_review_update', args=[review.pk])
        manager = Client()
        manager.force_login(self.manager)
        queue = manager.get(self.queue, {'approved': 'pending'})
        self.assertContains(queue, 'سحر')
        self.assertContains(queue, '(مهمان)')
        self.assertContains(queue, comment)
        manager.post(update, {'rating': 4, 'is_approved': 'on'})
        published = self.client.get(self.detail)
        self.assertContains(published, comment)
        self.assertEqual(published.context['review_count'], 1)
        self.assertEqual(published.context['avg_rating'], 4)
        self.assertEqual(published.context['rating_stars'], 4)
        manager.post(update, {'rating': 4})
        self.assertNotContains(self.client.get(self.detail), comment)

    def test_no_name_is_required_and_non_managers_cannot_approve(self):
        self.client.post(self.submit, {'rating': 5, 'comment': 'عطر خوبی داشت.'})
        review = ProductReview.objects.get()
        self.assertEqual(review.name, 'مهمان')
        update = reverse('management:product_review_update', args=[review.pk])
        for user in (None, self.customer):
            with self.subTest(user=user):
                if user:
                    self.client.force_login(user)
                self.assertEqual(self.client.get(self.queue).status_code, 302)
                self.client.post(update, {'rating': 5, 'is_approved': 'on'})
                review.refresh_from_db()
                self.assertFalse(review.is_approved)
                self.assertNotContains(self.client.get(self.detail), review.comment)

    def test_members_can_preview_only_their_own_pending_comment(self):
        self.client.post(self.submit, {'rating': 1, 'comment': 'نظر مهمان دیگر'})
        self.client.force_login(self.customer)
        self.client.post(self.submit, {'rating': 5, 'comment': 'نظر عضو'})
        review = ProductReview.objects.get(user=self.customer)
        self.assertEqual(review.name, self.customer.get_full_name())
        self.assertFalse(review.is_approved)
        page = self.client.get(self.detail)
        self.assertNotContains(page, 'نظر مهمان دیگر')
        self.assertContains(page, 'نظر عضو')
        self.assertContains(page, 'در انتظار تأیید مدیر')
        self.assertEqual(page.context['review_count'], 0)
        self.assertNotContains(Client().get(self.detail), 'نظر عضو')

    def test_invalid_reviews_retain_input_without_creating_records(self):
        for invalid in ({'rating': 'x'}, {'rating': 6}, {'rating': 0}, {'rating': ''},
                        {'name': 'م' * 101}, {'comment': ' '*5}, {'comment': 'ب' * 2001}):
            with self.subTest(field=next(iter(invalid))):
                data = {'name': 'سمیرا', 'comment': 'طعم خوب', 'rating': 4, **invalid}
                response = self.client.post(self.submit, data)
                self.assertIn(next(iter(invalid)), response.context['review_form'].errors)
                self.assertContains(response, 'طعم خوب' if 'comment' not in invalid else 'سمیرا')
                self.assertFalse(ProductReview.objects.exists())

    def test_submission_requires_post_csrf_and_an_active_product(self):
        data = {'rating': 3, 'comment': 'تازه بود.'}
        self.assertEqual(self.client.get(self.submit).status_code, 405)
        self.assertEqual(Client(enforce_csrf_checks=True).post(self.submit, data).status_code, 403)
        self.product.is_active = False
        self.product.save(update_fields=['is_active'])
        self.assertEqual(self.client.post(self.submit, data).status_code, 404)
        self.assertFalse(ProductReview.objects.exists())

import re

from django.db import models
from django.db.models import Case, F, IntegerField, Q, Value, When
from django.db.models.functions import Replace
from django.urls import reverse


# Keep the same normalization in Python and SQL, including mixed keyboard input.
SEARCH_REPLACEMENTS = (('ي', 'ی'), ('ى', 'ی'), ('ك', 'ک'), ('\u200c', ' '))
MAX_SEARCH_LENGTH = 100
MAX_SEARCH_TERMS = 8


def search_terms(query):
    """Return bounded, unique words, treating whitespace and punctuation as separators."""
    query = (query or '').strip()[:MAX_SEARCH_LENGTH]
    for source, target in SEARCH_REPLACEMENTS:
        query = query.replace(source, target)
    return list(dict.fromkeys(re.findall(r'[^\W_]+', query.casefold())))[:MAX_SEARCH_TERMS]


def normalized_search_field(field):
    """Normalize stored text without modifying catalog data or requiring a migration."""
    expression = F(field)
    for source, target in SEARCH_REPLACEMENTS:
        expression = Replace(expression, Value(source), Value(target), output_field=models.TextField())
    return expression


def search_condition(query, *fields):
    """Match every query word in at least one normalized field alias."""
    terms = search_terms(query)
    if not terms:
        return Q(pk__in=[])
    condition = Q()
    for term in terms:
        matches_term = Q()
        for field in fields:
            matches_term |= Q(**{f'{field}__icontains': term})
        condition &= matches_term
    return condition


class ProductQuerySet(models.QuerySet):
    def search(self, query):
        """جستجو در نام، توضیحات و دسته‌بندی؛ محصول‌هایی که واژه‌ها در نامشان آمده بالاتر می‌آیند."""
        terms = search_terms(query)
        if not terms:
            return self.none()
        phrase = ' '.join(terms)
        fields = ('title', 'short_description', 'description', 'category__title')
        aliases = {f'_search_{index}': normalized_search_field(field) for index, field in enumerate(fields)}
        products = self.alias(**aliases)
        title_hits = None
        for term in terms:
            hit = Case(
                When(search_condition(term, '_search_0'), then=Value(1)),
                default=Value(0), output_field=IntegerField(),
            )
            title_hits = hit if title_hits is None else title_hits + hit
        # محصول‌هایی که در یک لحظه ساخته شده‌اند هم ترتیب ثابت داشته باشند
        return products.filter(
            search_condition(phrase, *aliases)
        ).annotate(
            title_hits=title_hits,
            starts_with_query=Case(
                When(_search_0__istartswith=phrase, then=Value(1)),
                default=Value(0), output_field=IntegerField(),
            ),
        ).order_by('-title_hits', '-starts_with_query', '-created_at', '-pk')

    def order_by_sale_price(self, descending=False):
        """Order by the same valid discount price displayed by Product.unit_price."""
        return self.alias(
            _sale_price=Case(
                When(discount_price__gt=0, discount_price__lt=F('price'), then=F('discount_price')),
                default=F('price'), output_field=IntegerField(),
            ),
        ).order_by('-_sale_price' if descending else '_sale_price', '-pk')


class Category(models.Model):
    """دسته‌بندی محصولات تاتلی دانه (نقل، حلوا، باسلوق، عرقیات گیاهی)"""
    title = models.CharField(max_length=100, verbose_name="عنوان دسته‌بندی")
    slug = models.SlugField(unique=True, verbose_name="متن URL")
    description = models.TextField(blank=True, verbose_name="توضیحات دسته‌بندی")
    image = models.ImageField(
        upload_to='images/categories', blank=True, null=True,
        verbose_name="تصویر دسته‌بندی"
    )
    is_active = models.BooleanField(default=True, verbose_name="فعال")
    created_at = models.DateTimeField(auto_now_add=True, verbose_name="تاریخ ایجاد")

    class Meta:
        verbose_name = "دسته‌بندی"
        verbose_name_plural = "دسته‌بندی‌ها"
        ordering = ['title']

    def __str__(self):
        return self.title

    def get_absolute_url(self):
        return reverse('shop:category_detail', kwargs={'slug': self.slug})


class Product(models.Model):
    """محصولات فروشگاه تاتلی دانه"""
    category = models.ForeignKey(
        Category, on_delete=models.PROTECT,
        related_name='products', verbose_name="دسته‌بندی"
    )
    title = models.CharField(max_length=150, verbose_name="عنوان محصول")
    slug = models.SlugField(unique=True, verbose_name="متن URL")
    short_description = models.TextField(
        blank=True, verbose_name="توضیحات کوتاه"
    )
    description = models.TextField(verbose_name="توضیحات کامل")
    price = models.PositiveIntegerField(verbose_name="قیمت (تومان)")
    discount_price = models.PositiveIntegerField(
        blank=True, null=True, verbose_name="قیمت تخفیف‌دار (تومان)"
    )
    weight = models.PositiveIntegerField(
        default=0, blank=True, verbose_name="وزن (گرم)"
    )
    stock = models.PositiveIntegerField(default=0, verbose_name="موجودی انبار")
    is_active = models.BooleanField(default=True, verbose_name="فعال")
    is_featured = models.BooleanField(default=False, verbose_name="محصول ویژه")
    is_bestseller = models.BooleanField(default=False, verbose_name="پرفروش")
    image = models.ImageField(
        upload_to='images/products', blank=True, null=True,
        verbose_name="تصویر اصلی محصول"
    )
    created_at = models.DateTimeField(auto_now_add=True, verbose_name="تاریخ ایجاد")
    updated_at = models.DateTimeField(auto_now=True, verbose_name="تاریخ به‌روزرسانی")

    objects = ProductQuerySet.as_manager()

    class Meta:
        verbose_name = "محصول"
        verbose_name_plural = "محصولات"
        ordering = ['-created_at']

    def __str__(self):
        return self.title

    def get_absolute_url(self):
        return reverse('shop:product_detail', kwargs={'slug': self.slug})

    @property
    def has_discount(self):
        return bool(self.discount_price and self.discount_price < self.price)

    @property
    def discount_percent(self):
        if self.has_discount:
            return int(round((self.price - self.discount_price) / self.price * 100))
        return 0

    @property
    def unit_price(self):
        """قیمت قابل فروش (تخفیف‌دار اگر داشته باشد)"""
        return self.discount_price if self.has_discount else self.price

    @property
    def is_in_stock(self):
        return self.stock > 0


class ProductWeightVariant(models.Model):
    """گزینه‌ی وزن و قیمت برای محصول (قیمت مستقل برای هر وزن)"""
    product = models.ForeignKey(
        Product, on_delete=models.CASCADE,
        related_name='weight_variants', verbose_name="محصول"
    )
    weight_grams = models.PositiveIntegerField(verbose_name="وزن (گرم)")
    price_toman = models.PositiveIntegerField(verbose_name="قیمت (تومان)")

    class Meta:
        verbose_name = "گزینه وزن و قیمت"
        verbose_name_plural = "گزینه‌های وزن و قیمت"
        ordering = ['weight_grams']
        unique_together = ('product', 'weight_grams')

    def __str__(self):
        return f'{self.weight_grams} گرم - {self.price_toman:,} تومان'


class ProductImage(models.Model):
    product = models.ForeignKey(
        Product, on_delete=models.CASCADE,
        related_name='images', verbose_name="محصول"
    )
    image = models.ImageField(
        upload_to='images/products', verbose_name="تصویر"
    )
    is_main = models.BooleanField(default=False, verbose_name="تصویر اصلی")
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        verbose_name = "تصویر محصول"
        verbose_name_plural = "تصاویر محصول"
        ordering = ['-is_main', 'created_at']

    def __str__(self):
        return f'تصویر {self.product.title}'


class ProductReview(models.Model):
    RATING_CHOICES = [(i, str(i)) for i in range(1, 6)]

    product = models.ForeignKey(
        Product, on_delete=models.CASCADE,
        related_name='reviews', verbose_name="محصول"
    )
    user = models.ForeignKey(
        'account.User', on_delete=models.CASCADE,
        related_name='product_reviews', blank=True, null=True,
        verbose_name="کاربر"
    )
    name = models.CharField(max_length=100, verbose_name="نام")
    rating = models.PositiveSmallIntegerField(
        choices=RATING_CHOICES, default=5, verbose_name="امتیاز"
    )
    comment = models.TextField(verbose_name="نظر")
    is_approved = models.BooleanField(default=False, verbose_name="تایید شده")
    created_at = models.DateTimeField(auto_now_add=True, verbose_name="تاریخ ایجاد")

    class Meta:
        verbose_name = "نظر محصول"
        verbose_name_plural = "نظرات محصول"
        ordering = ['-created_at']

    def __str__(self):
        return f'نظر {self.name} برای {self.product.title}'

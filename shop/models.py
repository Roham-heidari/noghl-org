from django.conf import settings
from django.core.validators import MinValueValidator
from django.db import models
from django.db.models import Case, Exists, F, IntegerField, OuterRef, Q, Subquery, Value, When
from django.db.models.functions import Coalesce
from django.urls import reverse

from .search import (
    MAX_SEARCH_LENGTH, MAX_SEARCH_TERMS, criterion_condition, normalize_text,
    normalized_search_field, parse_query, search_condition, search_terms,
)


class ProductQuerySet(models.QuerySet):
    def search(self, query):
        """Require evidence for every requested criterion; rank title matches first."""
        intent = parse_query(query)
        if not intent.valid:
            return self.none()
        fields = ('title', 'description', 'category__title')
        aliases = {f'_search_{index}': normalized_search_field(field) for index, field in enumerate(fields)}
        aliases['_search_ingredients'] = normalized_search_field('ingredients')
        products = self.alias(**aliases)
        title_hits = Value(0, output_field=IntegerField())
        condition = Q()
        for index, criterion in enumerate(intent.criteria):
            if criterion.grams is not None:
                weight_alias = f'_search_weight_{index}'
                products = products.alias(**{weight_alias: Exists(
                    ProductWeightVariant.objects.filter(product_id=OuterRef('pk'), weight_grams=criterion.grams)
                )})
                condition &= Q(weight=criterion.grams) | Q(**{weight_alias: True})
                continue
            condition &= criterion_condition(criterion, *aliases, ingredient_fields=('_search_ingredients',))
            hit = Case(
                When(criterion_condition(criterion, '_search_0'), then=Value(1)),
                default=Value(0), output_field=IntegerField(),
            )
            title_hits = title_hits + hit
        return products.filter(condition).annotate(
            title_hits=title_hits,
            starts_with_query=Case(
                When(_search_0__istartswith=normalize_text((query or '').strip()[:MAX_SEARCH_LENGTH]), then=Value(1)),
                default=Value(0), output_field=IntegerField(),
            ),
        ).order_by('-title_hits', '-starts_with_query', '-created_at', '-pk')

    def order_by_sale_price(self, descending=False):
        """Sort by the same default weight price displayed by purchase_options."""
        configured = ProductWeightVariant.objects.filter(product_id=OuterRef('pk'))
        valid = configured.filter(weight_grams__gt=0, price_toman__gt=0)
        # Resolve an exact base-weight match first, otherwise the smallest valid
        # weight. Separate subqueries also support SQLite's correlated queries.
        variant_price = Coalesce(
            Subquery(valid.filter(weight_grams=OuterRef('weight')).values('price_toman')[:1]),
            Subquery(valid.order_by('weight_grams').values('price_toman')[:1]),
            output_field=IntegerField(),
        )
        return self.alias(
            _sale_price=Case(
                When(Exists(configured), then=variant_price),
                When(discount_price__gt=0, discount_price__lt=F('price'), then=F('discount_price')),
                When(price__gt=0, then=F('price')),
                default=Value(None), output_field=IntegerField(),
            ),
        ).order_by(
            F('_sale_price').desc(nulls_last=True) if descending else F('_sale_price').asc(nulls_last=True),
            '-pk',
        )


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
    description = models.TextField(
        verbose_name="توضیحات کامل",
        help_text="معرفی و ویژگی‌های محصول را بنویسید و مواد اولیه را در بخش ترکیبات وارد کنید.",
    )
    ingredients = models.TextField(
        blank=True, default='', verbose_name="ترکیبات",
        help_text="تمام مواد اولیه واقعی محصول را، هر مورد در یک خط، وارد کنید.",
    )
    ingredients_partial = models.BooleanField(default=False, verbose_name="نمایش به‌عنوان «ترکیبات رایج»")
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
    def ingredient_list(self):
        return tuple(line.strip() for line in self.ingredients.splitlines() if line.strip())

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

    @property
    def purchase_options(self):
        from .pricing import get_purchase_options
        return get_purchase_options(self)


class ProductWeightVariant(models.Model):
    """گزینه‌ی وزن و قیمت برای محصول (قیمت مستقل برای هر وزن)"""
    product = models.ForeignKey(
        Product, on_delete=models.CASCADE,
        related_name='weight_variants', verbose_name="محصول"
    )
    weight_grams = models.PositiveIntegerField(verbose_name="وزن (گرم)", validators=[MinValueValidator(1)])
    price_toman = models.PositiveIntegerField(verbose_name="قیمت (تومان)", validators=[MinValueValidator(1)])

    class Meta:
        verbose_name = "گزینه وزن و قیمت"
        verbose_name_plural = "گزینه‌های وزن و قیمت"
        ordering = ['weight_grams']
        unique_together = ('product', 'weight_grams')

    def __str__(self):
        return f'{self.weight_grams} گرم - {self.price_toman:,} تومان'


class Favorite(models.Model):
    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name='favorites')
    product = models.ForeignKey(Product, on_delete=models.CASCADE, related_name='favorites')

    class Meta:
        constraints = [
            models.UniqueConstraint(fields=['user', 'product'], name='unique_favorite_product_per_user'),
        ]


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

from django.db import models
from django.urls import reverse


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

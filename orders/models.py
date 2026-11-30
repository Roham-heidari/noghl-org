from django.db import models
from django.conf import settings
from django.urls import reverse
from django.utils import timezone
from shop.models import Product, ProductWeightVariant


class Cart(models.Model):
    """سبد خرید (برای کاربر وارد شده یا نشست مهمان)"""
    user = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.CASCADE,
        related_name='carts', blank=True, null=True,
        verbose_name="کاربر"
    )
    session_key = models.CharField(
        max_length=40, blank=True, null=True,
        verbose_name="کلید نشست (مهمان)"
    )
    created_at = models.DateTimeField(auto_now_add=True, verbose_name="تاریخ ایجاد")
    updated_at = models.DateTimeField(auto_now=True, verbose_name="تاریخ به‌روزرسانی")

    class Meta:
        verbose_name = "سبد خرید"
        verbose_name_plural = "سبدهای خرید"

    def __str__(self):
        if self.user:
            return f'سبد خرید {self.user.get_full_name()}'
        return f'سبد خرید مهمان ({self.session_key})'

    @property
    def item_count(self):
        return sum(item.quantity for item in self.items.all())

    @property
    def subtotal(self):
        return sum(item.line_total for item in self.items.all())


class CartItem(models.Model):
    cart = models.ForeignKey(
        Cart, on_delete=models.CASCADE,
        related_name='items', verbose_name="سبد خرید"
    )
    product = models.ForeignKey(
        Product, on_delete=models.CASCADE,
        verbose_name="محصول"
    )
    weight_variant = models.ForeignKey(
        ProductWeightVariant, on_delete=models.SET_NULL,
        blank=True, null=True, verbose_name="گزینه وزن"
    )
    weight_price = models.PositiveIntegerField(
        blank=True, null=True, verbose_name="قیمت وزن در زمان افزودن به سبد"
    )
    quantity = models.PositiveIntegerField(default=1, verbose_name="تعداد")

    class Meta:
        verbose_name = "اقلام سبد خرید"
        verbose_name_plural = "اقلام سبد خرید"
        unique_together = ('cart', 'product', 'weight_variant')

    def __str__(self):
        label = self.product.title
        if self.weight_variant:
            label += f' ({self.weight_variant.weight_grams}g)'
        return f'{self.quantity} × {label}'

    @property
    def unit_price(self):
        """قیمت واحد: قیمت وزن elect شده اگر باشد، elseif قیمت محصول"""
        if self.weight_price is not None:
            return self.weight_price
        return self.product.unit_price

    @property
    def line_total(self):
        return self.unit_price * self.quantity


class Order(models.Model):
    STATUS_CHOICES = [
        ('pending_payment', 'در انتظار پرداخت'),
        ('paid', 'پرداخت شده'),
        ('preparing', 'در حال آماده‌سازی'),
        ('shipped', 'ارسال شده'),
        ('delivered', 'تحویل داده شده'),
        ('cancelled', 'لغو شده'),
    ]
    PAYMENT_CHOICES = [
        ('online', 'پرداخت آنلاین'),
        ('cod', 'پرداخت عند تحویل') ,
    ]
    PAYMENT_STATUS_CHOICES = [
        ('pending', 'در انتظار'),
        ('success', 'موفق'),
        ('failed', 'ناموفق'),
        ('canceled', 'لغو شده'),
    ]

    user = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.SET_NULL,
        related_name='orders', blank=True, null=True,
        verbose_name="کاربر"
    )
    session_key = models.CharField(
        max_length=40, blank=True, null=True,
        verbose_name="کلید نشست"
    )
    order_number = models.CharField(max_length=24, unique=True, verbose_name="شماره سفارش")

    first_name = models.CharField(max_length=100, verbose_name="نام")
    last_name = models.CharField(max_length=100, verbose_name="نام خانوادگی")
    email = models.EmailField(verbose_name="ایمیل")
    phone = models.CharField(max_length=20, verbose_name="شماره تماس")
    address = models.TextField(verbose_name="آدرس ارسال")
    city = models.CharField(max_length=100, blank=True, verbose_name="شهر")
    postal_code = models.CharField(max_length=20, blank=True, verbose_name="کد پستی")

    payment_method = models.CharField(
        max_length=20, choices=PAYMENT_CHOICES, default='online',
        verbose_name="روش پرداخت"
    )
    subtotal = models.PositiveIntegerField(verbose_name="مبلغ موقت")
    shipping_cost = models.PositiveIntegerField(default=0, verbose_name="هزینه ارسال")
    discount_amount = models.PositiveIntegerField(default=0, verbose_name="مبلغ تخفیف")
    total_amount = models.PositiveIntegerField(verbose_name="مبلغ نهایی")

    status = models.CharField(
        max_length=20, choices=STATUS_CHOICES, default='pending_payment',
        verbose_name="وضعیت سفارش"
    )
    payment_status = models.CharField(
        max_length=20, choices=PAYMENT_STATUS_CHOICES, default='pending',
        verbose_name="وضعیت پرداخت"
    )
    tracking_code = models.CharField(max_length=64, blank=True, verbose_name="کد پیگیری")

    created_at = models.DateTimeField(auto_now_add=True, verbose_name="تاریخ ثبت")
    updated_at = models.DateTimeField(auto_now=True, verbose_name="تاریخ به‌روزرسانی")

    class Meta:
        verbose_name = "سفارش"
        verbose_name_plural = "سفارشات"
        ordering = ['-created_at']

    def __str__(self):
        return self.order_number

    def get_absolute_url(self):
        return reverse('orders:order_detail', kwargs={'order_id': self.id})

    @property
    def status_label(self):
        return dict(self.STATUS_CHOICES).get(self.status, self.status)

    COD_STATUS_FLOW = [
        ('preparing', 'در حال آماده‌سازی'),
        ('shipped', 'ارسال شده'),
        ('delivered', 'دریافت شده'),
        ('paid', 'پرداخت شده'),
    ]

    @property
    def is_cod(self):
        return self.payment_method == 'cod'

    @property
    def status_flow(self):
        if self.is_cod:
            return self.COD_STATUS_FLOW
        return [choice for choice in self.STATUS_CHOICES if choice[0] != 'cancelled']

    @property
    def status_flow_codes(self):
        return [code for code, _ in self.status_flow]

    def next_status(self):
        codes = self.status_flow_codes
        try:
            current_index = codes.index(self.status)
        except ValueError:
            return None
        if current_index + 1 < len(codes):
            return codes[current_index + 1]
        return None


class OrderItem(models.Model):
    order = models.ForeignKey(
        Order, on_delete=models.CASCADE,
        related_name='items', verbose_name="سفارش"
    )
    product = models.ForeignKey(
        Product, on_delete=models.PROTECT,
        verbose_name="محصول"
    )
    weight_variant = models.ForeignKey(
        ProductWeightVariant, on_delete=models.SET_NULL,
        blank=True, null=True, verbose_name="گزینه وزن"
    )
    product_title = models.CharField(max_length=150, verbose_name="عنوان محصول")
    weight_price = models.PositiveIntegerField(
        blank=True, null=True, verbose_name="قیمت وزن در زمان سفارش"
    )
    quantity = models.PositiveIntegerField(default=1, verbose_name="تعداد")
    price = models.PositiveIntegerField(verbose_name="قیمت واحد در زمان سفارش")
    status = models.CharField(
        max_length=20,
        choices=[
            ('active', 'فعال'),
            ('returned', 'مرجوعی شده'),
            ('cancelled', 'لغو شده'),
        ],
        default='active', verbose_name="وضعیت محصول"
    )

    class Meta:
        verbose_name = "غלב سفارش"
        verbose_name_plural = "اقلام سفارش"

    def __str__(self):
        label = self.product_title
        if self.weight_variant:
            label += f' ({self.weight_variant.weight_grams}g)'
        return f'{self.quantity} × {label}'

    @property
    def unit_price(self):
        if self.weight_price is not None:
            return self.weight_price
        return self.price

    @property
    def line_total(self):
        return self.unit_price * self.quantity


class ShippingAddress(models.Model):
    user = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.CASCADE,
        related_name='addresses', verbose_name="کاربر"
    )
    title = models.CharField(max_length=100, verbose_name="عنوان آدرس")
    recipient = models.CharField(max_length=100, verbose_name="دریافت کننده")
    phone = models.CharField(max_length=20, verbose_name="تلفن")
    address = models.TextField(verbose_name="آدرس کامل")
    city = models.CharField(max_length=100, blank=True, verbose_name="شهر")
    postal_code = models.CharField(max_length=20, blank=True, verbose_name="کد پستی")
    is_default = models.BooleanField(default=False, verbose_name="پیش‌فرض")
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        verbose_name = "آدرس ارسال"
        verbose_name_plural = "آدرس‌های ارسال"
        ordering = ['-is_default', '-created_at']

    def __str__(self):
        return self.title


class Payment(models.Model):
    order = models.OneToOneField(
        Order, on_delete=models.CASCADE,
        related_name='payment', verbose_name="سفارش"
    )
    amount = models.PositiveIntegerField(verbose_name="مبلغ")
    authority = models.CharField(max_length=100, blank=True, verbose_name="کد مرجع")
    ref_id = models.CharField(max_length=100, blank=True, verbose_name="کد تراکنش")
    status = models.CharField(max_length=30, default='pending', verbose_name="وضعیت")
    gateway_response = models.TextField(blank=True, verbose_name="پاسخ درگاه")
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        verbose_name = "پرداخت"
        verbose_name_plural = "پرداخت‌ها"

    def __str__(self):
        return f'پرداخت سفارش {self.order.order_number}'


class Discount(models.Model):
    """کد تخفیف"""
    code = models.CharField(max_length=32, unique=True, verbose_name="کد تخفیف")
    discount_percent = models.PositiveSmallIntegerField(verbose_name="درصد تخفیف")
    max_uses = models.PositiveIntegerField(default=1, verbose_name="حداکثر استفاده")
    used_count = models.PositiveIntegerField(default=0, verbose_name="تعداد استفاده")
    is_active = models.BooleanField(default=True, verbose_name="فعال")
    expires_at = models.DateTimeField(blank=True, null=True, verbose_name="تاریخ انقضا")
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        verbose_name = "کد تخفیف"
        verbose_name_plural = "کدهای تخفیف"

    def __str__(self):
        return self.code

    def is_valid(self):
        if not self.is_active:
            return False
        if self.used_count >= self.max_uses:
            return False
        if self.expires_at and timezone.now() > self.expires_at:
            return False
        return True


class ContactMessage(models.Model):
    name = models.CharField(max_length=100, verbose_name="نام")
    email = models.EmailField(verbose_name="ایمیل")
    phone = models.CharField(max_length=20, blank=True, verbose_name="تلفن")
    subject = models.CharField(max_length=150, verbose_name="موضوع")
    message = models.TextField(verbose_name="پیام")
    is_read = models.BooleanField(default=False, verbose_name="خوانده شده")
    created_at = models.DateTimeField(auto_now_add=True, verbose_name="تاریخ ارسال")

    class Meta:
        verbose_name = "پیام تماس"
        verbose_name_plural = "پیام‌های تماس"
        ordering = ['-created_at']

    def __str__(self):
        return f'{self.name} - {self.subject}'

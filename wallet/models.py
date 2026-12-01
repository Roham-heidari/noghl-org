import uuid
from django.db import models
from django.conf import settings
from django.utils import timezone
from django.urls import reverse
from orders.models import Order, OrderItem


class Wallet(models.Model):
    """دیجیتال کیف پول مشتری — موجودی به تومان (عدد صحیح، بدون نقطه شناور)"""
    user = models.OneToOneField(
        settings.AUTH_USER_MODEL, on_delete=models.CASCADE,
        related_name='wallet', verbose_name="کاربر"
    )
    balance = models.PositiveIntegerField(default=0, verbose_name="موجودی (تومان)")
    currency = models.CharField(max_length=10, default='IRT', verbose_name="واحد پولی")
    updated_at = models.DateTimeField(auto_now=True, verbose_name="آخرین به‌روزرسانی")

    class Meta:
        verbose_name = "کیف پول"
        verbose_name_plural = "کیف پول‌ها"

    def __str__(self):
        return f'کیف پول {self.user.get_full_name()} — {self.balance:,} تومان'


class WalletTransaction(models.Model):
    """سوابق تراکنش‌های کیف پول (تغییرات موجودی — tidak قابل حذف/ترجیحاً append-only)"""
    TYPE_CHOICES = [
        ('refund_cancellation', 'بردار از لغو سفارش'),
        ('refund_return', 'بردار از مرجوعی محصول'),
        ('wallet_charge', 'شارژ کیف پول'),
        ('wallet_payment', 'پرداخت از کیف پول'),
        ('adjustment', 'تنظیم دستی موجودی'),
    ]
    STATUS_CHOICES = [
        ('pending', 'در انتظار'),
        ('completed', 'تکمیل شده'),
        ('failed', 'ناموفق'),
    ]

    wallet = models.ForeignKey(
        Wallet, on_delete=models.PROTECT,
        related_name='transactions', verbose_name="کیف پول"
    )
    type = models.CharField(max_length=30, choices=TYPE_CHOICES, verbose_name="نوع تراکنش")
    status = models.CharField(
        max_length=20, choices=STATUS_CHOICES, default='completed',
        verbose_name="وضعیت تراکنش"
    )
    amount = models.PositiveIntegerField(verbose_name="مبلغ (تومان)")
    balance_before = models.PositiveIntegerField(default=0, verbose_name="موجودی قبل از تراکنش")
    balance_after = models.PositiveIntegerField(verbose_name="موجودی پس از تراکنش")
    description = models.CharField(max_length=255, verbose_name="توضیحات")
    reference = models.UUIDField(
        default=uuid.uuid4, unique=True, editable=False,
        verbose_name="شناسه یکتا تراکنش"
    )
    related_order = models.ForeignKey(
        Order, on_delete=models.SET_NULL, blank=True, null=True,
        related_name='wallet_transactions', verbose_name="سفارش مرتبط"
    )
    related_return_request = models.ForeignKey(
        'ReturnRequest', on_delete=models.SET_NULL, blank=True, null=True,
        related_name='wallet_transactions', verbose_name="درخواست مرجوعی مرتبط"
    )
    created_at = models.DateTimeField(auto_now_add=True, verbose_name="تاریخ")

    class Meta:
        verbose_name = "تراکنش کیف پول"
        verbose_name_plural = "تراکنش‌های کیف پول"
        ordering = ['-created_at']
        indexes = [
            models.Index(fields=['wallet', '-created_at']),
            models.Index(fields=['reference']),
        ]

    def __str__(self):
        return f'{self.get_type_display()} — {self.amount:,} تومان'


class RefundPolicy(models.Model):
    """سیاست‌های استرداد قابل تنظیم توسط مدیر (تومان، درصد)"""
    name = models.CharField(max_length=100, default='سیاست پیش‌فرض', verbose_name="نام سیاست")
    is_active = models.BooleanField(default=True, verbose_name="فعال")
    version = models.PositiveIntegerField(default=1, verbose_name="نسخه")

    processing_cancellation_percent = models.PositiveSmallIntegerField(
        default=90, verbose_name="درصد استرداد لغو در حالت پردازش"
    )
    shipped_cancellation_percent = models.PositiveSmallIntegerField(
        default=50, verbose_name="درصد استرداد لغو در حالت ارسال شده"
    )
    approved_return_percent = models.PositiveSmallIntegerField(
        default=50, verbose_name="درصد استرداد مرجوعی تایید شده"
    )

    shipping_fees_refundable = models.BooleanField(
        default=False, verbose_name="هزینه ارسال قابل استرداد"
    )
    discounts_affect_refund = models.BooleanField(
        default=True, verbose_name="تخفیف‌ها و کوponها در محاسبه استرداد تأثیر دارند"
    )

    created_at = models.DateTimeField(auto_now_add=True, verbose_name="تاریخ ایجاد")
    updated_at = models.DateTimeField(auto_now=True, verbose_name="آخرین به‌روزرسانی")
    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.SET_NULL,
        blank=True, null=True, related_name='created_refund_policies',
        verbose_name="ایجادکننده"
    )

    class Meta:
        verbose_name = "سیاست استرداد"
        verbose_name_plural = "سیاست‌های استرداد"
        ordering = ['-version']

    def __str__(self):
        return f'{self.name} (v{self.version})'

    @classmethod
    def get_active(cls):
        policy = cls.objects.filter(is_active=True).order_by('-version').first()
        if policy is None:
            policy = cls.objects.create(name='سیاست پیش‌فرض', version=1)
        return policy


class RefundPolicyChangeLog(models.Model):
    """تاریخچه تغییرات سیاست استرداد (append-only)"""
    policy = models.ForeignKey(
        RefundPolicy, on_delete=models.PROTECT,
        related_name='change_logs', verbose_name="سیاست استرداد"
    )
    changed_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.SET_NULL,
        blank=True, null=True, verbose_name="تغییراتی"
    )
    field_name = models.CharField(max_length=100, verbose_name="پیلد تغییر یافته")
    old_value = models.CharField(max_length=255, blank=True, verbose_name="مقدار قبلی")
    new_value = models.CharField(max_length=255, blank=True, verbose_name="مقدار جدید")
    changed_at = models.DateTimeField(auto_now_add=True, verbose_name="تاریخ تغییر")

    class Meta:
        verbose_name = "تغییر سیاست استرداد"
        verbose_name_plural = "تاریخچه تغییرات سیاست استرداد"
        ordering = ['-changed_at']

    def __str__(self):
        return f'{self.policy} — {self.field_name}'


class RefundTransaction(models.Model):
    """تراکنش استرداد مستقل — چرخه حیات: Pending → Processing → Completed/Failed/Reversed"""
    STATUS_CHOICES = [
        ('pending', 'در انتظار'),
        ('processing', 'در حال پردازش'),
        ('completed', 'تکمیل شده'),
        ('failed', 'ناموفق'),
        ('reversed', 'بازگشتی'),
    ]

    TYPE_CHOICES = [
        ('cancellation', 'استرداد لغو سفارش'),
        ('return', 'استرداد مرجوعی محصول'),
    ]

    idempotency_key = models.UUIDField(
        default=uuid.uuid4, unique=True, editable=False,
        verbose_name="شناسهράی تکرارپذیر (idempotency)"
    )
    status = models.CharField(
        max_length=20, choices=STATUS_CHOICES, default='pending',
        verbose_name="وضعیت استرداد"
    )
    type = models.CharField(max_length=20, choices=TYPE_CHOICES, verbose_name="نوع استرداد")
    original_amount = models.PositiveIntegerField(verbose_name="مبلغ اصلی (تومان)")
    refunded_amount = models.PositiveIntegerField(verbose_name="مبلغ استرداده (تومان)")
    reason = models.CharField(max_length=255, verbose_name="دلیل استرداد")
    related_order = models.ForeignKey(
        Order, on_delete=models.PROTECT,
        blank=True, null=True, related_name='refund_transactions',
        verbose_name="سفارش مرتبط"
    )
    related_order_item = models.ForeignKey(
        OrderItem, on_delete=models.PROTECT,
        blank=True, null=True, related_name='refund_transactions',
        verbose_name="مورد سفارش مرتبط"
    )
    related_return_request = models.ForeignKey(
        'ReturnRequest', on_delete=models.SET_NULL,
        blank=True, null=True, related_name='refund_transactions',
        verbose_name="درخواست مرجوعی مرتبط"
    )
    policy_version = models.PositiveIntegerField(verbose_name="نسخه سیاست استفاده‌شده")
    wallet_transaction = models.ForeignKey(
        WalletTransaction, on_delete=models.SET_NULL,
        blank=True, null=True, related_name='refund_transaction',
        verbose_name="تراکنش کیف پول مرتبط"
    )
    initiated_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.SET_NULL,
        blank=True, null=True, related_name='initiated_refunds',
        verbose_name="شروعکننده"
    )
    completed_at = models.DateTimeField(blank=True, null=True, verbose_name="تاریخ تکمیل")
    failure_reason = models.TextField(blank=True, verbose_name="دلیل شکست")
    created_at = models.DateTimeField(auto_now_add=True, verbose_name="تاریخ ایجاد")
    updated_at = models.DateTimeField(auto_now=True, verbose_name="آخرین به‌روزرسانی")

    class Meta:
        verbose_name = "تراکنش استرداد"
        verbose_name_plural = "تراکنش‌های استرداد"
        ordering = ['-created_at']
        indexes = [
            models.Index(fields=['idempotency_key']),
            models.Index(fields=['status', '-created_at']),
            models.Index(fields=['related_order']),
            models.Index(fields=['related_order_item']),
        ]

    @property
    def is_final(self):
        return self.status in ('completed', 'failed', 'reversed')

    def __str__(self):
        return f'استرداد {self.idempotency_key} — {self.get_status_display()}'


class OrderCancellation(models.Model):
    """ثبت لغو سفارش توسط مشتری یا 감독"""
    STATUS_CHOICES = [
        ('pending', 'در انتظار تایید مدیر'),
        ('completed', 'تکمیل شده'),
        ('rejected', 'رد شده'),
    ]

    order = models.OneToOneField(
        Order, on_delete=models.PROTECT,
        related_name='cancellation', verbose_name="سفارش"
    )
    customer = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.PROTECT,
        related_name='order_cancellations', verbose_name="مشتری"
    )
    refund_percentage = models.PositiveSmallIntegerField(verbose_name="درصد استرداد")
    eligible_amount = models.PositiveIntegerField(verbose_name="مبلغ قابل استرداد (تومان)")
    refund_amount = models.PositiveIntegerField(verbose_name="مبلغ استرداده (تومان)")
    status = models.CharField(
        max_length=20, choices=STATUS_CHOICES, default='pending',
        verbose_name="وضعیت لغو"
    )
    reason = models.TextField(blank=True, verbose_name="دلیل مشتری")
    processed_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.SET_NULL,
        blank=True, null=True, related_name='processed_cancellations',
        verbose_name="پردازش‌شده توسط"
    )
    processed_at = models.DateTimeField(blank=True, null=True, verbose_name="تاریخ پردازش")
    refund_transaction = models.ForeignKey(
        RefundTransaction, on_delete=models.SET_NULL,
        blank=True, null=True, related_name='cancellation',
        verbose_name="تراکنش استردادی"
    )
    created_at = models.DateTimeField(auto_now_add=True, verbose_name="تاریخ درخواست")

    class Meta:
        verbose_name = "لغو سفارش"
        verbose_name_plural = "لغوهای سفارش"
        ordering = ['-created_at']
        indexes = [
            models.Index(fields=['status', '-created_at']),
            models.Index(fields=['customer', '-created_at']),
        ]

    def __str__(self):
        return f'لغو {self.order.order_number} — {self.refund_amount:,} تومان'


class ReturnRequest(models.Model):
    """درخواست مرجوعی محصول توسط مشتری"""
    STATUS_CHOICES = [
        ('pending_review', 'در انتظار بررسی'),
        ('approved', 'تایید شده'),
        ('rejected', 'رد شده'),
        ('pickup_scheduled', 'زمان‌بندی دریافت'),
        ('courier_assigned', 'کورییه تخصیص یافته'),
        ('pickup_in_progress', 'در حال دریافت'),
        ('picked_up', 'دریافت شده توسط کورییه'),
        ('pickup_failed', 'دریافت ناموفق'),
        ('rescheduled', 'باز برنامه‌ریزی شده'),
        ('received', 'دریافت شده در انبار'),
        ('under_inspection', 'تحت بازبینی نهایی'),
        ('refunded', 'استرداده شد'),
    ]

    REASON_CHOICES = [
        ('defective', 'محصول معیوب یا خراب است'),
        ('damaged', 'محصول هنگام حمل و نقل آسیب دیده است'),
        ('not_as_described', 'محصول با توضیحات و عکس سایت مطابقت ندارد'),
        ('wrong_product', 'محصولی متفاوت با سفارش ثبت شده تحویل داده شد'),
        ('incomplete', 'محصول ناقص است یا قسمتی از آن ارسال نشده است'),
        ('other', 'سایر دلایل مرجوعی'),
    ]

    customer = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.PROTECT,
        related_name='return_requests', verbose_name="مشتری"
    )
    order = models.ForeignKey(
        Order, on_delete=models.PROTECT,
        related_name='return_requests', verbose_name="سفارش"
    )
    order_item = models.ForeignKey(
        OrderItem, on_delete=models.PROTECT,
        related_name='return_requests', verbose_name="مورد سفارش"
    )
    reason = models.CharField(max_length=30, choices=REASON_CHOICES, verbose_name="دلیل مرجوعی")
    description = models.TextField(verbose_name="توضیحات مشتری")
    pickup_address = models.TextField(verbose_name="آدرس دریافت")
    pickup_phone = models.CharField(max_length=20, verbose_name="تلفن تماس")
    status = models.CharField(
        max_length=30, choices=STATUS_CHOICES, default='pending_review',
        verbose_name="وضعیت درخواست"
    )
    admin_note = models.TextField(blank=True, verbose_name="یادداشت داخلی مدیر")
    customer_message = models.TextField(
        blank=True, verbose_name="پیام مدیر به مشتری (قابل نمایش)"
    )
    rejection_reason = models.TextField(blank=True, verbose_name="دلیل رد")
    refund_amount = models.PositiveIntegerField(default=0, verbose_name="مبلغ استرداده (تومان)")
    wallet_transaction = models.ForeignKey(
        WalletTransaction, on_delete=models.SET_NULL,
        blank=True, null=True, related_name='return_request',
        verbose_name="تراکنش استردادی"
    )
    reviewed_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.SET_NULL,
        blank=True, null=True, related_name='reviewed_returns',
        verbose_name="بررسیکار"
    )
    reviewed_at = models.DateTimeField(blank=True, null=True, verbose_name="تاریخ بررسی")
    inspected_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.SET_NULL,
        blank=True, null=True, related_name='inspected_returns',
        verbose_name="بازرسی‌کنندہ"
    )
    inspected_at = models.DateTimeField(blank=True, null=True, verbose_name="تاریخ بازبینی نهایی")
    created_at = models.DateTimeField(auto_now_add=True, verbose_name="تاریخ درخواست")
    updated_at = models.DateTimeField(auto_now=True, verbose_name="آخرین به‌روزرسانی")

    class Meta:
        verbose_name = "درخواست مرجوعی"
        verbose_name_plural = "درخواست‌های مرجوعی"
        ordering = ['-created_at']
        indexes = [
            models.Index(fields=['customer', '-created_at']),
            models.Index(fields=['order', 'order_item']),
            models.Index(fields=['status', '-created_at']),
        ]
        constraints = [
            models.UniqueConstraint(
                fields=['order_item'],
                name='one_active_return_per_order_item',
                condition=models.Q(status__in=[
                    'pending_review', 'approved', 'pickup_scheduled',
                    'courier_assigned', 'pickup_in_progress', 'picked_up',
                    'pickup_failed', 'rescheduled', 'received', 'under_inspection',
                ]),
            ),
        ]

    @property
    def status_label(self):
        return dict(self.STATUS_CHOICES).get(self.status, self.status)

    @property
    def reason_label(self):
        return dict(self.REASON_CHOICES).get(self.reason, self.reason)

    def __str__(self):
        return f'مرجوعی #{self.id} — {self.order.order_number} — {self.get_status_display()}'


class ReturnRequestImage(models.Model):
    return_request = models.ForeignKey(
        ReturnRequest, on_delete=models.CASCADE,
        related_name='images', verbose_name="درخواست مرجوعی"
    )
    image = models.ImageField(upload_to='returns/', verbose_name="تصویر")
    uploaded_at = models.DateTimeField(auto_now_add=True, verbose_name="تاریخ آپلود")

    class Meta:
        verbose_name = "تصویر مرجوعی"
        verbose_name_plural = "تصاویر مرجوعی"
        ordering = ['-uploaded_at']

    def __str__(self):
        return f'تصویر مرجوعی #{self.return_request.id}'


class ReturnStatusHistory(models.Model):
    return_request = models.ForeignKey(
        ReturnRequest, on_delete=models.CASCADE,
        related_name='status_history', verbose_name="درخواست مرجوعی"
    )
    from_status = models.CharField(max_length=30, blank=True, verbose_name="وضعیت قبلی")
    to_status = models.CharField(max_length=30, verbose_name="وضعیت جدید")
    changed_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.SET_NULL,
        blank=True, null=True, verbose_name="تغییراتی"
    )
    note = models.TextField(blank=True, verbose_name="یادداشت")
    created_at = models.DateTimeField(auto_now_add=True, verbose_name="تاریخ")

    class Meta:
        verbose_name = "تغییر وضعیت مرجوعی"
        verbose_name_plural = "سابقه تغییر وضعیت مرجوعی"
        ordering = ['-created_at']

    def __str__(self):
        return f'{self.return_request.id}: {self.from_status} → {self.to_status}'


class ReturnPickup(models.Model):
    """برنامه‌ریزی دریافت محصول توسط کورییه (داخلی)"""
    STATUS_CHOICES = [
        ('not_scheduled', 'برنامه‌ریزی نشده'),
        ('scheduled', 'برنامه‌ریزی شده'),
        ('courier_assigned', 'کورییه 임명 شده'),
        ('pickup_in_progress', 'در حال دریافت'),
        ('picked_up', 'دریافت شده'),
        ('pickup_failed', 'دریافت ناموفق'),
        ('rescheduled', 'باز برنامه‌ریزی شده'),
        ('delivered_to_warehouse', 'تحویل داده شده به انبار'),
    ]

    return_request = models.OneToOneField(
        ReturnRequest, on_delete=models.PROTECT,
        related_name='pickup', verbose_name="درخواست مرجوعی"
    )
    courier_name = models.CharField(max_length=100, blank=True, verbose_name="نام کورییه")
    courier_phone = models.CharField(max_length=20, blank=True, verbose_name="تلفن کورییه")
    pickup_date = models.DateField(blank=True, null=True, verbose_name="تاریخ دریافت")
    pickup_time = models.CharField(max_length=50, blank=True, verbose_name="ساعت مورد نظر")
    address = models.TextField(verbose_name="آدرس دریافت")
    phone = models.CharField(max_length=20, verbose_name="تلفن تماس")
    status = models.CharField(
        max_length=30, choices=STATUS_CHOICES, default='not_scheduled',
        verbose_name="وضعیت دریافت"
    )
    failed_reason = models.TextField(blank=True, verbose_name="دلیل شکست دریافت")
    instructions = models.TextField(blank=True, verbose_name="دستورالعمل‌های دریافت")
    internal_notes = models.TextField(blank=True, verbose_name="یادداشت داخلی")
    created_at = models.DateTimeField(auto_now_add=True, verbose_name="تاریخ ایجاد")
    updated_at = models.DateTimeField(auto_now=True, verbose_name="آخرین به‌روزرسانی")

    class Meta:
        verbose_name = "دریافت مرجوعی"
        verbose_name_plural = "دریافت‌های مرجوعی"
        ordering = ['-created_at']

    def __str__(self):
        return f'دریافت مرجوعی #{self.return_request.id}'


class ReturnPickupAttempt(models.Model):
    """تاریخچه تلاش‌های دریافت (pickup history)"""
    pickup = models.ForeignKey(
        ReturnPickup, on_delete=models.CASCADE,
        related_name='attempts', verbose_name="دریافت"
    )
    attempt_number = models.PositiveIntegerField(verbose_name="شماره تلاش")
    status = models.CharField(max_length=30, verbose_name="وضعیت تلاش")
    reason = models.TextField(blank=True, verbose_name="دلیل")
    notes = models.TextField(blank=True, verbose_name="یادداشت")
    created_at = models.DateTimeField(auto_now_add=True, verbose_name="تاریخ")

    class Meta:
        verbose_name = "تلاش دریافت"
        verbose_name_plural = "تلاش‌های دریافت"
        ordering = ['-created_at']
        unique_together = [('pickup', 'attempt_number')]

    def __str__(self):
        return f'تلاش #{self.attempt_number} برای دریافت #{self.pickup.id}'


class ReturnInspection(models.Model):
    """بازبینی نهایی محصول مرجوعی در انبار"""
    RESULT_CHOICES = [
        ('approved', 'تایید شده'),
        ('rejected', 'رد شده'),
    ]

    return_request = models.OneToOneField(
        ReturnRequest, on_delete=models.PROTECT,
        related_name='inspection', verbose_name="درخواست مرجوعی"
    )
    inspector = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.PROTECT,
        related_name='inspections', verbose_name="بازرسی‌کنندہ"
    )
    result = models.CharField(max_length=20, choices=RESULT_CHOICES, verbose_name="نتیجه بازبینی")
    notes = models.TextField(verbose_name="یادداشت بازبینی")
    inspection_date = models.DateTimeField(auto_now_add=True, verbose_name="تاریخ بازبینی")

    class Meta:
        verbose_name = "بازبینی مرجوعی"
        verbose_name_plural = "بازبینی‌های مرجوعی"
        ordering = ['-inspection_date']

    def __str__(self):
        return f'بازبینی مرجوعی #{self.return_request.id} — {self.get_result_display()}'


class InspectionImage(models.Model):
    inspection = models.ForeignKey(
        ReturnInspection, on_delete=models.CASCADE,
        related_name='images', verbose_name="بازبینی"
    )
    image = models.ImageField(upload_to='returns/inspections/', verbose_name="تصویر")
    uploaded_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        verbose_name = "تصویر بازبینی"
        verbose_name_plural = "تصاویر بازبینی"


class ReturnedProduct(models.Model):
    """محصولات مرجوعی که بازبینی نهایی شده‌اند"""
    CONDITION_CHOICES = [
        ('awaiting_inspection', 'در انتظار بازبینی'),
        ('resalable', 'قابل فروش دوباره'),
        ('damaged', 'آسیب دیده'),
        ('defective', 'معیوب'),
        ('rejected_return', 'مرجوعی رد شده'),
        ('under_repair', 'در حال تعمیر'),
        ('disposed', 'پردازش شده / از بین رفته'),
    ]

    return_request = models.OneToOneField(
        ReturnRequest, on_delete=models.PROTECT,
        related_name='returned_product', verbose_name="درخواست مرجوعی"
    )
    product = models.ForeignKey(
        'shop.Product', on_delete=models.PROTECT,
        blank=True, null=True, related_name='returned_products',
        verbose_name="محصول"
    )
    order = models.ForeignKey(
        Order, on_delete=models.PROTECT,
        related_name='returned_products', verbose_name="سفارش"
    )
    customer = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.PROTECT,
        related_name='returned_products', verbose_name="مشتری"
    )
    product_title = models.CharField(max_length=150, verbose_name="عنوان محصول")
    product_weight = models.CharField(max_length=50, blank=True, verbose_name="وزن")
    quantity = models.PositiveIntegerField(default=1, verbose_name="تعداد")
    refund_amount = models.PositiveIntegerField(verbose_name="مبلغ استرداده (تومان)")
    refund_date = models.DateTimeField(auto_now_add=True, verbose_name="تاریخ استرداد")
    condition = models.CharField(
        max_length=30, choices=CONDITION_CHOICES, default='awaiting_inspection',
        verbose_name="حالت فیزیکی محصول"
    )
    resalable = models.BooleanField(default=False, verbose_name="قابل فروش دوباره")
    restocked = models.BooleanField(default=False, verbose_name="بازگشت به انبار قابل فروش")
    restocked_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.SET_NULL,
        blank=True, null=True, related_name='restocked_returns',
        verbose_name="بازسازی توسط"
    )
    restocked_at = models.DateTimeField(blank=True, null=True, verbose_name="تاریخ بازگشت به انبار")
    responsible_manager = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.SET_NULL,
        blank=True, null=True, related_name='managed_returns',
        verbose_name="مدیر مسئول"
    )
    condition_notes = models.TextField(blank=True, verbose_name="توضیحات حالت محصول")

    class Meta:
        verbose_name = "محصول مرجوعی"
        verbose_name_plural = "محصولات مرجوعی"
        ordering = ['-refund_date']
        indexes = [
            models.Index(fields=['customer', '-refund_date']),
            models.Index(fields=['condition']),
            models.Index(fields=['resalable']),
        ]

    def __str__(self):
        return f'مرجوعی نهایی: {self.product_title}'


class InventoryMovement(models.Model):
    """تاریخچه perubahan موجودی انبار (append-only)"""
    MOVEMENT_TYPE_CHOICES = [
        ('in', 'افزایش موجودی'),
        ('out', 'کاهش موجودی'),
        ('adjustment', 'تنظیم'),
    ]

    product = models.ForeignKey(
        'shop.Product', on_delete=models.PROTECT,
        related_name='inventory_movements', verbose_name="محصول"
    )
    movement_type = models.CharField(
        max_length=20, choices=MOVEMENT_TYPE_CHOICES, verbose_name="نوع حرکت انبار"
    )
    quantity = models.PositiveIntegerField(verbose_name="تعداد")
    stock_before = models.PositiveIntegerField(verbose_name="موجودی قبل")
    stock_after = models.PositiveIntegerField(verbose_name="موجودی بعد")
    reason = models.CharField(max_length=255, verbose_name="دلیل")
    related_return_request = models.ForeignKey(
        ReturnRequest, on_delete=models.SET_NULL,
        blank=True, null=True, related_name='inventory_movements',
        verbose_name="درخواست مرجوعی مرتبط"
    )
    related_returned_product = models.ForeignKey(
        ReturnedProduct, on_delete=models.SET_NULL,
        blank=True, null=True, related_name='inventory_movements',
        verbose_name="محصول مرجوعی مرتبط"
    )
    user = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.SET_NULL,
        blank=True, null=True, verbose_name="کاربر"
    )
    created_at = models.DateTimeField(auto_now_add=True, verbose_name="تاریخ")

    class Meta:
        verbose_name = "حرکت انبار"
        verbose_name_plural = "تاریخچه حرکات انبار"
        ordering = ['-created_at']
        indexes = [
            models.Index(fields=['product', '-created_at']),
            models.Index(fields=['movement_type']),
        ]

    def __str__(self):
        return f'{self.product.title}: {self.get_movement_type_display()} {self.quantity}'


class FinancialAuditLog(models.Model):
    """ثبت حسابرسی مالی کامل — append-only، حفظییت در برابر تغییرات غیرمجاز"""
    TRANSACTION_TYPE_CHOICES = [
        ('refund_cancellation', 'استرداد لغو سفارش'),
        ('refund_return', 'استرداد مرجوعی محصول'),
        ('wallet_charge', 'شارژ کیف پول'),
        ('wallet_payment', 'پرداخت از کیف پول'),
        ('adjustment', 'تنظیم دستی موجودی'),
    ]

    STATUS_CHOICES = [
        ('pending', 'در انتظار'),
        ('processing', 'در حال پردازش'),
        ('completed', 'تکمیل شده'),
        ('failed', 'ناموفق'),
        ('reversed', 'بازگشتی'),
    ]

    transaction_id = models.UUIDField(
        default=uuid.uuid4, unique=True, editable=False,
        verbose_name="شناسه یکتا تراکنش"
    )
    user = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.PROTECT,
        related_name='financial_audit_logs', verbose_name="کاربر"
    )
    related_order = models.ForeignKey(
        Order, on_delete=models.SET_NULL, blank=True, null=True,
        related_name='financial_audit_logs', verbose_name="سفارش مرتبط"
    )
    related_order_item = models.ForeignKey(
        OrderItem, on_delete=models.SET_NULL, blank=True, null=True,
        related_name='financial_audit_logs', verbose_name="مورد سفارش مرتبط"
    )
    related_refund_request = models.ForeignKey(
        ReturnRequest, on_delete=models.SET_NULL, blank=True, null=True,
        related_name='financial_audit_logs', verbose_name="درخواست مرجوعی مرتبط"
    )
    transaction_type = models.CharField(
        max_length=30, choices=TRANSACTION_TYPE_CHOICES, verbose_name="نوع تراکنش"
    )
    original_amount = models.PositiveIntegerField(verbose_name="مبلغ اصلی (تومان)")
    refunded_amount = models.PositiveIntegerField(default=0, verbose_name="مبلغ استرداده (تومان)")
    previous_balance = models.PositiveIntegerField(verbose_name="موجودی قبلی کیف پول")
    new_balance = models.PositiveIntegerField(verbose_name="موجودی جدید کیف پول")
    reason = models.CharField(max_length=255, verbose_name="دلیل تراکنش")
    initiated_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.SET_NULL,
        blank=True, null=True, related_name='initiated_audit_logs',
        verbose_name="شروعکننده (مدیر/کاربر)"
    )
    status = models.CharField(
        max_length=20, choices=STATUS_CHOICES, default='pending',
        verbose_name="وضعیت تراکنش"
    )
    created_at = models.DateTimeField(auto_now_add=True, verbose_name="تاریخ و زمان")

    class Meta:
        verbose_name = "ثبت حسابرسی مالی"
        verbose_name_plural = "ثبت‌های حسابرسی مالی"
        ordering = ['-created_at']
        indexes = [
            models.Index(fields=['user', '-created_at']),
            models.Index(fields=['transaction_id']),
            models.Index(fields=['status', '-created_at']),
            models.Index(fields=['related_order']),
        ]

    def __str__(self):
        return f'حسابرسی {self.transaction_id} — {self.get_transaction_type_display()}'

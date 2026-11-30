from django.db import models
from django.conf import settings


class SiteSettings(models.Model):
    """تنظیمات سایت (تنظیمات یکتای سایت — مقدار نگه‌داری)"""
    site_title = models.CharField(max_length=200, default='تاتلی دانه', verbose_name="عنوان فروشگاه")
    site_email = models.EmailField(default='info@tatlidane.ir', verbose_name="ایمیل پشتیبانی")
    site_phone = models.CharField(max_length=20, default='۰۲۱-۱۲۳۴۵۶۷۸', verbose_name="تلفن پشتیبانی")
    low_stock_threshold = models.PositiveIntegerField(default=5, verbose_name="آستانه کم موجودی (تعداد)")
    low_stock_alerts = models.BooleanField(default=True, verbose_name="فعال‌سازی هشدارهای کم موجودی")
    updated_at = models.DateTimeField(auto_now=True, verbose_name="آخرین به‌روزرسانی")

    class Meta:
        verbose_name = "تنظیمات سایت"
        verbose_name_plural = "تنظیمات سایت"

    def save(self, *args, **kwargs):
        # یکتاسازی: فقط یک ردیف تنظیمات در جدول وجود داشته باشد
        self.pk = 1
        super().save(*args, **kwargs)

    @classmethod
    def get(cls):
        obj, _ = cls.objects.get_or_create(pk=1)
        return obj

    def __str__(self):
        return 'تنظیمات سایت'


class AuditLog(models.Model):
    """ثبت عملیات برای حسابرسی امنیتی (Audit Log)"""
    user = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.SET_NULL,
        blank=True, null=True, verbose_name="کاربر"
    )
    action = models.CharField(max_length=100, verbose_name="عملیات")
    model_name = models.CharField(max_length=100, blank=True, verbose_name="نام مدل")
    object_id = models.CharField(max_length=100, blank=True, verbose_name="شناسه آبجکت")
    object_repr = models.CharField(max_length=200, blank=True, verbose_name="نمای آبجکت")
    ip_address = models.GenericIPAddressField(blank=True, null=True, verbose_name="آدرس IP")
    user_agent = models.TextField(blank=True, verbose_name="User Agent")
    created_at = models.DateTimeField(auto_now_add=True, verbose_name="تاریخ")

    class Meta:
        verbose_name = "ثبت عملیات"
        verbose_name_plural = "ثبت‌های عملیات (لاگ امنیتی)"
        ordering = ['-created_at']

    def __str__(self):
        return f'{self.user} - {self.action} - {self.created_at}'


class Notification(models.Model):
    """اعلان‌های سیستم برای مدیران و مشتریان"""
    user = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.CASCADE,
        related_name='notifications', verbose_name="کاربر"
    )
    title = models.CharField(max_length=200, verbose_name="عنوان")
    message = models.TextField(verbose_name="پیام")
    is_read = models.BooleanField(default=False, verbose_name="خوانده شده")
    link = models.CharField(max_length=200, blank=True, verbose_name="لینک")
    created_at = models.DateTimeField(auto_now_add=True, verbose_name="تاریخ ایجاد")

    class Meta:
        verbose_name = "اعلان"
        verbose_name_plural = "اعلانات"
        ordering = ['-created_at']

    def __str__(self):
        return self.title

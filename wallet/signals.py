from django.db.models.signals import post_save
from django.dispatch import receiver
from django.conf import settings

from .models import Wallet


@receiver(post_save, sender=settings.AUTH_USER_MODEL)
def create_wallet_for_user(sender, instance, created, raw=False, **kwargs):
    """عند ایجاد کاربر، کیف پول مربوطه را خودکار بسازد."""
    if created and not raw:
        Wallet.objects.get_or_create(user=instance)

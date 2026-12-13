from django.apps import AppConfig


class ShopConfig(AppConfig):
    default_auto_field = 'django.db.models.BigAutoField'
    name = 'shop'

    def ready(self):
        from django.contrib.auth.signals import user_logged_in
        from .favorites import merge_guest_favorites

        user_logged_in.connect(merge_guest_favorites)

from django.contrib import admin
from django.db.models import Q

from .models import User, UserProfile


class UserAdmin(admin.ModelAdmin):
    filter_horizontal = ("groups", "user_permissions")

    def save_model(self, request, obj, form, change):
        return super().save_model(request, obj, form, change)


admin.site.register(User, UserAdmin)


class UserProfileAdmin(admin.ModelAdmin):
    list_display = ('user', 'address')
    search_fields = ('user__email', 'user__first_name', 'user__last_name', 'address')

    def formfield_for_foreignkey(self, db_field, request, **kwargs):
        if db_field.name == 'user':
            # One user = one profile: only offer users who don't already have a
            # profile. When editing an existing profile, keep its own user as a
            # valid choice so the profile can be saved unchanged.
            queryset = User.objects.filter(profile__isnull=True)
            object_id = (request.resolver_match.kwargs.get('object_id')
                         if getattr(request, 'resolver_match', None) else None)
            if object_id:
                try:
                    current = UserProfile.objects.only('user_id').get(pk=object_id)
                    queryset = User.objects.filter(
                        Q(profile__isnull=True) | Q(pk=current.user_id)
                    )
                except UserProfile.DoesNotExist:
                    pass
            kwargs['queryset'] = queryset
        return super().formfield_for_foreignkey(db_field, request, **kwargs)


admin.site.register(UserProfile, UserProfileAdmin)
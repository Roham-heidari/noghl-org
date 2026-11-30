import secrets
import string

from django.core.management.base import BaseCommand
from django.core.validators import validate_email
from django.core.exceptions import ValidationError
from account.models import User


def generate_random_password(length=16):
    """رمز عبور تصادفی و امن تولید می‌کند (بدون ذخیره‌سازی پایدار)"""
    alphabet = string.ascii_letters + string.digits + '!@#$%^&*'
    return ''.join(secrets.choice(alphabet) for _ in range(length))


class Command(BaseCommand):
    help = 'حساب مدیر اولیه را با رمز عبور تصادفی ایجاد می‌کند (بدون رمز در کد)'

    def add_arguments(self, parser):
        parser.add_argument('--email', type=str, help='ایمیل مدیر')
        parser.add_argument('--first-name', type=str, default='مدیر', help='نام مدیر')
        parser.add_argument('--last-name', type=str, default='سیستم', help='نام خانوادگی مدیر')
        parser.add_argument('--phone', type=str, default='09000000000', help='تلفن مدیر')
        parser.add_argument(
            '--force', action='store_true',
            help='即使 مدیر وجود دارد، رمز عبور را بازنشانی می‌کند',
        )

    def handle(self, *args, **options):
        email = options.get('email')
        if not email:
            email = input('ایمیل مدیر را وارد کنید: ').strip()
        if not email:
            self.stderr.write(self.style.ERROR('ایمیل الزامی است.'))
            return

        try:
            validate_email(email)
        except ValidationError:
            self.stderr.write(self.style.ERROR('ایمیل معتبر نیست.'))
            return

        first_name = options.get('first_name') or 'مدیر'
        last_name = options.get('last_name') or 'سیستم'
        phone = options.get('phone') or '09000000000'

        user, created = User.objects.get_or_create(
            email=email,
            defaults={
                'first_name': first_name,
                'last_name': last_name,
                'phone': phone,
                'role': 'manager',
                'is_staff': True,
                'username': email,
                'national_id': '0000000000',
                'birthday': '1980-01-01',
            },
        )

        if created or options.get('force'):
            password = generate_random_password()
            user.set_password(password)
            user.role = 'manager'
            user.is_staff = True
            user.save()
            self.stdout.write(self.style.SUCCESS(
                f'حساب مدیر با موفقیت {"ایجاد" if created else "به‌روزرسانی"} شد.'
            ))
            self.stdout.write(self.style.WARNING(f'ایمیل: {user.email}'))
            self.stdout.write(self.style.WARNING(f'رمز عبور: {password}'))
            self.stdout.write(self.style.WARNING(
                '⚠️ رمز عبور فقط یک بار نمایش داده می‌شود. لطفاً آن را ذخیره کنید.'
            ))
        else:
            self.stdout.write(self.style.WARNING(
                f'مدیر با ایمیل {email} از قبل موجود است. '
                'از --force برای تغییر رمز عبور استفاده کنید.'
            ))

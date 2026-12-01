from django.shortcuts import render, redirect, get_object_or_404
from django.contrib import messages
from django.contrib.auth import authenticate, login, logout
from django.contrib.auth.decorators import login_required
from django.core.exceptions import ObjectDoesNotExist
from django.core.validators import validate_email
from django.core.exceptions import ValidationError
from django.contrib.auth.hashers import check_password
from orders.models import Order, ShippingAddress
from wallet.models import Wallet
from .models import User
import re


def is_strong_password(pw):
    if len(pw) < 8:
        return False
    if not any(c.isdigit() for c in pw):
        return False
    if not any(c.islower() for c in pw):
        return False
    return True


def _get_user_profile(user):
    try:
        return user.profile
    except ObjectDoesNotExist:
        return None


# ---------- Registration ----------
def register_view(request):
    if request.user.is_authenticated:
        return redirect('account:profile')

    if request.method == 'POST':
        first_name = request.POST.get('first_name', '').strip()
        last_name = request.POST.get('last_name', '').strip()
        email = request.POST.get('email', '').strip()
        phone = request.POST.get('phone', '').strip()
        birthday = request.POST.get('birthday', '').strip()
        password1 = request.POST.get('password1', '')
        password2 = request.POST.get('password2', '')

        if not all([first_name, last_name, email, phone, birthday, password1, password2]):
            return render(request, 'register.html', {'error': 'لطفاً تمام فیلدها را پر کنید.'})

        try:
            validate_email(email)
        except ValidationError:
            return render(request, 'register.html', {'error': 'ایمیل معتبر نیست.'})

        if not re.match(r'^09\d{9}$', phone):
            return render(request, 'register.html', {'error': 'شماره موبایل معتبر نیست (مثلاً 09123456789).'})

        if password1 != password2:
            return render(request, 'register.html', {'error': 'دو رمز عبور یکسان نیستند.'})

        if not is_strong_password(password1):
            return render(request, 'register.html', {
                'error': 'رمز عبور باید حداقل ۸ کاراکتر، یک عدد و یک حرف کوچک داشته باشد.'
            })

        if User.objects.filter(email=email).exists():
            return render(request, 'register.html', {'error': 'این ایمیل قبلاً ثبت شده است.'})
        if User.objects.filter(phone=phone).exists():
            return render(request, 'register.html', {'error': 'این شماره موبایل قبلاً ثبت شده است.'})

        username = email
        user = User.objects.create_user(
            first_name=first_name,
            last_name=last_name,
            email=email,
            username=username,
            password=password1,
            phone=phone,
            birthday=birthday,
        )
        messages.success(request, 'حساب کاربری شما با موفقیت ایجاد شد. اکنون می‌توانید وارد شوید.')
        return redirect('account:login')

    return render(request, 'register.html')


# ---------- Login ----------
def login_view(request):
    if request.user.is_authenticated:
        return redirect('account:profile')

    if request.method == 'POST':
        login_identifier = request.POST.get('login_identifier', '').strip()
        password = request.POST.get('password', '')
        remember = request.POST.get('remember')

        if not login_identifier or not password:
            return render(request, 'login.html', {'error': 'لطفاً ایمیل/موبایل و رمز عبور را وارد کنید.'})

        user = None
        if '@' in login_identifier:
            user = authenticate(email=login_identifier, password=password)
        else:
            phone = login_identifier
            try:
                u = User.objects.get(phone=phone)
                user = authenticate(email=u.email, password=password)
            except User.DoesNotExist:
                user = None

        if user is not None:
            login(request, user)
            if not remember:
                request.session.set_expiry(0)
            # merge guest cart into user's cart
            from orders.views import merge_guest_cart_into_user
            merge_guest_cart_into_user(request, user)
            messages.success(request, f'خوش آمدید، {user.get_full_name()}!')
            next_url = request.POST.get('next') or request.GET.get('next') or 'account:profile'
            return redirect(next_url)
        else:
            return render(request, 'login.html', {'error': 'ایمیل/موبایل یا رمز عبور اشتباه است.'})

    return render(request, 'login.html')


def logout_view(request):
    logout(request)
    messages.success(request, 'از حساب خود خارج شدید.')
    return redirect('home:home')


# ---------- Profile ----------
@login_required
def profile_view(request):
    user = request.user
    profile = _get_user_profile(user)
    addresses = user.addresses.all()
    recent_orders = Order.objects.filter(user=user).order_by('-created_at')[:5]
    wallet, _ = Wallet.objects.get_or_create(user=user)
    context = {
        'profile': profile, 'addresses': addresses, 'recent_orders': recent_orders,
        'active_profile_tab': 'personal', 'wallet': wallet,
    }
    return render(request, 'profile.html', context)


@login_required
def edit_profile_view(request):
    user = request.user
    profile = _get_user_profile(user)
    if request.method == 'POST':
        first_name = request.POST.get('first_name', '').strip()
        last_name = request.POST.get('last_name', '').strip()
        email = request.POST.get('email', '').strip()
        phone = request.POST.get('phone', '').strip()
        address = request.POST.get('address', '').strip()
        profile_image = request.FILES.get('profile_image')

        if not all([first_name, last_name, email, phone]):
            messages.error(request, 'لطفاً تمام فیلدهای الزامی را پر کنید.')
            return render(request, 'edit_profile.html', {'user': user, 'profile': profile})

        try:
            validate_email(email)
        except ValidationError:
            messages.error(request, 'ایمیل معتبر نیست.')
            return render(request, 'edit_profile.html', {'user': user, 'profile': profile})

        if User.objects.exclude(id=user.id).filter(email=email).exists():
            messages.error(request, 'این ایمیل توسط کاربری دیگر استفاده شده است.')
            return render(request, 'edit_profile.html', {'user': user, 'profile': profile})

        user.first_name = first_name
        user.last_name = last_name
        user.email = email
        user.phone = phone
        user.save()

        if profile is None:
            from .models import UserProfile
            profile = UserProfile.objects.create(user=user)
        profile.address = address
        if profile_image:
            profile.image = profile_image
        profile.save()

        messages.success(request, 'پروفایل شما با موفقیت به‌روزرسانی شد.')
        return redirect('account:profile')

    return render(request, 'edit_profile.html', {
        'user': user, 'profile': profile,
        'active_profile_tab': 'edit',
    })


@login_required
def change_password_view(request):
    if request.method == 'POST':
        old_password = request.POST.get('old_password', '')
        new_password1 = request.POST.get('new_password1', '')
        new_password2 = request.POST.get('new_password2', '')

        user = request.user
        if not check_password(old_password, user.password):
            messages.error(request, 'رمز عبور قبلی اشتباه است.')
        elif new_password1 != new_password2:
            messages.error(request, 'رمز عبور جدید و تکرار آن مطابقت ندارند.')
        elif not is_strong_password(new_password1):
            messages.error(request, 'رمز عبور جدید باید حداقل ۸ کاراکتر، یک عدد و یک حرف کوچک داشته باشد.')
        else:
            user.set_password(new_password1)
            user.save()
            from django.contrib.auth import update_session_auth_hash
            update_session_auth_hash(request, user)
            messages.success(request, 'رمز عبور شما با موفقیت تغییر کرد.')
            return redirect('account:profile')

    return render(request, 'change_password.html', {'active_profile_tab': 'password'})


# ---------- Addresses ----------
@login_required
def address_list_view(request):
    addresses = request.user.addresses.all()
    return render(request, 'address_list.html', {'addresses': addresses})


@login_required
def address_add_view(request):
    if request.method == 'POST':
        title = request.POST.get('title', '').strip()
        recipient = request.POST.get('recipient', '').strip()
        phone = request.POST.get('phone', '').strip()
        address = request.POST.get('address', '').strip()
        city = request.POST.get('city', '').strip()
        postal_code = request.POST.get('postal_code', '').strip()
        is_default = request.POST.get('is_default') == 'on'

        if not all([title, recipient, phone, address]):
            messages.error(request, 'لطفاً تمام فیلدهای الزامی را پر کنید.')
            return render(request, 'address_form.html')

        if is_default:
            request.user.addresses.update(is_default=False)
        ShippingAddress.objects.create(
            user=request.user, title=title, recipient=recipient, phone=phone,
            address=address, city=city, postal_code=postal_code, is_default=is_default,
        )
        messages.success(request, 'آدرس با موفقیت اضافه شد.')
        return redirect('account:address_list')
    return render(request, 'address_form.html')


@login_required
def address_edit_view(request, pk):
    address = get_object_or_404(ShippingAddress, pk=pk, user=request.user)
    if request.method == 'POST':
        address.title = request.POST.get('title', '').strip()
        address.recipient = request.POST.get('recipient', '').strip()
        address.phone = request.POST.get('phone', '').strip()
        address.address = request.POST.get('address', '').strip()
        address.city = request.POST.get('city', '').strip()
        address.postal_code = request.POST.get('postal_code', '').strip()
        address.is_default = request.POST.get('is_default') == 'on'
        if address.is_default:
            request.user.addresses.exclude(pk=pk).update(is_default=False)
        address.save()
        messages.success(request, 'آدرس به‌روزرسانی شد.')
        return redirect('account:address_list')
    return render(request, 'address_form.html', {'address': address})


@login_required
def address_delete_view(request, pk):
    address = get_object_or_404(ShippingAddress, pk=pk, user=request.user)
    if request.method == 'POST':
        address.delete()
        messages.success(request, 'آدرس حذف شد.')
        return redirect('account:address_list')
    return render(request, 'address_confirm_delete.html', {'address': address})

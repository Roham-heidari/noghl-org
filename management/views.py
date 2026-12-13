from django.shortcuts import render, redirect, get_object_or_404
from django.contrib import messages
from django.db import transaction
from django.contrib.auth import authenticate, login, logout
from django.contrib.auth.decorators import login_required
from django.core.paginator import Paginator
from django.db.models import Count, Sum, Avg, Q, F
from django.utils import timezone
from django.views.decorators.http import require_POST
from django.http import JsonResponse
from datetime import timedelta
from decimal import Decimal
from itertools import zip_longest
import uuid

from shop.models import Category, Product, ProductImage, ProductReview, ProductWeightVariant
from orders.models import Order, OrderItem, ContactMessage
from account.models import User
from .models import AuditLog, Notification, SiteSettings
from .decorators import manager_required


# ============================================================
# Authentication
# ============================================================

def manager_login(request):
    """ورود به پنل مدیریت (فقط برای مدیران)"""
    if request.user.is_authenticated and request.user.is_manager:
        return redirect('management:dashboard')

    if request.method == 'POST':
        email = request.POST.get('email', '').strip()
        password = request.POST.get('password', '')
        next_url = request.POST.get('next') or request.GET.get('next') or 'management:dashboard'

        if not email or not password:
            messages.error(request, 'لطفاً ایمیل و رمز عبور را وارد کنید.')
            return render(request, 'management/login.html', {'next': next_url})

        user = authenticate(email=email, password=password)
        if user is not None and user.is_manager:
            login(request, user)
            messages.success(request, f'خوش آمدید، {user.get_full_name()}!')
            return redirect(next_url)
        messages.error(request, 'ایمیل/رمز عبور اشتباه است یا شما دسترسی مدیر ندارید.')

    return render(request, 'management/login.html', {'next': request.GET.get('next', '')})


@manager_required
def manager_logout(request):
    """خروج از پنل مدیریت — فقط از پنل خارج می‌کند، نشست کاربر اصلی را Minesبندد نمی‌کند."""
    messages.success(request, 'از پنل مدیریت خارج شدید.')
    return redirect('home:home')


# ============================================================
# Dashboard
# ============================================================

@manager_required
def dashboard(request):
    """داشبورد اصلی مدیریت با آمار"""
    today = timezone.now().date()
    start_of_month = today.replace(day=1)
    last_30_days = timezone.now() - timedelta(days=30)

    # آمار کلی سفارشات
    total_orders = Order.objects.count()
    total_revenue = Order.objects.filter(payment_status='paid').aggregate(
        total=Sum('total_amount'))['total'] or 0
    pending_orders = Order.objects.filter(status='pending_payment').count()
    new_orders_today = Order.objects.filter(created_at__date=today).count()

    # محصولات و مشتریان
    total_products = Product.objects.count()
    low_stock_products = Product.objects.filter(stock__lte=5, stock__gt=0).count()
    # low stock threshold: stock <= 5
    low_stock_items = Product.objects.filter(stock__lte=5, stock__gt=0).order_by('stock')[:5]
    out_of_stock = Product.objects.filter(stock=0, is_active=True).count()
    total_customers = User.objects.filter(role='customer').count()

    # سفارشات اخیر
    recent_orders = Order.objects.select_related('user').prefetch_related('items').order_by('-created_at')[:8]

    # آمار فروش ۳۰ روز اخیر برای نمودار
    sales_by_day = []
    labels = []
    for i in range(6, -1, -1):
        day = today - timedelta(days=i)
        day_total = Order.objects.filter(
            created_at__date=day, payment_status='paid'
        ).aggregate(total=Sum('total_amount'))['total'] or 0
        labels.append(day.strftime('%m/%d'))
        sales_by_day.append(int(day_total))

    # دسته‌بندی‌های پرفروش
    top_categories = Category.objects.annotate(
        product_count=Count('products')
    ).order_by('-product_count')[:5]

    # اعلان‌های خوانده نشده
    unread_notifications = Notification.objects.filter(
        user=request.user, is_read=False
    ).count()

    context = {
        'total_orders': total_orders,
        'total_revenue': total_revenue,
        'pending_orders': pending_orders,
        'new_orders_today': new_orders_today,
        'total_products': total_products,
        'low_stock_items': low_stock_items,
        'out_of_stock': out_of_stock,
        'total_customers': total_customers,
        'recent_orders': recent_orders,
        'sales_labels': labels,
        'sales_data': sales_by_day,
        'top_categories': top_categories,
        'unread_notifications': unread_notifications,
    }
    return render(request, 'management/dashboard.html', context)


# ============================================================
# Products
# ============================================================

@manager_required
def product_list(request):
    """لیست محصولات برای مدیریت با جستجو و صفحه‌بندی"""
    products = Product.objects.select_related('category').all().order_by('-created_at')

    q = request.GET.get('q', '').strip()
    category_slug = request.GET.get('category', '').strip()
    stock_filter = request.GET.get('stock', '').strip()
    sort = request.GET.get('sort', '-created_at')

    if q:
        products = products.filter(Q(title__icontains=q) | Q(slug__icontains=q))
    if category_slug:
        products = products.filter(category__slug=category_slug)
    if stock_filter == 'low':
        products = products.filter(stock__lte=5, stock__gt=0)
    elif stock_filter == 'out':
        products = products.filter(stock=0)
    elif stock_filter == 'in':
        products = products.filter(stock__gt=5)

    if sort == 'price_asc':
        products = products.order_by('price')
    elif sort == 'price_desc':
        products = products.order_by('-price')
    elif sort == 'name':
        products = products.order_by('title')
    else:
        products = products.order_by('-created_at')

    categories = Category.objects.filter(is_active=True)

    paginator = Paginator(products, 15)
    page_number = request.GET.get('page')
    page_obj = paginator.get_page(page_number)

    context = {
        'page_obj': page_obj,
        'products': page_obj,
        'categories': categories,
        'q': q,
        'category_slug': category_slug,
        'stock_filter': stock_filter,
        'sort': sort,
    }
    return render(request, 'management/product_list.html', context)


@manager_required
@transaction.atomic
def product_add(request):
    """افزودن محصول جدید"""
    categories = Category.objects.filter(is_active=True)

    if request.method == 'POST':
        title = request.POST.get('title', '').strip()
        slug = request.POST.get('slug', '').strip()
        category_id = request.POST.get('category')
        description = request.POST.get('description', '').strip()
        ingredients = request.POST.get('ingredients', '').strip()
        ingredients_partial = request.POST.get('ingredients_partial') == 'on'
        price = request.POST.get('price', '').strip()
        discount_price = request.POST.get('discount_price', '').strip() or None
        weight = request.POST.get('weight', '0').strip() or 0
        stock = request.POST.get('stock', '0').strip() or 0
        min_stock = request.POST.get('min_stock', '5').strip() or 5
        is_active = request.POST.get('is_active') == 'on'
        is_featured = request.POST.get('is_featured') == 'on'
        is_bestseller = request.POST.get('is_bestseller') == 'on'
        image = request.FILES.get('image')

        variant_rows, errors = _read_weight_variants(request)
        if not title:
            errors.append('عنوان محصول الزامی است.')
        if not slug:
            errors.append('میتن URL الزامی است.')
        if not category_id:
            errors.append('دسته‌بندی الزامی است.')
        if not description:
            errors.append('توضیحات کامل الزامی است.')
        if not price:
            errors.append('قیمت الزامی است.')

        try:
            price = int(price)
        except (ValueError, TypeError):
            errors.append('قیمت باید عدد باشد.')
            price = 0

        if discount_price:
            try:
                discount_price = int(discount_price)
            except (ValueError, TypeError):
                errors.append('قیمت تخفیف باید عدد باشد.')
                discount_price = None

        try:
            weight = int(weight)
            stock = int(stock)
            min_stock = int(min_stock)
        except (ValueError, TypeError):
            errors.append('وزن و موجودی باید عدد باشد.')
            weight = 0
            stock = 0
            min_stock = 5

        if Product.objects.filter(slug=slug).exists():
            errors.append('این میتن URL قبلاً استفاده شده است.')

        if errors:
            for e in errors:
                messages.error(request, e)
            return render(request, 'management/product_form.html', {
                'categories': categories, 'action': 'add',
                'title': title, 'slug': slug,
                'description': description, 'ingredients': ingredients,
                'ingredients_partial': ingredients_partial,
                'price': price, 'discount_price': discount_price,
                'weight': weight, 'stock': stock, 'min_stock': min_stock,
                'weight_variants': variant_rows,
            })

        product = Product.objects.create(
            title=title, slug=slug, category_id=category_id,
            description=description, ingredients=ingredients,
            ingredients_partial=ingredients_partial,
            price=price, discount_price=discount_price, weight=weight, stock=stock,
            is_active=is_active, is_featured=is_featured, is_bestseller=is_bestseller,
            image=image,
        )

        # Create weight variants from POST data
        _save_weight_variants(request, product, variant_rows)

        messages.success(request, f'محصول {product.title} با موفقیت ایجاد شد.')
        return redirect('management:product_edit', pk=product.pk)

    return render(request, 'management/product_form.html', {
        'categories': categories, 'action': 'add',
        'weight_variants': [],
    })


@manager_required
@transaction.atomic
def product_edit(request, pk):
    """ویرایش محصول"""
    product = get_object_or_404(Product, pk=pk)
    categories = Category.objects.filter(is_active=True)

    if request.method == 'POST':
        title = request.POST.get('title', '').strip()
        slug = request.POST.get('slug', '').strip()
        category_id = request.POST.get('category')
        description = request.POST.get('description', '').strip()
        ingredients = request.POST.get('ingredients', product.ingredients).strip()
        ingredients_partial = (
            request.POST.get('ingredients_partial') == 'on'
            if 'ingredients' in request.POST else product.ingredients_partial
        )
        price = request.POST.get('price', '').strip()
        discount_price = request.POST.get('discount_price', '').strip() or None
        weight = request.POST.get('weight', '0').strip() or 0
        stock = request.POST.get('stock', '0').strip() or 0
        min_stock = request.POST.get('min_stock', '5').strip() or 5
        is_active = request.POST.get('is_active') == 'on'
        is_featured = request.POST.get('is_featured') == 'on'
        is_bestseller = request.POST.get('is_bestseller') == 'on'
        image = request.FILES.get('image')

        variant_rows, errors = _read_weight_variants(request, product)
        if not title:
            errors.append('عنوان محصول الزامی است.')
        if not slug:
            errors.append('میتن URL الزامی است.')
        if not category_id:
            errors.append('دسته‌بندی الزامی است.')
        if not description:
            errors.append('توضیحات کامل الزامی است.')
        if not price:
            errors.append('قیمت الزامی است.')

        try:
            price = int(price)
        except (ValueError, TypeError):
            errors.append('قیمت باید عدد باشد.')
            price = product.price

        if discount_price:
            try:
                discount_price = int(discount_price)
            except (ValueError, TypeError):
                errors.append('قیمت تخفیف باید عدد باشد.')
                discount_price = None

        try:
            weight = int(weight)
            stock = int(stock)
            min_stock = int(min_stock)
        except (ValueError, TypeError):
            errors.append('وزن و موجودی باید عدد باشد.')
            weight = product.weight
            stock = product.stock
            min_stock = 5

        if Product.objects.exclude(pk=pk).filter(slug=slug).exists():
            errors.append('این میتن URL قبلاً استفاده شده است.')

        if errors:
            for e in errors:
                messages.error(request, e)
            return render(request, 'management/product_form.html', {
                'product': product, 'categories': categories, 'action': 'edit',
                'title': title, 'slug': slug,
                'description': description, 'ingredients': ingredients,
                'ingredients_partial': ingredients_partial,
                'price': price, 'discount_price': discount_price,
                'weight': weight, 'stock': stock, 'min_stock': min_stock,
                'weight_variants': variant_rows,
            })

        product.title = title
        product.slug = slug
        product.category_id = category_id
        product.description = description
        product.ingredients = ingredients
        product.ingredients_partial = ingredients_partial
        product.price = price
        product.discount_price = discount_price
        product.weight = weight
        product.stock = stock
        product.is_active = is_active
        product.is_featured = is_featured
        product.is_bestseller = is_bestseller
        if image:
            product.image = image
        product.save()

        # Save/update/delete weight variants
        _save_weight_variants(request, product, variant_rows)

        messages.success(request, f'محصول {product.title} به‌روزرسانی شد.')
        return redirect('management:product_edit', pk=product.pk)

    return render(request, 'management/product_form.html', {
        'product': product, 'categories': categories, 'action': 'edit',
        'title': product.title,
        'slug': product.slug,
        'description': product.description,
        'ingredients': product.ingredients,
        'ingredients_partial': product.ingredients_partial,
        'price': product.price,
        'discount_price': product.discount_price,
        'weight': product.weight,
        'stock': product.stock,
        'min_stock': 5,
        'weight_variants': list(product.weight_variants.all()),
    })


def _read_weight_variants(request, product=None):
    """Validate every submitted row before changing products or their variants."""
    existing = {str(v.pk): v for v in product.weight_variants.all()} if product else {}
    errors, rows = [], []
    delete_ids = set(request.POST.getlist('variant_delete[]'))
    if delete_ids - existing.keys():
        errors.append('شناسه گزینه وزن برای حذف معتبر نیست.')
    seen_ids = set()
    for weight, price, variant_id in zip_longest(
        request.POST.getlist('variant_weight[]'),
        request.POST.getlist('variant_price[]'),
        request.POST.getlist('variant_id[]'), fillvalue='',
    ):
        weight, price, variant_id = weight.strip(), price.strip(), variant_id.strip()
        row = {'id': variant_id, 'weight_grams': weight, 'price_toman': price,
               'delete': variant_id in delete_ids and bool(variant_id)}
        rows.append(row)
        if variant_id:
            if variant_id not in existing or variant_id in seen_ids:
                errors.append('شناسه گزینه وزن معتبر نیست یا تکراری است.')
            seen_ids.add(variant_id)
        if row['delete']:
            continue
        try:
            parsed_weight, parsed_price = int(weight), int(price)
            if not (0 < parsed_weight <= 2147483647 and 0 < parsed_price <= 2147483647):
                raise ValueError
        except (ValueError, TypeError):
            errors.append('وزن و قیمت هر گزینه باید عدد صحیح بزرگ‌تر از صفر باشد.')
        else:
            row['weight_grams'], row['price_toman'] = parsed_weight, parsed_price
    # Omitted existing rows are preserved; only explicit deletions remove data.
    weights = [v.weight_grams for key, v in existing.items() if key not in seen_ids | delete_ids]
    weights += [row['weight_grams'] for row in rows if not row['delete'] and isinstance(row['weight_grams'], int)]
    if len(weights) != len(set(weights)):
        errors.append('وزن گزینه‌های یک محصول نباید تکراری باشد.')
    for variant_id in delete_ids - seen_ids:
        if variant_id in existing:
            variant = existing[variant_id]
            rows.append({'id': variant_id, 'weight_grams': variant.weight_grams,
                         'price_toman': variant.price_toman, 'delete': True})
    return rows, errors


def _save_weight_variants(request, product, rows):
    """Persist prevalidated rows inside the product view's atomic transaction."""
    deleted = [row['id'] for row in rows if row['delete']]
    product.weight_variants.filter(pk__in=deleted).delete()
    kept = [row for row in rows if not row['delete']]
    # Stage changed existing weights at unused values so valid weight swaps do
    # not collide with the product/weight uniqueness constraint mid-save.
    occupied = set(product.weight_variants.values_list('weight_grams', flat=True))
    occupied.update(row['weight_grams'] for row in kept)
    temporary_weight = 1
    for row in kept:
        if row['id']:
            while temporary_weight in occupied:
                temporary_weight += 1
            product.weight_variants.filter(pk=row['id']).update(weight_grams=temporary_weight)
            occupied.add(temporary_weight)
    for row in kept:
        values = {'weight_grams': row['weight_grams'], 'price_toman': row['price_toman']}
        if row['id']:
            product.weight_variants.filter(pk=row['id']).update(**values)
        else:
            ProductWeightVariant.objects.create(product=product, **values)


@manager_required
@require_POST
def product_delete(request, pk):
    """حذف محصول"""
    product = get_object_or_404(Product, pk=pk)
    title = product.title
    product.delete()
    messages.success(request, f'محصول {title} حذف شد.')
    return redirect('management:product_list')


@manager_required
def product_images(request, pk):
    """مدیریت تصاویر محصول"""
    product = get_object_or_404(Product, pk=pk)
    images = product.images.all()

    if request.method == 'POST':
        uploaded = request.FILES.getlist('image')
        is_main = request.POST.get('is_main') == 'on'
        if not uploaded:
            messages.error(request, 'لطفاً حداقل یک تصویر انتخاب کنید.')
        else:
            added = 0
            for idx, image in enumerate(uploaded):
                new_image = ProductImage.objects.create(
                    product=product, image=image,
                    is_main=is_main and idx == 0
                )
                # اگر تصویر اصلی انتخاب شده، بقیه را غیرفعال کند
                if new_image.is_main:
                    product.images.exclude(pk=new_image.pk).update(is_main=False)
                added += 1
            messages.success(request, f'{added} تصویر به محصول اضافه شد.')
        return redirect('management:product_images', pk=product.pk)

    return render(request, 'management/product_images.html', {
        'product': product, 'images': images,
    })


@manager_required
@require_POST
def product_image_delete(request, image_id):
    """حذف تصویر محصول"""
    image = get_object_or_404(ProductImage, pk=image_id)
    product_pk = image.product.pk
    image.delete()
    messages.success(request, 'تصویر حذف شد.')
    return redirect('management:product_images', pk=product_pk)


# ============================================================
# Orders
# ============================================================

ORDER_STATUS_FLOW = ['pending_payment', 'paid', 'preparing', 'shipped', 'delivered', 'cancelled']

STATUS_LABELS = {
    'pending_payment': 'در انتظار پرداخت',
    'paid': 'پرداخت شده',
    'preparing': 'در حال آماده‌سازی',
    'shipped': 'ارسال شده',
    'delivered': 'تحویل داده شده',
    'cancelled': 'لغو شده',
}


@manager_required
def order_list(request):
    """لیست سفارشات با فیلتر و صفحه‌بندی"""
    orders = Order.objects.select_related('user').prefetch_related('items__product').all().order_by('-created_at')

    q = request.GET.get('q', '').strip()
    status_filter = request.GET.get('status', '').strip()
    payment_filter = request.GET.get('payment', '').strip()

    if q:
        orders = orders.filter(
            Q(order_number__icontains=q) |
            Q(first_name__icontains=q) |
            Q(last_name__icontains=q) |
            Q(email__icontains=q) |
            Q(phone__icontains=q)
        )
    if status_filter:
        orders = orders.filter(status=status_filter)
    if payment_filter:
        orders = orders.filter(payment_status=payment_filter)

    paginator = Paginator(orders, 20)
    page_number = request.GET.get('page')
    page_obj = paginator.get_page(page_number)

    context = {
        'page_obj': page_obj,
        'orders': page_obj,
        'status_choices': Order.STATUS_CHOICES,
        'payment_choices': Order.PAYMENT_STATUS_CHOICES,
        'status_filter': status_filter,
        'payment_filter': payment_filter,
        'q': q,
        'status_labels': STATUS_LABELS,
    }
    return render(request, 'management/order_list.html', context)


@manager_required
def order_detail(request, pk):
    """جزئیات سفارش"""
    order = get_object_or_404(Order.objects.prefetch_related('items__product'), pk=pk)
    try:
        status_index = order.status_flow_codes.index(order.status) + 1
    except ValueError:
        status_index = 0

    context = {
        'order': order,
        'status_index': status_index,
        'status_flow': order.status_flow,
        'status_labels': STATUS_LABELS,
    }
    return render(request, 'management/order_detail.html', context)


@manager_required
@require_POST
def order_status_update(request, pk):
    """تغییر وضعیت سفارش"""
    order = get_object_or_404(Order, pk=pk)
    new_status = request.POST.get('status', '').strip()
    tracking_code = request.POST.get('tracking_code', '').strip()

    allowed_codes = order.status_flow_codes + ['cancelled']
    if new_status not in allowed_codes:
        messages.error(request, 'این وضعیت برای روش پرداخت این سفارش مجاز نیست.')
        return redirect('management:order_detail', pk=pk)

    if order.is_cod and new_status == 'delivered':
        order.payment_status = 'success'

    order.status = new_status
    if tracking_code:
        order.tracking_code = tracking_code
    order.save()

    messages.success(request, f'وضعیت سفارش {order.order_number} به {order.get_status_display()} تغییر یافت.')
    return redirect('management:order_detail', pk=pk)


# ============================================================
# Customers
# ============================================================

@manager_required
def customer_list(request):
    """لیست مشتریان"""
    customers = User.objects.filter(role='customer').annotate(
        order_count=Count('orders'),
        total_spent=Sum('orders__total_amount', filter=Q(orders__payment_status='paid'))
    ).order_by('-date_join')

    q = request.GET.get('q', '').strip()
    if q:
        customers = customers.filter(
            Q(first_name__icontains=q) |
            Q(last_name__icontains=q) |
            Q(email__icontains=q) |
            Q(phone__icontains=q)
        )

    paginator = Paginator(customers, 20)
    page_number = request.GET.get('page')
    page_obj = paginator.get_page(page_number)

    context = {
        'page_obj': page_obj,
        'customers': page_obj,
        'q': q,
    }
    return render(request, 'management/customer_list.html', context)


@manager_required
def customer_detail(request, pk):
    """جزئیات مشتری"""
    customer = get_object_or_404(User, pk=pk, role='customer')
    orders = customer.orders.prefetch_related('items__product').all().order_by('-created_at')
    total_spent = orders.filter(payment_status='paid').aggregate(total=Sum('total_amount'))['total'] or 0

    context = {
        'customer': customer,
        'orders': orders,
        'total_spent': total_spent,
    }
    return render(request, 'management/customer_detail.html', context)


# ============================================================
# Inventory
# ============================================================

@manager_required
def inventory_list(request):
    """مدیریت انبار و محصولات کم موجودی"""
    products = Product.objects.select_related('category').all().order_by('stock', '-created_at')

    stock_filter = request.GET.get('stock', '').strip()
    if stock_filter == 'low':
        products = products.filter(stock__lte=5, stock__gt=0)
    elif stock_filter == 'out':
        products = products.filter(stock=0)
    elif stock_filter == 'in':
        products = products.filter(stock__gt=5)

    low_stock_items = products.filter(stock__lte=5, stock__gt=0)

    context = {
        'products': products,
        'low_stock_items': low_stock_items,
        'stock_filter': stock_filter,
    }
    return render(request, 'management/inventory_list.html', context)


@manager_required
@require_POST
def inventory_update_stock(request, pk):
    """به‌روزرسانی موجودی محصول"""
    product = get_object_or_404(Product, pk=pk)
    new_stock = request.POST.get('stock', '').strip()

    try:
        new_stock = int(new_stock)
        if new_stock < 0:
            raise ValueError
    except (ValueError, TypeError):
        messages.error(request, 'موجودی باید عدد غیر منفی باشد.')
        return redirect('management:inventory_list')

    old_stock = product.stock
    product.stock = new_stock
    product.save()

    messages.success(request, f'موجودی {product.title} از {old_stock} به {new_stock} تغییر یافت.')
    return redirect('management:inventory_list')


# ============================================================
# Product Reviews (Rating Management)
# ============================================================

@manager_required
def product_review_list(request):
    """لیست نظرات محصولات برای مدیریت و ویرایش امتیاز"""
    reviews = ProductReview.objects.select_related('product', 'user').all().order_by('-created_at')

    q = request.GET.get('q', '').strip()
    approved_filter = request.GET.get('approved', '').strip()

    if q:
        reviews = reviews.filter(
            Q(product__title__icontains=q) |
            Q(name__icontains=q) |
            Q(comment__icontains=q)
        )
    if approved_filter == 'approved':
        reviews = reviews.filter(is_approved=True)
    elif approved_filter == 'pending':
        reviews = reviews.filter(is_approved=False)

    context = {
        'reviews': reviews,
        'q': q,
        'approved_filter': approved_filter,
    }
    return render(request, 'management/product_review_list.html', context)


@manager_required
@require_POST
def product_review_update(request, pk):
    """تغییر امتیاز و تایید نظر محصول"""
    review = get_object_or_404(ProductReview, pk=pk)
    rating = request.POST.get('rating', '').strip()
    is_approved = request.POST.get('is_approved') == 'on'
    comment = request.POST.get('comment', '').strip()

    try:
        rating = int(rating)
        rating = max(1, min(5, rating))
    except (ValueError, TypeError):
        messages.error(request, 'امتیاز نامعتبر است.')
        return redirect('management:product_review_list')

    review.rating = rating
    review.is_approved = is_approved
    if comment:
        review.comment = comment
    review.save()

    messages.success(request, f'امتیاز محصول «{review.product.title}» به‌روزرسانی شد.')
    return redirect('management:product_review_list')


@manager_required
@require_POST
def product_review_delete(request, pk):
    """حذف نظر محصول توسط مدیر، بدون توجه به وضعیت تایید آن"""
    review = get_object_or_404(ProductReview, pk=pk)
    product_title = review.product.title
    review.delete()

    messages.success(request, f'نظر محصول «{product_title}» حذف شد.')
    return redirect('management:product_review_list')


# ============================================================
# Analytics
# ============================================================

@manager_required
def analytics(request):
    """Analytic فروش با نمودارها (داده‌های واقعی از دیتابیس)"""
    today = timezone.now().date()
    last_30_days = today - timedelta(days=29)
    last_6_months = today - timedelta(days=180)

    # فروش روزانه ۳۰ روز اخیر
    daily_sales = []
    daily_labels = []
    for i in range(29, -1, -1):
        day = today - timedelta(days=i)
        day_total = Order.objects.filter(
            created_at__date=day, payment_status='paid'
        ).aggregate(total=Sum('total_amount'))['total'] or 0
        daily_labels.append(day.strftime('%m/%d'))
        daily_sales.append(int(day_total))

    # فروش ۶ ماهه
    monthly_sales = []
    monthly_labels = []
    for i in range(5, -1, -1):
        month_start = (today.replace(day=1) - timedelta(days=i * 30)).replace(day=1)
        month_end = (month_start.replace(month=month_start.month % 12 + 1) - timedelta(days=1)) if month_start.month < 12 else month_start.replace(month=12, day=31)
        month_total = Order.objects.filter(
            created_at__date__gte=month_start, created_at__date__lte=month_end,
            payment_status='paid'
        ).aggregate(total=Sum('total_amount'))['total'] or 0
        monthly_labels.append(month_start.strftime('%B %Y'))
        monthly_sales.append(int(month_total))

    # محصولات پرفروش
    top_products = OrderItem.objects.filter(
        order__payment_status='paid'
    ).values('product_title').annotate(
        total_qty=Sum('quantity'),
        total_revenue=Sum(F('price') * F('quantity'))
    ).order_by('-total_qty')[:10]

    # دسته‌بندی‌های پرفروش
    top_categories = OrderItem.objects.filter(
        order__payment_status='paid'
    ).values('product__category__title').annotate(
        total_qty=Sum('quantity'),
        total_revenue=Sum(F('price') * F('quantity'))
    ).order_by('-total_revenue')[:10]

    # آمار کلی
    total_revenue = Order.objects.filter(payment_status='paid').aggregate(total=Sum('total_amount'))['total'] or 0
    total_orders = Order.objects.filter(payment_status='paid').count()
    avg_order_value = total_revenue / total_orders if total_orders else 0
    conversion_rate = 0  # placeholder - would need visitor data

    context = {
        'daily_labels': daily_labels,
        'daily_sales': daily_sales,
        'monthly_labels': monthly_labels,
        'monthly_sales': monthly_sales,
        'top_products': top_products,
        'top_categories': top_categories,
        'total_revenue': total_revenue,
        'total_orders': total_orders,
        'avg_order_value': round(avg_order_value, 0),
        'conversion_rate': conversion_rate,
    }
    return render(request, 'management/analytics.html', context)


# ============================================================
# Notifications
# ============================================================

@manager_required
def notification_list(request):
    """لیست اعلانات"""
    notifications = Notification.objects.filter(user=request.user).order_by('-created_at')
    unread_count = notifications.filter(is_read=False).count()

    context = {
        'notifications': notifications,
        'unread_count': unread_count,
    }
    return render(request, 'management/notification_list.html', context)


@manager_required
@require_POST
def notification_mark_read(request, pk=None):
    """ علامت‌گذاری اعلان به عنوان خوانده شده"""
    if pk:
        notification = get_object_or_404(Notification, pk=pk, user=request.user)
        notification.is_read = True
        notification.save()
    else:
        Notification.objects.filter(user=request.user, is_read=False).update(is_read=True)
    messages.success(request, 'اعلان‌ها خوانده شدند.')
    return redirect('management:notification_list')


# ============================================================
# Contact Messages
# ============================================================

@manager_required
def contact_message_list(request):
    """لیست پیام‌های تماس"""
    messages_qs = ContactMessage.objects.all().order_by('-created_at')

    read_filter = request.GET.get('read', '').strip()
    if read_filter == 'unread':
        messages_qs = messages_qs.filter(is_read=False)
    elif read_filter == 'read':
        messages_qs = messages_qs.filter(is_read=True)

    paginator = Paginator(messages_qs, 20)
    page_number = request.GET.get('page')
    page_obj = paginator.get_page(page_number)

    context = {
        'page_obj': page_obj,
        'contact_messages': page_obj,
        'read_filter': read_filter,
    }
    return render(request, 'management/contact_message_list.html', context)


@manager_required
@require_POST
def contact_message_read(request, pk):
    """علامت‌گذاری پیام تماس به عنوان خوانده شده"""
    contact_message = get_object_or_404(ContactMessage, pk=pk)
    contact_message.is_read = True
    contact_message.save()
    messages.success(request, 'پیام به عنوان خوانده شده علامت‌گذاری شد.')
    return redirect('management:contact_message_list')


# ============================================================
# Settings
# ============================================================

@manager_required
def settings(request):
    """تنظیمات مدیریت"""
    site_settings = SiteSettings.get()

    if request.method == 'POST':
        site_title = request.POST.get('site_title', '').strip()
        site_email = request.POST.get('site_email', '').strip()
        site_phone = request.POST.get('site_phone', '').strip()
        low_stock_threshold = request.POST.get('low_stock_threshold', '5').strip()
        low_stock_alerts = request.POST.get('low_stock_alerts') == 'on'

        errors = []
        if not site_title:
            errors.append('عنوان فروشگاه الزامی است.')
        if not site_email:
            errors.append('ایمیل پشتیبانی الزامی است.')
        try:
            low_stock_threshold = int(low_stock_threshold)
            if low_stock_threshold < 1:
                raise ValueError
        except (ValueError, TypeError):
            errors.append('آستانه کم موجودی باید عددی بزرگتر از صفر باشد.')
            low_stock_threshold = site_settings.low_stock_threshold

        if errors:
            for e in errors:
                messages.error(request, e)
        else:
            site_settings.site_title = site_title
            site_settings.site_email = site_email
            site_settings.site_phone = site_phone
            site_settings.low_stock_threshold = low_stock_threshold
            site_settings.low_stock_alerts = low_stock_alerts
            site_settings.save()
            messages.success(request, 'تنظیمات با موفقیت ذخیره شد.')
        return redirect('management:settings')

    context = {'settings': site_settings}
    return render(request, 'management/settings.html', context)


# ============================================================
# Wallet / Returns / Cancellations Management
# ============================================================

@manager_required
def return_cancellation_dashboard(request):
    """صفحه مدیریت مرجوعی‌ها و لغوها با برچسب‌های مختلف"""
    from wallet.models import (
        OrderCancellation, ReturnRequest, ReturnedProduct, RefundPolicy,
    )
    from django.db.models import Count, Sum

    tab = request.GET.get('tab', 'new_returns')

    cancellations = OrderCancellation.objects.select_related('order', 'customer').order_by('-created_at')
    new_returns = ReturnRequest.objects.filter(status='pending_review').select_related('order', 'order_item', 'customer').order_by('-created_at')
    approved_returns = ReturnRequest.objects.filter(status='approved').select_related('order', 'order_item', 'customer').order_by('-created_at')
    pickup_returns = ReturnRequest.objects.filter(
        status__in=['pickup_scheduled', 'courier_assigned', 'pickup_in_progress', 'picked_up', 'pickup_failed', 'rescheduled']
    ).select_related('order', 'order_item', 'customer').order_by('-created_at')
    inspection_returns = ReturnRequest.objects.filter(
        status__in=['received', 'under_inspection']
    ).select_related('order', 'order_item', 'customer').order_by('-created_at')
    refunded_returns = ReturnRequest.objects.filter(status='refunded').select_related('order', 'order_item', 'customer').order_by('-created_at')
    rejected_returns = ReturnRequest.objects.filter(status='rejected').select_related('order', 'order_item', 'customer').order_by('-created_at')
    returned_products = ReturnedProduct.objects.select_related('order', 'customer').order_by('-refund_date')

    # Refund policy (singleton)
    policy = RefundPolicy.get_active()

    context = {
        'tab': tab,
        'cancellations': cancellations,
        'new_returns': new_returns,
        'approved_returns': approved_returns,
        'pickup_returns': pickup_returns,
        'inspection_returns': inspection_returns,
        'refunded_returns': refunded_returns,
        'rejected_returns': rejected_returns,
        'returned_products': returned_products,
        'policy': policy,
    }
    return render(request, 'management/return_cancellation_dashboard.html', context)


@manager_required
def return_request_detail(request, pk):
    """جزئیات کامل درخواست مرجوعی برای مدیر"""
    from wallet.models import ReturnRequest

    rr = get_object_or_404(
        ReturnRequest.objects.select_related('order', 'order_item', 'customer', 'reviewed_by', 'inspected_by'),
        pk=pk
    )
    images = rr.images.all()
    history = rr.status_history.all()
    pickup = getattr(rr, 'pickup', None)
    inspection = getattr(rr, 'inspection', None)
    returned_product = getattr(rr, 'returned_product', None)

    context = {
        'rr': rr, 'images': images, 'history': history,
        'pickup': pickup, 'inspection': inspection, 'returned_product': returned_product,
    }
    return render(request, 'management/return_request_detail.html', context)


@manager_required
@require_POST
def return_request_decision(request, pk):
    """تایید یا رد درخواست مرجوعی توسط مدیر"""
    from wallet.models import ReturnRequest
    from wallet.services import decide_return_request as _decide

    rr = get_object_or_404(ReturnRequest, pk=pk)
    action = request.POST.get('action', '').strip()
    note = request.POST.get('note', '').strip()
    customer_message = request.POST.get('customer_message', '').strip()

    if action == 'approve':
        _decide(rr, request.user, approve=True, note=note, customer_message=customer_message)
        messages.success(request, 'درخواست مرجوعی تایید شد.')
    elif action == 'reject':
        _decide(rr, request.user, approve=False, note=note, customer_message=customer_message)
        messages.success(request, 'درخواست مرجوعی رد شد.')
    else:
        messages.error(request, 'عملیات نامعتبر است.')

    return redirect('management:return_request_detail', pk=pk)




@manager_required
@require_POST
def return_status_update(request, pk):
    from wallet.models import (
        ReturnRequest,
        ReturnStatusHistory,
        Wallet,
        RefundTransaction,
        RefundPolicy,
    )
    from wallet.services import notify, credit_wallet

    notification_data = None

    with transaction.atomic():
        rr = get_object_or_404(
            ReturnRequest.objects.select_for_update(),
            pk=pk
        )

        new_status = request.POST.get('status', '').strip()
        note = request.POST.get('note', '').strip()

        valid_codes = dict(ReturnRequest.STATUS_CHOICES)

        if new_status not in valid_codes:
            messages.error(request, 'وضعیت انتخاب‌شده معتبر نیست.')
            return redirect('management:return_request_detail', pk=pk)

        old_status = rr.status

        if new_status == old_status:
            messages.info(request, 'این درخواست از قبل همین وضعیت را دارد.')
            return redirect('management:return_request_detail', pk=pk)

        if new_status == 'refunded':

            # فقط درخواست دریافت‌شده یا در حال بازبینی
            # اجازه ورود به مرحله استرداد دارد.
            if old_status not in ('received', 'under_inspection'):
                messages.error(
                    request,
                    'این درخواست هنوز شرایط لازم برای استرداد را ندارد.'
                )
                return redirect('management:return_request_detail', pk=pk)

            # جلوگیری از استرداد دوباره از مسیرهای مختلف
            existing_refund = (
                RefundTransaction.objects.select_for_update()
                .filter(
                    related_return_request=rr,
                    type='return'
                )
                .first()
            )

            if rr.wallet_transaction_id or existing_refund:
                messages.error(
                    request,
                    'برای این مرجوعی سابقه تراکنش استرداد وجود دارد. '
                    'برای جلوگیری از واریز تکراری، عملیات انجام نشد.'
                )
                return redirect('management:return_request_detail', pk=pk)

            order_item = rr.order_item
            policy = RefundPolicy.get_active()

            refund_amount = (
                order_item.line_total
                * policy.approved_return_percent
                // 100
            )

            if refund_amount <= 0:
                messages.error(
                    request,
                    'مبلغ استرداد صفر یا نامعتبر است؛ عملیات انجام نشد.'
                )
                return redirect('management:return_request_detail', pk=pk)

            wallet = Wallet.objects.select_for_update().get(
                user=rr.customer
            )

            # ایجاد رکورد استرداد
            refund_tx = RefundTransaction.objects.create(
                idempotency_key=uuid.uuid4(),
                status='processing',
                type='return',
                original_amount=order_item.line_total,
                refunded_amount=refund_amount,
                reason='استرداد مرجوعی پس از تغییر وضعیت توسط مدیر',
                related_order=rr.order,
                related_order_item=order_item,
                related_return_request=rr,
                policy_version=policy.version,
                initiated_by=request.user,
            )

            # افزایش موجودی کیف پول
            wallet_tx = credit_wallet(
                wallet,
                refund_amount,
                'refund_return',
                f'استرداد مرجوعی «{order_item.product_title}» '
                f'سفارش {rr.order.order_number}',
                related_order=rr.order,
                related_return_request=rr,
            )

            refund_tx.status = 'completed'
            refund_tx.completed_at = timezone.now()
            refund_tx.wallet_transaction = wallet_tx
            refund_tx.save(
                update_fields=[
                    'status',
                    'completed_at',
                    'wallet_transaction',
                    'updated_at',
                ]
            )

            rr.refund_amount = refund_amount
            rr.wallet_transaction = wallet_tx
            rr.status = 'refunded'

            order_item.status = 'returned'
            order_item.save(update_fields=['status'])

            notification_data = (
                rr.customer,
                'استرداد مرجوعی تکمیل شد',
                f'مبلغ {refund_amount:,} تومان برای مرجوعی '
                f'«{order_item.product_title}» به کیف پول شما اضافه شد.',
                f'/wallet/returns/{rr.pk}/',
            )

        else:
            rr.status = new_status

            if new_status == 'approved':
                rr.reviewed_by = request.user
                rr.reviewed_at = timezone.now()

            elif new_status == 'rejected':
                rr.rejection_reason = note or rr.rejection_reason
                rr.reviewed_by = request.user
                rr.reviewed_at = timezone.now()

        rr.save()

        ReturnStatusHistory.objects.create(
            return_request=rr,
            from_status=old_status,
            to_status=new_status,
            changed_by=request.user,
            note=note,
        )

    # اعلان فقط بعد از موفقیت تراکنش دیتابیس
    if notification_data:
        notify(*notification_data)
        messages.success(
            request,
            'استرداد با موفقیت انجام شد و مبلغ به کیف پول اضافه شد.'
        )
    else:
        notify(
            rr.customer,
            'تغییر وضعیت درخواست مرجوعی',
            f'وضعیت درخواست مرجوعی شما به «{valid_codes[new_status]}» تغییر کرد.',
            link=f'/wallet/returns/{rr.pk}/',
        )
        messages.success(request, 'وضعیت درخواست با موفقیت تغییر کرد.')

    return redirect('management:return_request_detail', pk=pk)

@manager_required
@require_POST
def pickup_schedule(request, pk):
    """زمان‌بندی دریافت مرجوعی توسط کورییه"""
    from wallet.models import ReturnRequest
    from wallet.services import schedule_pickup

    rr = get_object_or_404(ReturnRequest, pk=pk)
    try:
        schedule_pickup(
            return_request=rr, manager=request.user,
            courier_name=request.POST.get('courier_name', '').strip(),
            courier_phone=request.POST.get('courier_phone', '').strip(),
            pickup_date=request.POST.get('pickup_date') or None,
            pickup_time=request.POST.get('pickup_time', '').strip(),
            address=request.POST.get('address', '').strip(),
            phone=request.POST.get('phone', '').strip(),
            instructions=request.POST.get('instructions', '').strip(),
        )
        messages.success(request, 'دریافت توسط کورییه زمان‌بندی شد.')
    except Exception as e:
        messages.error(request, f'خطا در زمان‌بندی دریافت: {e}')
    return redirect('management:return_request_detail', pk=pk)


@manager_required
@require_POST
def pickup_status_update(request, pk):
    """به‌روزرسانی وضعیت دریافت (دریافت شده / ناموفق / ...)"""
    from wallet.models import ReturnPickup
    from wallet.services import update_pickup_status

    pickup = get_object_or_404(ReturnPickup, pk=pk)
    status = request.POST.get('status', '').strip()
    failed_reason = request.POST.get('failed_reason', '').strip()
    notes = request.POST.get('notes', '').strip()
    try:
        update_pickup_status(
            pickup=pickup, status=status, manager=request.user,
            failed_reason=failed_reason, notes=notes,
        )
        messages.success(request, f'وضعیت دریافت به {pickup.get_status_display()} تغییر یافت.')
    except Exception as e:
        messages.error(request, f'خطا در به‌روزرسانی وضعیت دریافت: {e}')
    return redirect('management:return_request_detail', pk=pickup.return_request.pk)


@manager_required
@require_POST
def return_inspection(request, pk):
    """بازبینی نهایی محصول مرجوعی در انبار (تایید/رد)"""
    from wallet.models import ReturnRequest
    from wallet.services import submit_inspection

    rr = get_object_or_404(ReturnRequest, pk=pk)
    result = request.POST.get('result', '').strip()
    notes = request.POST.get('notes', '').strip()
    images = request.FILES.getlist('inspection_images')

    if result not in ('approved', 'rejected'):
        messages.error(request, 'نتیجه بازبینی نامعتبر است.')
        return redirect('management:return_request_detail', pk=pk)

    try:
        submit_inspection(
            return_request=rr, inspector=request.user,
            result=result, notes=notes, images=images,
        )
        messages.success(request, f'بازبینی نهایی { "تایید شد" if result == "approved" else "رد شد" }.')
    except Exception as e:
        messages.error(request, f'خطا در بازبینی نهایی: {e}')
    return redirect('management:return_request_detail', pk=pk)


@manager_required
def returned_products(request):
    """لیست محصولات مرجوعی نهایی و امکان بازگشت به انبار"""
    from wallet.models import ReturnedProduct
    products_qs = ReturnedProduct.objects.select_related('order', 'customer', 'restocked_by').order_by('-refund_date')

    q = request.GET.get('q', '').strip()
    condition = request.GET.get('condition', '').strip()
    restocked = request.GET.get('restocked', '').strip()
    from_date = request.GET.get('from_date', '').strip()
    to_date = request.GET.get('to_date', '').strip()
    if q:
        products_qs = products_qs.filter(Q(product_title__icontains=q) | Q(customer__first_name__icontains=q) | Q(customer__last_name__icontains=q))
    if condition:
        products_qs = products_qs.filter(condition=condition)
    if restocked == 'yes':
        products_qs = products_qs.filter(restocked=True)
    elif restocked == 'no':
        products_qs = products_qs.filter(restocked=False)
    if from_date:
        products_qs = products_qs.filter(refund_date__gte=from_date)
    if to_date:
        products_qs = products_qs.filter(refund_date__lte=to_date)

    # Stats for cards
    total_count = ReturnedProduct.objects.count()
    resalable_count = ReturnedProduct.objects.filter(resalable=True).count()
    damaged_count = ReturnedProduct.objects.filter(condition__in=('damaged', 'defective')).count()
    restocked_count = ReturnedProduct.objects.filter(restocked=True).count()

    paginator = Paginator(products_qs, 25)
    page_number = request.GET.get('page')
    products = paginator.get_page(page_number)

    context = {
        'products': products,
        'condition_choices': ReturnedProduct.CONDITION_CHOICES,
        'q': q,
        'condition': condition,
        'restocked': restocked,
        'from_date': from_date,
        'to_date': to_date,
        'total_count': total_count,
        'resalable_count': resalable_count,
        'damaged_count': damaged_count,
        'restocked_count': restocked_count,
    }
    return render(request, 'management/returned_products.html', context)


@manager_required
@require_POST
def return_product_restock(request, pk):
    """بازگشت محصول مرجوعی قابل فروش به انبار (با اجازهٔ مدیر)"""
    from wallet.models import ReturnedProduct
    from wallet.services import restock_returned_product

    rp = get_object_or_404(ReturnedProduct, pk=pk)
    try:
        restock_returned_product(rp, request.user)
        messages.success(request, f'محصول «{rp.product_title}» به انبار قابل فروش اضافه شد.')
    except Exception as e:
        messages.error(request, f'خطا در بازگشت به انبار: {e}')
    return redirect('management:returned_products')


@manager_required
@require_POST
def return_product_condition(request, pk):
    """تغییر حالت فیزیکی (وضعیت) محصول مرجوعی"""
    from wallet.models import ReturnedProduct

    rp = get_object_or_404(ReturnedProduct, pk=pk)
    condition = request.POST.get('condition', '').strip()
    condition_notes = request.POST.get('condition_notes', '').strip()

    valid_conditions = dict(ReturnedProduct.CONDITION_CHOICES)
    if condition not in valid_conditions:
        messages.error(request, 'حالت انتخاب شده نامعتبر است.')
        return redirect('management:returned_products')

    rp.condition = condition
    if condition_notes:
        rp.condition_notes = condition_notes
    rp.resalable = (condition == 'resalable')
    rp.save()

    messages.success(
        request, f'حالت محصول «{rp.product_title}» به {rp.get_condition_display()} تغییر یافت.'
    )
    return redirect('management:returned_products')


@manager_required
def refund_policy(request):
    """تنظیمات سیاست استرداد (فقط مدیران مجاز)"""
    from wallet.models import RefundPolicy, RefundPolicyChangeLog
    policy = RefundPolicy.get_active()

    if request.method == 'POST':
        # Validate percentages
        fields = {
            'processing_cancellation_percent': request.POST.get('processing_cancellation_percent', '').strip(),
            'shipped_cancellation_percent': request.POST.get('shipped_cancellation_percent', '').strip(),
            'approved_return_percent': request.POST.get('approved_return_percent', '').strip(),
        }
        errors = []
        parsed = {}
        for key, val in fields.items():
            try:
                parsed[key] = int(val)
                if not (0 <= parsed[key] <= 100):
                    errors.append(f'{key} باید بین ۰ و ۱۰۰ باشد.')
                    parsed[key] = getattr(policy, key)
            except (ValueError, TypeError):
                errors.append(f'{key} عدد معتبر نیست.')
                parsed[key] = getattr(policy, key)

        shipping_fees_refundable = request.POST.get('shipping_fees_refundable') == 'on'
        discounts_affect_refund = request.POST.get('discounts_affect_refund') == 'on'

        if errors:
            for e in errors:
                messages.error(request, e)
        else:
            old = {
                'processing_cancellation_percent': policy.processing_cancellation_percent,
                'shipped_cancellation_percent': policy.shipped_cancellation_percent,
                'approved_return_percent': policy.approved_return_percent,
                'shipping_fees_refundable': policy.shipping_fees_refundable,
                'discounts_affect_refund': policy.discounts_affect_refund,
            }
            policy.processing_cancellation_percent = parsed['processing_cancellation_percent']
            policy.shipped_cancellation_percent = parsed['shipped_cancellation_percent']
            policy.approved_return_percent = parsed['approved_return_percent']
            policy.shipping_fees_refundable = shipping_fees_refundable
            policy.discounts_affect_refund = discounts_affect_refund
            policy.version = F('version') + 1
            policy.save()
            policy.refresh_from_db(fields=['version'])

            # Change log
            new = {
                'processing_cancellation_percent': policy.processing_cancellation_percent,
                'shipped_cancellation_percent': policy.shipped_cancellation_percent,
                'approved_return_percent': policy.approved_return_percent,
                'shipping_fees_refundable': policy.shipping_fees_refundable,
                'discounts_affect_refund': policy.discounts_affect_refund,
            }
            for key in old:
                if str(old[key]) != str(new[key]):
                    RefundPolicyChangeLog.objects.create(
                        policy=policy, changed_by=request.user,
                        field_name=key, old_value=str(old[key]), new_value=str(new[key]),
                    )
            messages.success(request, 'سیاست استرداد به‌روزرسانی شد (نسخه جدید ثبت گردید).')

    context = {'policy': policy}
    return render(request, 'management/refund_policy.html', context)

@manager_required
def audit_logs(request):
    """نمایش لاگ حسابرسی"""
    logs = AuditLog.objects.select_related('user').all().order_by('-created_at')

    paginator = Paginator(logs, 30)
    page_number = request.GET.get('page')
    page_obj = paginator.get_page(page_number)

    context = {
        'page_obj': page_obj,
        'logs': page_obj,
    }
    return render(request, 'management/audit_logs.html', context)

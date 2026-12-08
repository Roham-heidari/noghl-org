from django.shortcuts import render, redirect, get_object_or_404
from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.http import JsonResponse
from django.views.decorators.http import require_POST
from django.utils import timezone
from django.db import transaction
from django.core.exceptions import ValidationError
from shop.models import Product, ProductReview
from shop.pricing import get_purchase_options
from .models import Cart, CartItem, Order, OrderItem, Payment, Discount, ContactMessage
from wallet.services import pay_order_from_wallet


def _session_key(request):
    if not request.session.session_key:
        request.session.create()
    return request.session.session_key


def get_or_create_cart(request):
    """سبد خرید مربوط به کاربر وارد شده یا نشست مهمان را برمی‌گرداند."""
    if request.user.is_authenticated:
        cart = Cart.objects.filter(user=request.user, session_key__isnull=True).first()
        if cart is None:
            cart = Cart.objects.create(user=request.user)
        return cart
    session_key = _session_key(request)
    cart = Cart.objects.filter(session_key=session_key, user__isnull=True).first()
    if cart is None:
        cart = Cart.objects.create(session_key=session_key)
    return cart


def merge_guest_cart_into_user(request, user):
    """سبد خرید مهمان (در نشست) را به سبد کاربر وارد شده منتقل می‌کند."""
    session_key = _session_key(request)
    guest_cart = Cart.objects.filter(session_key=session_key, user__isnull=True).first()
    if guest_cart is None:
        return
    user_cart = Cart.objects.filter(user=user, session_key__isnull=True).first()
    if user_cart is None:
        guest_cart.user = user
        guest_cart.session_key = None
        guest_cart.save()
        return
    for item in guest_cart.items.all():
        lookup = {'cart': user_cart, 'product': item.product}
        if item.weight_variant:
            lookup['weight_variant'] = item.weight_variant
        else:
            lookup['weight_variant__isnull'] = True
        existing = user_cart.items.filter(**lookup).first()
        if existing:
            existing.quantity += item.quantity
            existing.save()
        else:
            item.cart = user_cart
            item.save()
    guest_cart.delete()


def cart_detail(request):
    cart = get_or_create_cart(request)
    items = cart.items.select_related('product', 'product__category', 'weight_variant').all()
    context = {
        'cart': cart,
        'items': items,
    }
    return render(request, 'orders/cart.html', context)


@require_POST
def cart_add(request):
    product_id = request.POST.get('product_id')
    try:
        quantity = int(request.POST.get('quantity', 1) or 1)
    except (ValueError, TypeError):
        quantity = 1
    if quantity < 1:
        quantity = 1
    product = get_object_or_404(Product, id=product_id, is_active=True)

    options = get_purchase_options(product)
    is_ajax = request.headers.get('x-requested-with') == 'XMLHttpRequest'

    def selection_error(message):
        if is_ajax:
            return JsonResponse({'success': False, 'message': message}, status=400)
        messages.error(request, message)
        return redirect(product.get_absolute_url())

    if not options.can_purchase:
        return selection_error('این محصول در حال حاضر قابل خرید نیست.')

    quantity = min(quantity, product.stock)

    # Resolve only this product's purchasable variants; posted prices are never trusted.
    weight_option_id = request.POST.get('weight_option_id', '').strip()
    if weight_option_id:
        weight_variant = next(
            (variant for variant in options.variants if str(variant.pk) == weight_option_id),
            None,
        )
        if weight_variant is None:
            return selection_error('گزینه وزن انتخاب‌شده معتبر نیست. لطفاً دوباره انتخاب کنید.')
    else:
        weight_variant = options.selected_variant
    weight_price = weight_variant.price_toman if weight_variant else None

    cart = get_or_create_cart(request)

    # Look for existing item with same product and weight variant
    lookup = {'cart': cart, 'product': product}
    if weight_variant:
        lookup['weight_variant'] = weight_variant
    else:
        lookup['weight_variant__isnull'] = True

    item = CartItem.objects.filter(**lookup).first()
    if item:
        item.quantity += quantity
        if item.quantity > product.stock:
            item.quantity = product.stock
        item.weight_price = weight_price
        item.save()
    else:
        item = CartItem.objects.create(
            cart=cart, product=product,
            weight_variant=weight_variant,
            weight_price=weight_price,
            quantity=quantity,
        )

    if is_ajax:
        return JsonResponse({
            'success': True,
            'message': f'محصول {product.title} به سبد خرید افزوده شد.',
            'cart_item_count': cart.item_count,
            'cart_subtotal': cart.subtotal,
        })

    messages.success(request, f'محصول {product.title} به سبد خرید افزوده شد.')
    return redirect(request.POST.get('next', 'orders:cart_detail'))


@require_POST
def cart_update(request, item_id):
    item = get_object_or_404(CartItem, id=item_id)
    cart = get_or_create_cart(request)
    if item.cart_id != cart.id:
        messages.error(request, 'دسترسی به این مورد نامعتبر است.')
        return redirect('orders:cart_detail')
    quantity = int(request.POST.get('quantity', 1) or 1)
    if quantity < 1:
        item.delete()
        messages.success(request, 'محصول از سبد خرید حذف شد.')
    else:
        if quantity > item.product.stock:
            quantity = item.product.stock
        item.quantity = quantity
        item.save()
        messages.success(request, 'تعداد محصول به‌روزرسانی شد.')
    return redirect('orders:cart_detail')


@require_POST
def cart_remove(request, item_id):
    item = get_object_or_404(CartItem, id=item_id)
    cart = get_or_create_cart(request)
    if item.cart_id == cart.id:
        item.delete()
        messages.success(request, 'محصول از سبد خرید حذف شد.')
    return redirect('orders:cart_detail')


def checkout(request):
    cart = get_or_create_cart(request)
    items = cart.items.select_related('product', 'weight_variant').all()
    if not items:
        messages.warning(request, 'سبد خرید شما خالی است.')
        return redirect('shop:product_list')

    addresses = []
    if request.user.is_authenticated:
        addresses = request.user.addresses.all()

    wallet_balance = 0
    if request.user.is_authenticated:
        from wallet.models import Wallet
        wallet, _ = Wallet.objects.get_or_create(user=request.user)
        wallet_balance = wallet.balance

    if request.method == 'POST':
        first_name = request.POST.get('first_name', '').strip()
        last_name = request.POST.get('last_name', '').strip()
        email = request.POST.get('email', '').strip()
        phone = request.POST.get('phone', '').strip()
        address = request.POST.get('address', '').strip()
        city = request.POST.get('city', '').strip()
        postal_code = request.POST.get('postal_code', '').strip()
        payment_method = request.POST.get('payment_method', 'online')

        if not all([first_name, last_name, email, phone, address]):
            messages.error(request, 'لطفاً تمام فیلدهای الزامی را پر کنید.')
            return render(request, 'orders/checkout.html', {
                'cart': cart, 'items': items, 'addresses': addresses,
                'shipping_cost': 0 if cart.subtotal >= 500000 else 45000,
                'form_data': {
                    'first_name': first_name, 'last_name': last_name, 'email': email,
                    'phone': phone, 'address': address, 'city': city,
                    'postal_code': postal_code,
                },
                'wallet_balance': wallet_balance,
            })

        subtotal = cart.subtotal
        shipping_cost = 0 if subtotal >= 500000 else 45000
        total_amount = subtotal + shipping_cost

        # Validate stock availability before creating the order
        for item in items:
            if item.product.stock < item.quantity:
                messages.error(
                    request,
                    f'موجودی محصول "{item.product.title}" کافی نیست (موجودی: {item.product.stock}).'
                )
                return render(request, 'orders/checkout.html', {
                    'cart': cart, 'items': items, 'addresses': addresses,
                    'shipping_cost': shipping_cost,
                    'form_data': {
                        'first_name': first_name, 'last_name': last_name, 'email': email,
                        'phone': phone, 'address': address, 'city': city,
                        'postal_code': postal_code,
                    },
                    'wallet_balance': wallet_balance,
                })

        try:
            with transaction.atomic():
                # Lock product rows to prevent concurrent overselling
                product_ids = [item.product.id for item in items]
                locked = {p.id: p for p in Product.objects.select_for_update().filter(id__in=product_ids)}

                order = Order.objects.create(
                    user=request.user if request.user.is_authenticated else None,
                    session_key=None if request.user.is_authenticated else cart.session_key,
                    order_number=f'TD{timezone.now().strftime("%Y%m%d%H%M%S")}{cart.id}',
                    first_name=first_name, last_name=last_name, email=email, phone=phone,
                    address=address, city=city, postal_code=postal_code,
                    payment_method=payment_method,
                    subtotal=subtotal, shipping_cost=shipping_cost,
                    discount_amount=0, total_amount=total_amount,
                    status='pending_payment', payment_status='pending',
                )

                for item in items:
                    product = locked[item.product.id]
                    if product.stock < item.quantity:
                        raise ValueError(f'موجودی محصول "{product.title}" کافی نیست.')
                    OrderItem.objects.create(
                        order=order, product=product,
                        weight_variant=item.weight_variant,
                        product_title=product.title,
                        weight_price=item.weight_price,
                        quantity=item.quantity,
                        price=item.unit_price,
                    )
                    product.stock -= item.quantity
                    product.save()

                # Process payment based on method
                if payment_method == 'cod':
                    order.status = 'preparing'
                    order.payment_status = 'pending'
                    gateway_response = 'پرداخت عند تحویل (نقدی هنگام تحویل) — در حالة آزمایشی'
                    success_msg = 'سفارش شما با موفقیت ثبت شد. پرداخت هنگام تحویل انجام خواهد شود.'
                elif payment_method == 'wallet':
                    # Pay from wallet balance
                    try:
                        pay_order_from_wallet(order, request.user)
                        # Update local order object so Payment record gets correct status
                        order.payment_status = 'success'
                        order.status = 'paid'
                        gateway_response = 'پرداخت از طریق کیف پول — در حالة آزمایشی'
                        success_msg = 'سفارش شما با موفقیت ثبت و از طریق کیف پول پرداخت شد.'
                    except ValidationError as e:
                        messages.error(request, str(e))
                        return render(request, 'orders/checkout.html', {
                            'cart': cart, 'items': items, 'addresses': addresses,
                            'shipping_cost': shipping_cost,
                            'form_data': {
                                'first_name': first_name, 'last_name': last_name, 'email': email,
                                'phone': phone, 'address': address, 'city': city,
                                'postal_code': postal_code,
                            },
                            'wallet_balance': wallet_balance,
                        })
                else:
                    # Online branch (unchanged behavior)
                    order.status = 'paid'
                    order.payment_status = 'success'
                    gateway_response = 'پرداخت با موفقیت انجام شد (حالت آزمایشی)'
                    success_msg = 'سفارش شما با موفقیت ثبت و پرداخت شد.'

                # For wallet, pay_order_from_wallet already saved the order with paid status.
                # For COD and online, we need to save the local order object's status changes.
                if payment_method != 'wallet':
                    order.save(update_fields=['status', 'payment_status'])

                Payment.objects.create(
                    order=order, amount=total_amount,
                    status=order.payment_status,
                    gateway_response=gateway_response,
                )

                # Clear cart
                cart.items.all().delete()
        except Exception as e:
            messages.error(request, f'خطا در ثبت سفارش: {e}')
            return render(request, 'orders/checkout.html', {
                'cart': cart, 'items': items, 'addresses': addresses,
                'shipping_cost': shipping_cost,
                'form_data': {
                    'first_name': first_name, 'last_name': last_name, 'email': email,
                    'phone': phone, 'address': address, 'city': city,
                    'postal_code': postal_code,
                },
                'wallet_balance': wallet_balance,
            })

        request.session['last_order_id'] = order.id
        messages.success(request, success_msg)
        return redirect('orders:order_success', order_number=order.order_number)

    # Pre-fill the form from the user's profile and default saved address
    # so the customer does not have to re-type everything at checkout.
    form_data = {}
    if request.user.is_authenticated:
        default_addr = addresses.filter(is_default=True).first() if addresses else None
        profile = getattr(request.user, 'profile', None)
        form_data = {
            'first_name': request.user.first_name,
            'last_name': request.user.last_name,
            'email': request.user.email,
            'phone': default_addr.phone if default_addr else request.user.phone,
            'address': default_addr.address if default_addr else (profile.address if profile else ''),
            'city': default_addr.city if default_addr else '',
            'postal_code': default_addr.postal_code if default_addr else '',
        }

    context = {
        'cart': cart, 'items': items, 'addresses': addresses,
        'shipping_cost': 0 if cart.subtotal >= 500000 else 45000,
        'form_data': form_data,
        'wallet_balance': wallet_balance,
    }
    return render(request, 'orders/checkout.html', context)


def order_success(request, order_number):
    order = get_object_or_404(Order, order_number=order_number)
    # Only owner can view
    if request.user.is_authenticated and order.user_id != request.user.id:
        messages.error(request, 'دسترسی به این سفارش برای شما امکان پذیر نیست.')
        return redirect('account:profile')
    if not request.user.is_authenticated and order.session_key != request.session.session_key:
        messages.error(request, 'دسترسی به این سفارش برای شما امکان پذیر نیست.')
        return redirect('shop:product_list')
    context = {'order': order}
    return render(request, 'orders/order_success.html', context)


@login_required
def order_list(request):
    orders = request.user.orders.prefetch_related('items__product').all()
    return render(request, 'orders/order_list.html', {'orders': orders})


@login_required
def order_detail(request, order_id):
    order = get_object_or_404(Order, id=order_id, user=request.user)
    try:
        order_status_index = order.status_flow_codes.index(order.status) + 1
    except ValueError:
        order_status_index = 0
    context = {
        'order': order,
        'order_status_index': order_status_index,
        'order_status_flow': order.status_flow,
    }
    return render(request, 'orders/order_detail.html', context)


@login_required
def order_review_add(request, order_id):
    """ثبت نظر و امتیاز برای محصولات سفارش تحویل داده شده"""
    order = get_object_or_404(Order, id=order_id, user=request.user)
    if order.status != 'delivered':
        messages.error(request, 'فقط می‌توانید برای سفارشات تحویل داده شده نظر دهید.')
        return redirect('orders:order_detail', order_id=order_id)

    if request.method == 'POST':
        for item in order.items.all():
            rating = request.POST.get(f'rating_{item.id}')
            comment = request.POST.get(f'comment_{item.id}', '').strip()
            if rating:
                rating = max(1, min(5, int(rating)))
                ProductReview.objects.update_or_create(
                    product=item.product,
                    user=request.user,
                    defaults={
                        'name': request.user.get_full_name(),
                        'rating': rating,
                        'comment': comment,
                        'is_approved': False,
                    },
                )
        messages.success(request, 'نظر و امتیاز شما با موفقیت ثبت شد.')
        return redirect('orders:order_detail', order_id=order_id)

    return redirect('orders:order_detail', order_id=order_id)

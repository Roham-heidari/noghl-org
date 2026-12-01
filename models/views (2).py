import uuid

from django.shortcuts import render, redirect, get_object_or_404
from django.contrib.auth.decorators import login_required
from django.contrib import messages
from django.db import transaction
from django.urls import reverse
from django.utils import timezone

from orders.models import Order, OrderItem
from account.models import User
from management.models import Notification

from .models import (
    Wallet, WalletTransaction, ReturnRequest, ReturnRequestImage,
    ReturnStatusHistory, ReturnPickup, ReturnInspection, ReturnedProduct,
    RefundTransaction,
)
from .services import (
    refund_cancellation, create_return_request, decide_return_request,
    schedule_pickup, update_pickup_status, submit_inspection,
    restock_returned_product, validate_images, notify,
    charge_wallet, pay_order_from_wallet,
)


# ============================================================================
# Customer: Wallet
# ============================================================================

@login_required
def wallet_detail(request):
    """خ페ی کیف پول مشتری: موجودی و تراکنش‌های اخیر"""
    wallet, _ = Wallet.objects.get_or_create(user=request.user)
    transactions = wallet.transactions.select_related('related_order').all()[:30]

    context = {
        'wallet': wallet,
        'transactions': transactions,
    }
    return render(request, 'wallet/wallet_detail.html', context)


@login_required
def wallet_charge(request):
    """شارژ کیف پول توسط مشتری (افزودن موجودی) — شبیه‌سازی، بدون درگاه پرداخت واقعی"""
    wallet, _ = Wallet.objects.get_or_create(user=request.user)

    if request.method == 'POST':
        amount_str = request.POST.get('amount', '').strip()
        try:
            amount = int(amount_str)
        except (ValueError, TypeError):
            messages.error(request, 'مبلغ وارد شده نامعتبر است.')
            return redirect('wallet:wallet_charge')

        if amount < 10000:
            messages.error(request, 'حداقل مبلغ شارژ ۱۰,۰۰۰ تومان است.')
            return redirect('wallet:wallet_charge')

        try:
            with transaction.atomic():
                charge_wallet(
                    wallet, amount,
                    f'شارژ کیف پول توسط مشتری — {amount:,} تومان',
                )
            messages.success(
                request,
                f'مبلغ {amount:,} تومان با موفقیت به کیف پول شما اضافه شد.'
            )
            return redirect('wallet:wallet_detail')
        except Exception as e:
            messages.error(request, f'خطا در شارژ کیف پول: {e}')

    context = {
        'wallet': wallet,
    }
    return render(request, 'wallet/wallet_charge.html', context)


@login_required
def wallet_payment(request, order_id):
    """پرداخت سفارش از طریق کیف پول مشتری"""
    order = get_object_or_404(Order, pk=order_id, user=request.user)

    if request.method != 'POST':
        messages.error(request, 'درخواست نامعتبر است.')
        return redirect('orders:order_detail', order_id=order.pk)

    if order.payment_status == 'success':
        messages.error(request, 'این سفارش قبلاً پرداخت شده است.')
        return redirect('orders:order_detail', order_id=order.pk)

    try:
        with transaction.atomic():
            pay_order_from_wallet(order, request.user)
        messages.success(
            request,
            f'سفرارش {order.order_number} با مبلغ {order.total_amount:,} تومان از طریق کیف پول پرداخت شد.'
        )
        return redirect('wallet:wallet_detail')
    except Exception as e:
        messages.error(request, f'خطا در پرداخت از طریق کیف پول: {e}')
        return redirect('orders:order_detail', order_id=order.pk)


# ============================================================================
# Customer: Order Cancellation
# ============================================================================

@login_required
def order_cancel(request, order_id):
    """لغو سفارش (پیش از تحویل) و استرداد"""
    order = get_object_or_404(Order, pk=order_id, user=request.user)

    if order.status == 'cancelled':
        messages.info(request, 'این سفارش قبلاً لغو شده است.')
        return redirect('wallet:wallet_detail')

    if request.method == 'POST':
        reason = request.POST.get('reason', '').strip()
        idempotency_key = request.POST.get('idempotency_key') or uuid.uuid4()

        try:
            with transaction.atomic():
                cancellation, refund_tx = refund_cancellation(
                    order, request.user, reason=reason,
                    initiated_by=request.user,
                    idempotency_key=idempotency_key,
                )
            messages.success(
                request,
                f'سفارش {order.order_number} لغو شد و مبلغ {cancellation.refund_amount:,} تومان به کیف پول شما واپس آمد.'
            )
            return redirect('wallet:wallet_detail')
        except Exception as e:
            messages.error(request, f'خطا در لغو سفارش: {e}')

    context = {
        'order': order,
        'eligible_amount': sum(item.line_total for item in order.items.all()),
    }
    return render(request, 'wallet/order_cancel.html', context)


# ============================================================================
# Customer: Return Request
# ============================================================================

@login_required
def return_request_create(request, order_id):
    """ثبت درخواست مرجوعی محصول (فقط برای سفارشات تحویل داده شده)"""
    order = get_object_or_404(Order, pk=order_id, user=request.user)

    if order.status != 'delivered':
        messages.error(request, 'فقط سفارشات تحویل داده شده قابل مرجوعی هستند.')
        return redirect('orders:order_detail', order_id=order.pk)

    items = order.items.filter(status='active')
    addresses = request.user.addresses.all()

    if request.method == 'POST':
        order_item_id = request.POST.get('order_item')
        reason = request.POST.get('reason', '').strip()
        description = request.POST.get('description', '').strip()
        pickup_address = request.POST.get('pickup_address', '').strip()
        pickup_phone = request.POST.get('pickup_phone', '').strip()
        images = request.FILES.getlist('images')

        order_item = get_object_or_404(OrderItem, pk=order_item_id, order=order)

        if not reason or not description or not pickup_address or not pickup_phone:
            messages.error(request, 'لطفاً تمام فیلدها را پر کنید.')
        else:
            try:
                with transaction.atomic():
                    rr = create_return_request(
                        customer=request.user, order=order, order_item=order_item,
                        reason=reason, description=description,
                        pickup_address=pickup_address, pickup_phone=pickup_phone,
                        images=images,
                    )
                messages.success(request, 'درخواست مرجوعی شما با موفقیت ثبت شد و در انتظار بررسی مدیر است.')
                return redirect('wallet:return_tracking_detail', pk=rr.pk)
            except Exception as e:
                messages.error(request, f'خطا در ثبت درخواست مرجوعی: {e}')

    context = {
        'order': order,
        'items': items,
        'addresses': addresses,
        'reason_choices': ReturnRequest.REASON_CHOICES,
    }
    return render(request, 'wallet/return_form.html', context)


@login_required
def return_tracking_list(request):
    """لیست درخواست‌های مرجوعی مشتری"""
    returns = ReturnRequest.objects.filter(
        customer=request.user
    ).select_related('order', 'order_item').prefetch_related('images').order_by('-created_at')

    context = {'returns': returns}
    return render(request, 'wallet/return_tracking_list.html', context)


@login_required
def return_tracking_detail(request, pk):
    """جزئیات درخواست مرجوعی با Timeline"""
    rr = get_object_or_404(ReturnRequest, pk=pk, customer=request.user)
    history = rr.status_history.all()
    pickup = getattr(rr, 'pickup', None)
    inspection = getattr(rr, 'inspection', None)
    returned_product = getattr(rr, 'returned_product', None)

    _STATUS_ORDER = [
        'pending_review', 'pickup_scheduled', 'picked_up', 'received',
        'under_inspection', 'refunded', 'rejected',
    ]
    try:
        step_index = _STATUS_ORDER.index(rr.status)
    except ValueError:
        step_index = 0

    context = {
        'rr': rr,
        'history': history,
        'pickup': pickup,
        'inspection': inspection,
        'returned_product': returned_product,
        'step_index': step_index,
        'status_steps': [
            ('pending_review', 'در انتظار بررسی'),
            ('pickup_scheduled', 'زمان‌بندی دریافت'),
            ('picked_up', 'دریافت شده'),
            ('received', 'دریافت در انبار'),
            ('under_inspection', 'بازبینی نهایی'),
            ('refunded', 'استرداده شد'),
            ('rejected', 'رد شده'),
        ],
    }
    return render(request, 'wallet/return_tracking_detail.html', context)


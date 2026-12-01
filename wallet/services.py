import uuid
from django.db import transaction
from django.db.models import Sum, F, Q
from django.utils import timezone
from django.core.exceptions import ValidationError
from django.conf import settings

from orders.models import Order, OrderItem
from shop.models import Product
from account.models import User
from management.models import Notification

from .models import (
    Wallet, WalletTransaction, RefundTransaction, OrderCancellation,
    ReturnRequest, ReturnRequestImage, ReturnStatusHistory, ReturnPickup,
    ReturnPickupAttempt, ReturnInspection, InspectionImage, ReturnedProduct,
    InventoryMovement, FinancialAuditLog, RefundPolicy,
)

# ---------------------------------------------------------------------------
# Image validation (content-based, never trust extension / MIME)
# ---------------------------------------------------------------------------

MAX_IMAGE_SIZE = 5 * 1024 * 1024  # 5 MB
MAX_IMAGES_PER_REQUEST = 5

IMAGE_SIGNATURES = {
    b'\xff\xd8\xff': 'jpeg',
    b'\x89PNG\r\n\x1a\n': 'png',
    b'RIFF': 'webp',  # checked further below
}


def validate_image_file(uploaded_file):
    """Validate an uploaded image by content signature, not extension/MIME."""
    errors = []
    if uploaded_file is None:
        return None, errors

    if uploaded_file.size > MAX_IMAGE_SIZE:
        errors.append(f'فرآیند {uploaded_file.name} بیش از ۵ مگابایت است.')
        return None, errors

    header = uploaded_file.read(16)
    uploaded_file.seek(0)

    ext = None
    for sig, name in IMAGE_SIGNATURES.items():
        if header.startswith(sig):
            ext = name
            break
    # WEBP needs a deeper check: RIFF....WEBP
    if ext == 'webp':
        uploaded_file.seek(0)
        riff_header = uploaded_file.read(12)
        uploaded_file.seek(0)
        if riff_header[0:4] == b'RIFF' and riff_header[8:12] == b'WEBP':
            ext = 'webp'
        else:
            ext = None

    if ext is None:
        errors.append(f'فرآیند {uploaded_file.name} فایل تصویر معتبر نیست (فقط JPEG/PNG/WEBP).')
    return ext, errors


def validate_images(uploaded_files):
    """Validate a list of uploaded images (count + each file)."""
    errors = []
    if not uploaded_files:
        return errors
    if len(uploaded_files) > MAX_IMAGES_PER_REQUEST:
        errors.append(f'حداکثر {MAX_IMAGES_PER_REQUEST} تصویر قابل آپلود است.')
        return errors
    for f in uploaded_files:
        _, errs = validate_image_file(f)
        errors.extend(errs)
    return errors


# ---------------------------------------------------------------------------
# Notification helper
# ---------------------------------------------------------------------------

def notify(user, title, message, link=''):
    """Create a Notification for a user (reuses the existing Notification model)."""
    return Notification.objects.create(
        user=user, title=title, message=message, link=link
    )


# ---------------------------------------------------------------------------
# Financial audit log (append-only)
# ---------------------------------------------------------------------------

def _write_audit_log(*, user, related_order=None, related_order_item=None,
                     related_return_request=None, transaction_type, original_amount,
                     refunded_amount, previous_balance, new_balance, reason,
                     initiated_by=None, status='completed'):
    """Append a single, immutable FinancialAuditLog record."""
    return FinancialAuditLog.objects.create(
        user=user,
        related_order=related_order,
        related_order_item=related_order_item,
        related_refund_request=related_return_request,
        transaction_type=transaction_type,
        original_amount=original_amount,
        refunded_amount=refunded_amount,
        previous_balance=previous_balance,
        new_balance=new_balance,
        reason=reason,
        initiated_by=initiated_by or user,
        status=status,
    )


# ---------------------------------------------------------------------------
# Wallet credit / debit
# ---------------------------------------------------------------------------

def credit_wallet(wallet, amount, type_, description, related_order=None,
                  related_return_request=None, status='completed'):
    """Credit wallet balance atomically. Only call when a refund truly completes."""
    if amount <= 0:
        raise ValidationError('مبلغ برداشت باید عدد مثبت باشد.')

    with transaction.atomic():
        wallet = Wallet.objects.select_for_update().get(pk=wallet.pk)
        previous_balance = wallet.balance
        wallet.balance = F('balance') + amount
        wallet.save(update_fields=['balance', 'updated_at'])
        wallet.refresh_from_db(fields=['balance'])

        tx = WalletTransaction.objects.create(
            wallet=wallet,
            type=type_,
            status=status,
            amount=amount,
            balance_before=previous_balance,
            balance_after=wallet.balance,
            description=description,
            related_order=related_order,
            related_return_request=related_return_request,
        )

        _write_audit_log(
            user=wallet.user,
            related_order=related_order,
            related_return_request=related_return_request,
            transaction_type=type_,
            original_amount=amount,
            refunded_amount=amount,
            previous_balance=previous_balance,
            new_balance=wallet.balance,
            reason=description,
            status=status,
        )
        return tx


def debit_wallet(wallet, amount, type_, description, related_order=None,
                 related_return_request=None):
    """Debit wallet balance atomically with negative-balance protection."""
    if amount <= 0:
        raise ValidationError('مبلغ کسر باید عدد مثبت باشد.')

    with transaction.atomic():
        wallet = Wallet.objects.select_for_update().get(pk=wallet.pk)
        if wallet.balance < amount:
            raise ValidationError('موجودی کیف پول کافی نیست.')
        previous_balance = wallet.balance
        wallet.balance = F('balance') - amount
        wallet.save(update_fields=['balance', 'updated_at'])
        wallet.refresh_from_db(fields=['balance'])

        tx = WalletTransaction.objects.create(
            wallet=wallet,
            type=type_,
            status='completed',
            amount=amount,
            balance_before=previous_balance,
            balance_after=wallet.balance,
            description=description,
            related_order=related_order,
            related_return_request=related_return_request,
        )

        _write_audit_log(
            user=wallet.user,
            related_order=related_order,
            related_return_request=related_return_request,
            transaction_type=type_,
            original_amount=amount,
            refunded_amount=0,
            previous_balance=previous_balance,
            new_balance=wallet.balance,
            reason=description,
            status='completed',
        )
        return tx


# ---------------------------------------------------------------------------
# Wallet charge (customer deposit) and wallet payment (buy from wallet)
# ---------------------------------------------------------------------------

def charge_wallet(wallet, amount, description, related_order=None):
    """
    Credit wallet from a customer-initiated deposit/charge.
    Simulation — no real payment gateway. Amount is added to balance.
    """
    if amount <= 0:
        raise ValidationError('مبلغ شارژ باید عدد مثبت باشد.')

    with transaction.atomic():
        wallet = Wallet.objects.select_for_update().get(pk=wallet.pk)
        previous_balance = wallet.balance
        wallet.balance = F('balance') + amount
        wallet.save(update_fields=['balance', 'updated_at'])
        wallet.refresh_from_db(fields=['balance'])

        tx = WalletTransaction.objects.create(
            wallet=wallet,
            type='wallet_charge',
            status='completed',
            amount=amount,
            balance_before=previous_balance,
            balance_after=wallet.balance,
            description=description,
            related_order=related_order,
        )

        _write_audit_log(
            user=wallet.user,
            related_order=related_order,
            transaction_type='wallet_charge',
            original_amount=amount,
            refunded_amount=0,
            previous_balance=previous_balance,
            new_balance=wallet.balance,
            reason=description,
            status='completed',
        )
        return tx


def pay_order_from_wallet(order, customer):
    """
    Pay for an order using wallet balance.
    Debits the wallet, creates a wallet_payment transaction, and marks the order as paid.
    Server-side validation only — never trusts frontend amounts.
    """
    total = order.total_amount

    with transaction.atomic():
        order = Order.objects.select_for_update().get(pk=order.pk)
        if order.payment_status == 'success':
            raise ValidationError('این سفارش قبلاً پرداخت شده است.')

        wallet = Wallet.objects.select_for_update().get(user=customer)
        if wallet.balance < total:
            raise ValidationError('موجودی کیف پول کافی نیست برای پرداخت این سفارش.')

        previous_balance = wallet.balance
        wallet.balance = F('balance') - total
        wallet.save(update_fields=['balance', 'updated_at'])
        wallet.refresh_from_db(fields=['balance'])

        tx = WalletTransaction.objects.create(
            wallet=wallet,
            type='wallet_payment',
            status='completed',
            amount=total,
            balance_before=previous_balance,
            balance_after=wallet.balance,
            description=f'پرداخت سفارش {order.order_number} از طریق کیف پول',
            related_order=order,
        )

        order.payment_status = 'success'
        if order.status == 'pending_payment':
            order.status = 'paid'
        order.save(update_fields=['payment_status', 'status', 'updated_at'])

        _write_audit_log(
            user=customer,
            related_order=order,
            transaction_type='wallet_payment',
            original_amount=total,
            refunded_amount=0,
            previous_balance=previous_balance,
            new_balance=wallet.balance,
            reason=f'پرداخت سفارش {order.order_number} از طریق کیف پول',
            status='completed',
        )

        notify(
            customer,
            f'پرداخت سفارش {order.order_number}',
            f'مبلغ {total:,} تومان از והת شما کسر شد و سفارش شما پرداخت شد.',
            link=order.get_absolute_url(),
        )

        return tx


# ---------------------------------------------------------------------------
# Order Cancellation (pre-delivery)
# ---------------------------------------------------------------------------

def _cancellation_refund_percent(order, policy):
    if order.status == 'preparing':
        return policy.processing_cancellation_percent
    if order.status == 'shipped':
        return policy.shipped_cancellation_percent
    return 0


def refund_cancellation(order, customer, reason='', initiated_by=None,
                        idempotency_key=None):
    """
    Cancel a pre-delivery order and refund the eligible percentage.
    Idempotent: pass the same idempotency_key to retry safely.
    """
    initiated_by = initiated_by or customer

    with transaction.atomic():
        order = Order.objects.select_for_update().get(pk=order.pk)

        # Idempotency: return existing refund if already processed.
        # Checked *before* the cancelled-status guard so a retry with the same key
        # (after the order is already cancelled) still returns the same result.
        if idempotency_key:
            existing = RefundTransaction.objects.filter(
                idempotency_key=idempotency_key, type='cancellation'
            ).first()
            if existing is not None:
                return existing.cancellation, existing

        if order.status == 'cancelled':
            raise ValidationError('این سفارش قبلاً لغو شده است.')
        if order.status not in ('pending_payment', 'paid', 'preparing', 'shipped'):
            raise ValidationError('فقط سفارشات در حالت پرداخت/پرداخت شده/آماده‌سازی/ارسال شده قابل لغو هستند.')

        policy = RefundPolicy.get_active()
        eligible_amount = sum(item.line_total for item in order.items.all())
        pct = _cancellation_refund_percent(order, policy)
        refund_amount = eligible_amount * pct // 100

        key = idempotency_key or uuid.uuid4()

        refund_tx = RefundTransaction.objects.create(
            idempotency_key=key,
            status='processing',
            type='cancellation',
            original_amount=eligible_amount,
            refunded_amount=refund_amount,
            reason=reason or 'لغو سفارش توسط مشتری',
            related_order=order,
            policy_version=policy.version,
            initiated_by=initiated_by,
        )

        try:
            cancellation = OrderCancellation.objects.create(
                order=order,
                customer=customer,
                refund_percentage=pct,
                eligible_amount=eligible_amount,
                refund_amount=refund_amount,
                status='processing',
                reason=reason,
                processed_by=initiated_by,
            )

            wallet = Wallet.objects.select_for_update().get(user=customer)
            previous_balance = wallet.balance

            # Credit wallet ONLY when refund completes.
            wallet_tx = credit_wallet(
                wallet, refund_amount, 'refund_cancellation',
                f'استرداد لغو سفارش {order.order_number}',
                related_order=order,
            )

            refund_tx.status = 'completed'
            refund_tx.refunded_amount = refund_amount
            refund_tx.completed_at = timezone.now()
            refund_tx.wallet_transaction = wallet_tx
            refund_tx.save()

            cancellation.status = 'completed'
            cancellation.refund_transaction = refund_tx
            cancellation.processed_at = timezone.now()
            cancellation.save()

            order.status = 'cancelled'
            order.save(update_fields=['status', 'updated_at'])

            _write_audit_log(
                user=customer, related_order=order,
                transaction_type='refund_cancellation',
                original_amount=eligible_amount,
                refunded_amount=refund_amount,
                previous_balance=previous_balance,
                new_balance=wallet.balance,
                reason=refund_tx.reason,
                initiated_by=initiated_by,
                status='completed',
            )

            notify(
                customer,
                f'لغو سفارش {order.order_number}',
                f'سفرارش شما لغو شد و مبلغ {refund_amount:,} تومان به کیف پول شما واپس گردید.',
                link=order.get_absolute_url(),
            )

            return cancellation, refund_tx

        except Exception:
            refund_tx.status = 'failed'
            refund_tx.failure_reason = 'خطا در به‌روزرسانی موجودی کیف پول'
            refund_tx.save()
            raise


# ---------------------------------------------------------------------------
# Return Request
# ---------------------------------------------------------------------------

def create_return_request(customer, order, order_item, reason, description,
                          pickup_address, pickup_phone, images=None):
    """Submit a return request (only for delivered orders, one active per order_item)."""
    images = images or []

    img_errors = validate_images(images)
    if img_errors:
        raise ValidationError(img_errors)

    with transaction.atomic():
        order = Order.objects.select_for_update().get(pk=order.pk)
        order_item = OrderItem.objects.select_for_update().get(pk=order_item.pk)

        if order.status != 'delivered':
            raise ValidationError('فقط سفارشات تحویل داده شده قابل مرجوعی هستند.')
        if order_item.order_id != order.pk:
            raise ValidationError('مورد سفارش متعلق به این سفارش نیست.')

        active_statuses = [
            'pending_review', 'approved', 'pickup_scheduled', 'courier_assigned',
            'pickup_in_progress', 'picked_up', 'pickup_failed', 'rescheduled',
            'received', 'under_inspection',
        ]
        exists = ReturnRequest.objects.filter(
            order_item=order_item, status__in=active_statuses
        ).exists()
        if exists:
            raise ValidationError('برای این محصول قبلاً یک درخواست مرجوعی فعال وجود دارد.')

        return_request = ReturnRequest.objects.create(
            customer=customer,
            order=order,
            order_item=order_item,
            reason=reason,
            description=description,
            pickup_address=pickup_address,
            pickup_phone=pickup_phone,
            status='pending_review',
        )

        for f in images:
            ReturnRequestImage.objects.create(return_request=return_request, image=f)

        ReturnStatusHistory.objects.create(
            return_request=return_request,
            from_status='',
            to_status='pending_review',
            changed_by=customer,
            note='درخواست مرجوعی ثبت شد',
        )

        notify(
            customer,
            'درخواست مرجوعی ثبت شد',
            f'درخواست مرجوعی برای «{order_item.product_title}» در سفارش {order.order_number} ثبت شد و در انتظار بررسی است.',
            link=f'/wallet/returns/{return_request.pk}/',
        )

        return return_request


def decide_return_request(return_request, manager, approve, note='',
                          customer_message=''):
    """Approve or reject a return request."""
    with transaction.atomic():
        rr = ReturnRequest.objects.select_for_update().get(pk=return_request.pk)
        old_status = rr.status

        if approve:
            rr.status = 'approved'
            rr.admin_note = note
            rr.customer_message = customer_message
            rr.reviewed_by = manager
            rr.reviewed_at = timezone.now()
            rr.save()

            ReturnStatusHistory.objects.create(
                return_request=rr, from_status=old_status, to_status='approved',
                changed_by=manager, note=note or 'درخواست مرجوعی تایید شد',
            )

            notify(
                rr.customer,
                'درخواست مرجوعی تایید شد',
                customer_message or f'درخواست مرجوعی شما برای سفارش {rr.order.order_number} تایید شد.',
                link=f'/wallet/returns/{rr.pk}/',
            )
        else:
            rr.status = 'rejected'
            rr.rejection_reason = note
            rr.admin_note = note
            rr.customer_message = customer_message
            rr.reviewed_by = manager
            rr.reviewed_at = timezone.now()
            rr.save()

            ReturnStatusHistory.objects.create(
                return_request=rr, from_status=old_status, to_status='rejected',
                changed_by=manager, note=note or 'درخواست مرجوعی رد شد',
            )

            notify(
                rr.customer,
                'درخواست مرجوعی رد شد',
                customer_message or f'درخواست مرجوعی شما برای سفارش {rr.order.order_number} رد شد.',
                link=f'/wallet/returns/{rr.pk}/',
            )

        return rr


# ---------------------------------------------------------------------------
# Courier / Pickup
# ---------------------------------------------------------------------------

PICKUP_STATUS_ORDER = [
    'not_scheduled', 'scheduled', 'courier_assigned', 'pickup_in_progress',
    'picked_up', 'pickup_failed', 'rescheduled', 'delivered_to_warehouse',
]


def schedule_pickup(return_request, manager, courier_name, courier_phone,
                    pickup_date, pickup_time, address, phone, instructions=''):
    """Schedule / assign a courier pickup for an approved return."""
    with transaction.atomic():
        rr = ReturnRequest.objects.select_for_update().get(pk=return_request.pk)
        if rr.status != 'approved':
            raise ValidationError('فقط درخواست‌های تایید شده قابل دریافت هستند.')

        pickup, created = ReturnPickup.objects.get_or_create(
            return_request=rr,
            defaults=dict(
                courier_name=courier_name, courier_phone=courier_phone,
                pickup_date=pickup_date, pickup_time=pickup_time,
                address=address, phone=phone, status='scheduled',
                instructions=instructions,
            ),
        )
        if not created:
            pickup.courier_name = courier_name
            pickup.courier_phone = courier_phone
            pickup.pickup_date = pickup_date
            pickup.pickup_time = pickup_time
            pickup.address = address
            pickup.phone = phone
            pickup.instructions = instructions
            pickup.status = 'scheduled'
            pickup.failed_reason = ''
            pickup.save()

        rr.status = 'pickup_scheduled'
        rr.save(update_fields=['status', 'updated_at'])

        ReturnStatusHistory.objects.create(
            return_request=rr, from_status='approved', to_status='pickup_scheduled',
            changed_by=manager, note='دریافت توسط کورییه زمان‌بندی شد',
        )

        attempt_num = (pickup.attempts.aggregate(m=Sum('attempt_number'))['m'] or 0) + 1
        ReturnPickupAttempt.objects.create(
            pickup=pickup, attempt_number=attempt_num, status='scheduled',
            notes='دریافت زمان‌بندی شد',
        )

        notify(
            rr.customer,
            'دریافت مرجوعی زمان‌بندی شد',
            f'دریافت محصول مرجوعی در تاریخ {pickup_date} ساعت {pickup_time} تنظیم شد.',
            link=f'/wallet/returns/{rr.pk}/',
        )

        return pickup


def update_pickup_status(pickup, status, manager=None, failed_reason='',
                         notes='', attempt_number=None):
    """Update pickup status and record an attempt in history."""
    valid = [c for c, _ in ReturnPickup.STATUS_CHOICES]
    if status not in valid:
        raise ValidationError('وضعیت دریافت نامعتبر است.')

    with transaction.atomic():
        p = ReturnPickup.objects.select_for_update().get(pk=pickup.pk)
        old_status = p.status
        p.status = status
        if failed_reason:
            p.failed_reason = failed_reason
        if notes:
            p.instructions = (p.instructions or '') + '\n' + notes
        p.save()

        rr = p.return_request
        # Mirror key statuses to the return request.
        status_map = {
            'picked_up': 'picked_up',
            'delivered_to_warehouse': 'received',
            'pickup_failed': 'pickup_failed',
        }
        if status in status_map:
            rr.status = status_map[status]
            rr.save(update_fields=['status', 'updated_at'])
            ReturnStatusHistory.objects.create(
                return_request=rr, from_status=old_status, to_status=rr.status,
                changed_by=manager, note=notes or f'وضعیت دریافت تغییر یافت به {p.get_status_display()}',
            )

        attempt_num = attempt_number
        if attempt_num is None:
            attempt_num = (p.attempts.aggregate(m=Sum('attempt_number'))['m'] or 0) + 1
        ReturnPickupAttempt.objects.create(
            pickup=p, attempt_number=attempt_num, status=status,
            reason=failed_reason, notes=notes,
        )

        if status == 'pickup_failed' and failed_reason:
            notify(
                rr.customer,
                'دریافت مرجوعی ناموفق بود',
                f'دریافت محصول مرجوعی ناموفق بود: {failed_reason}',
                link=f'/wallet/returns/{rr.pk}/',
            )

        return p


# ---------------------------------------------------------------------------
# Inspection
# ---------------------------------------------------------------------------

def submit_inspection(return_request, inspector, result, notes, images=None):
    """Final warehouse inspection. Approved → credit wallet 100% & refunded."""
    images = images or []

    with transaction.atomic():
        rr = ReturnRequest.objects.select_for_update().get(pk=return_request.pk)
        if rr.status not in ('received', 'under_inspection'):
            raise ValidationError('فقط درخواست‌های دریافت شده قابل بازبینی نهایی هستند.')

        rr.status = 'under_inspection'
        rr.inspected_by = inspector
        rr.inspected_at = timezone.now()
        rr.save(update_fields=['status', 'inspected_by', 'inspected_at', 'updated_at'])

        inspection = ReturnInspection.objects.create(
            return_request=rr, inspector=inspector,
            result=result, notes=notes,
        )
        for f in images:
            InspectionImage.objects.create(inspection=inspection, image=f)

        if result == 'approved':
            order_item = rr.order_item
            refund_amount = order_item.line_total
            policy = RefundPolicy.get_active()
            if not policy.discounts_affect_refund:
                refund_amount = order_item.line_total
            refund_amount = refund_amount * policy.approved_return_percent // 100

            refund_tx = RefundTransaction.objects.create(
                idempotency_key=uuid.uuid4(),
                status='processing',
                type='return',
                original_amount=order_item.line_total,
                refunded_amount=refund_amount,
                reason='استرداد مرجوعی پس از بازبینی تایید شده',
                related_order=rr.order,
                related_order_item=order_item,
                related_return_request=rr,
                policy_version=policy.version,
                initiated_by=inspector,
            )

            wallet = Wallet.objects.select_for_update().get(user=rr.customer)
            previous_balance = wallet.balance

            wallet_tx = credit_wallet(
                wallet, refund_amount, 'refund_return',
                f'استرداد مرجوعی «{order_item.product_title}» سفارش {rr.order.order_number}',
                related_order=rr.order,
                related_return_request=rr,
            )

            refund_tx.status = 'completed'
            refund_tx.refunded_amount = refund_amount
            refund_tx.completed_at = timezone.now()
            refund_tx.wallet_transaction = wallet_tx
            refund_tx.save()

            rr.status = 'refunded'
            rr.refund_amount = refund_amount
            rr.wallet_transaction = wallet_tx
            rr.inspected_at = timezone.now()
            rr.save()

            order_item.status = 'returned'
            order_item.save(update_fields=['status'])

            ReturnedProduct.objects.create(
                return_request=rr,
                product=order_item.product,
                order=rr.order,
                customer=rr.customer,
                product_title=order_item.product_title,
                product_weight='',
                quantity=order_item.quantity,
                refund_amount=refund_amount,
                condition='awaiting_inspection',
                responsible_manager=inspector,
            )

            _write_audit_log(
                user=rr.customer, related_order=rr.order,
                related_order_item=order_item, related_return_request=rr,
                transaction_type='refund_return',
                original_amount=order_item.line_total,
                refunded_amount=refund_amount,
                previous_balance=previous_balance,
                new_balance=wallet.balance,
                reason=refund_tx.reason,
                initiated_by=inspector,
                status='completed',
            )

            notify(
                rr.customer,
                'استرداد مرجوعی تکمیل شد',
                f'مبلغ {refund_amount:,} تومان برای مرجوعی «{order_item.product_title}» به کیف پول شما واپس گردید.',
                link=f'/wallet/returns/{rr.pk}/',
            )
        else:
            rr.status = 'rejected'
            rr.rejection_reason = notes
            rr.save(update_fields=['status', 'rejection_reason', 'updated_at'])

            notify(
                rr.customer,
                'بازبینی مرجوعی رد شد',
                f'بازبینی نهایی محصول مرجوعی در سفارش {rr.order.order_number} تایید نشد.',
                link=f'/wallet/returns/{rr.pk}/',
            )

        ReturnStatusHistory.objects.create(
            return_request=rr, from_status=rr.status, to_status=rr.status,
            changed_by=inspector, note=notes,
        )

        return inspection


# ---------------------------------------------------------------------------
# Restock / Inventory
# ---------------------------------------------------------------------------

def restock_returned_product(returned_product, manager):
    """
    Restock a resalable returned product to inventory.
    Only resalable products may be restocked; requires explicit authorization.
    """
    with transaction.atomic():
        rp = ReturnedProduct.objects.select_for_update().get(pk=returned_product.pk)
        if rp.restocked:
            raise ValidationError('این محصول قبلاً به انبار zurück گردیده است.')
        if rp.condition != 'resalable':
            raise ValidationError('فقط محصولات قابل فروش دوباره قابل بازگشت به انبار هستند.')

        product = rp.product
        if product is None:
            raise ValidationError('محصول مرجوعی به محصول اصلی متصل نشده است.')

        previous_stock = product.stock
        product.stock = F('stock') + rp.quantity
        product.save(update_fields=['stock', 'updated_at'])
        product.refresh_from_db(fields=['stock'])

        InventoryMovement.objects.create(
            product=product,
            movement_type='in',
            quantity=rp.quantity,
            stock_before=previous_stock,
            stock_after=product.stock,
            reason=f'بازگشت محصول مرجوعی قابل فروش (درخواست #{rp.return_request_id})',
            related_return_request=rp.return_request,
            related_returned_product=rp,
            user=manager,
        )

        rp.restocked = True
        rp.restocked_by = manager
        rp.restocked_at = timezone.now()
        rp.save(update_fields=['restocked', 'restocked_by', 'restocked_at'])

        return rp

"""Render route fixtures for the browser audit using an isolated in-memory database.

Run from the project root: python scripts/responsive_fixtures.py
No project database or media files are modified.
"""
import json
import os
import sys
from datetime import date
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
os.environ.setdefault('DJANGO_SETTINGS_MODULE', 'noghl.settings')
os.environ.setdefault('DJANGO_SECRET_KEY', 'responsive-audit-local-only')

from django.conf import settings

settings.DATABASES = {'default': {'ENGINE': 'django.db.backends.sqlite3', 'NAME': ':memory:'}}
settings.DEBUG = True
settings.SECURE_SSL_REDIRECT = False
settings.ALLOWED_HOSTS = ['testserver', '127.0.0.1', 'localhost']

import django
django.setup()

from django.core.management import call_command
from django.test import Client
from django.urls import reverse
from django.utils import timezone
from account.models import User, UserProfile
from shop.models import Category, Product, ProductImage, ProductWeightVariant, ProductReview
from orders.models import Cart, CartItem, Order, OrderItem, ShippingAddress, ContactMessage
from wallet.models import (Wallet, WalletTransaction, ReturnRequest, ReturnRequestImage,
                           ReturnStatusHistory, ReturnPickup, ReturnInspection, ReturnedProduct,
                           OrderCancellation, RefundPolicy)
from management.models import Notification

call_command('migrate', verbosity=0)
out = ROOT / '.responsive-qa'
(out / 'pages').mkdir(parents=True, exist_ok=True)

customer = User.objects.create_user('آزمایش', 'واکنش‌گرایی', 'responsive@example.test',
                                   'responsive', 'local-fixture', '09123456789', date(1990, 1, 1))
manager = User.objects.create_user('مدیر', 'فروشگاه', 'manager@example.test',
                                  'manager', 'local-fixture', '09123456788', date(1990, 1, 1))
manager.role = 'manager'
manager.save()
UserProfile.objects.get_or_create(user=customer)
address = ShippingAddress.objects.create(user=customer, title='منزل', recipient=customer.get_full_name(),
                                        phone=customer.phone, city='ارومیه', postal_code='1234567890',
                                        address='خیابان اصلی، ساختمان آزمایشی، طبقه دوم، واحد ۱۲', is_default=True)
products = []
for i, (slug, title) in enumerate([('noghl', 'نقل'), ('halva', 'حلوا'), ('lokom', 'باسلوق'), ('araqiat', 'عرقیات گیاهی')]):
    cat = Category.objects.create(slug=slug, title=title, description='محصولات سنتی و طبیعی تاتلی دانه')
    for j in range(2):
        product = Product.objects.create(category=cat, title=title + ' ویژه با بسته‌بندی هدیه',
                                         slug=f'{slug}-{j}', description='تهیه شده از مواد اولیه طبیعی. ' * 12,
                                         short_description='محصول تازه با کیفیت سنتی', price=350000,
                                         discount_price=320000, stock=3 if j else 20,
                                         weight=500, is_featured=True, is_bestseller=True,
                                         image='images/products/noghl-zaferooni-main.jpeg')
        ProductImage.objects.create(product=product, image='images/products/noghl-zaferooni-2.jpg')
        ProductWeightVariant.objects.create(product=product, weight_grams=500, price_toman=320000)
        ProductReview.objects.create(product=product, user=customer, name=customer.get_full_name(),
                                     comment='بسته‌بندی مناسب و کیفیت بسیار خوب بود. ' * 4, is_approved=True)
        products.append(product)
cart = Cart.objects.create(user=customer)
for product in products[:3]:
    CartItem.objects.create(cart=cart, product=product, quantity=2)

orders = []
for i, status in enumerate(['delivered', 'preparing', 'shipped', 'pending_payment']):
    order = Order.objects.create(user=customer, order_number=f'TD20261206000000000{i}',
                                 first_name=customer.first_name, last_name=customer.last_name,
                                 email=customer.email, phone=customer.phone, address=address.address,
                                 city=address.city, postal_code=address.postal_code,
                                 subtotal=640000, total_amount=640000, status=status,
                                 payment_status='success' if i < 3 else 'pending')
    for product in products[:2]:
        OrderItem.objects.create(order=order, product=product, product_title=product.title, price=320000)
    orders.append(order)
rr = ReturnRequest.objects.create(customer=customer, order=orders[0], order_item=orders[0].items.first(),
                                  reason='damaged', description='آسیب به بسته‌بندی هنگام تحویل. ' * 5,
                                  pickup_address=address.address, pickup_phone=customer.phone,
                                  customer_message='زمان دریافت با شما هماهنگ می‌شود.', status='pending_review')
ReturnRequestImage.objects.create(return_request=rr, image='returns/Mint_Essence_Amid_Mountain_Greenery.png')
ReturnStatusHistory.objects.create(return_request=rr, to_status='pending_review', changed_by=customer,
                                   note='درخواست ثبت و برای بررسی ارسال شد.')
OrderCancellation.objects.create(order=orders[1], customer=customer, refund_percentage=90,
                                  eligible_amount=640000, refund_amount=576000, reason='تغییر زمان تحویل')
wallet, _ = Wallet.objects.get_or_create(user=customer)
wallet.balance = 2000000
wallet.save()
WalletTransaction.objects.create(wallet=wallet, type='wallet_charge', amount=2000000,
                                  balance_after=2000000, description='شارژ نمونه برای بررسی نمایش')
RefundPolicy.objects.get_or_create(is_active=True)
Notification.objects.create(user=manager, title='بررسی موجودی محصولات', message='چند محصول به موجودی کم رسیده‌اند.')
ContactMessage.objects.create(name=customer.get_full_name(), email=customer.email, phone=customer.phone,
                               subject='سوال درباره ارسال سفارش', message='لطفاً زمان ارسال را اطلاع دهید. ' * 5)

clients = {'guest': Client(), 'customer': Client(), 'manager': Client()}
clients['customer'].force_login(customer)
clients['manager'].force_login(manager)
manifest = []
errors = []

def capture(name, route, role='customer', **kwargs):
    url = reverse(route, kwargs=kwargs or None)
    response = clients[role].get(url)
    if response.status_code != 200:
        errors.append({'name': name, 'url': url, 'status': response.status_code})
        return
    filename = f'{name}.html'
    (out / 'pages' / filename).write_bytes(response.content)
    manifest.append({'name': name, 'url': url, 'file': filename, 'role': role})

for name, route in [('home', 'home:home'), ('about', 'home:about'), ('contact', 'home:contact'),
                    ('products', 'shop:product_list')]:
    capture(name, route)
capture('category', 'shop:category_detail', slug='noghl')
capture('product', 'shop:product_detail', slug=products[0].slug)
for name, route in [('login', 'account:login'), ('register', 'account:register'), ('manager-login', 'management:login')]:
    capture(name, route, 'guest')
for name, route in [('profile', 'account:profile'), ('edit-profile', 'account:edit_profile'),
                    ('password', 'account:change_password'), ('addresses', 'account:address_list'),
                    ('address-add', 'account:address_add'), ('cart', 'orders:cart_detail'),
                    ('checkout', 'orders:checkout'), ('orders', 'orders:order_list'),
                    ('wallet', 'wallet:wallet_detail'), ('wallet-charge', 'wallet:wallet_charge'),
                    ('returns', 'wallet:return_tracking_list')]:
    capture(name, route)
capture('address-edit', 'account:address_edit', pk=address.pk)
capture('address-delete', 'account:address_delete', pk=address.pk)
capture('order', 'orders:order_detail', order_id=orders[0].pk)
capture('order-success', 'orders:order_success', order_number=orders[0].order_number)
capture('order-cancel', 'wallet:order_cancel', order_id=orders[1].pk)
capture('return-create', 'wallet:return_request_create', order_id=orders[0].pk)
capture('return', 'wallet:return_tracking_detail', pk=rr.pk)
for name in ['dashboard', 'product_list', 'product_add', 'product_review_list', 'order_list',
             'customer_list', 'inventory_list', 'analytics', 'notification_list',
             'contact_message_list', 'settings', 'audit_logs', 'return_cancellation_dashboard',
             'returned_products', 'refund_policy']:
    capture('manager-' + name.replace('_', '-'), 'management:' + name, 'manager')
for name, route, pk in [('product-edit', 'product_edit', products[0].pk),
                         ('product-images', 'product_images', products[0].pk),
                         ('order', 'order_detail', orders[0].pk),
                         ('customer', 'customer_detail', customer.pk),
                         ('return', 'return_request_detail', rr.pk)]:
    capture('manager-' + name, 'management:' + route, 'manager', pk=pk)

rr.status = 'refunded'
rr.refund_amount = 160000
rr.save()
ReturnPickup.objects.create(return_request=rr, courier_name='پیک فروشگاه', pickup_date=date.today(),
                             address=address.address, phone=customer.phone, status='picked_up')
ReturnInspection.objects.create(return_request=rr, inspector=manager, result='approved',
                                 notes='بسته بررسی شد.')
ReturnedProduct.objects.create(return_request=rr, product=products[0], order=orders[0], customer=customer,
                                product_title=products[0].title, refund_amount=160000,
                                refund_date=timezone.now(), resalable=True, responsible_manager=manager)
capture('return-complete', 'wallet:return_tracking_detail', pk=rr.pk)
capture('manager-return-complete', 'management:return_request_detail', 'manager', pk=rr.pk)
capture('manager-returned-products-populated', 'management:returned_products', 'manager')
capture('manager-returns-populated', 'management:return_cancellation_dashboard', 'manager')
cart.items.all().delete()
capture('cart-empty', 'orders:cart_detail')
(out / 'manifest.json').write_text(json.dumps(manifest, ensure_ascii=False, indent=2), encoding='utf-8')
print(f'Rendered {len(manifest)} route fixtures; errors: {errors}')
if errors:
    sys.exit(1)

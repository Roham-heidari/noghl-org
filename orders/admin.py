from django.contrib import admin
from .models import (
    Cart, CartItem, Order, OrderItem, ShippingAddress,
    Payment, Discount, ContactMessage,
)


@admin.register(Cart)
class CartAdmin(admin.ModelAdmin):
    list_display = ('id', 'user', 'session_key', 'item_count', 'subtotal', 'updated_at')
    list_filter = ('updated_at',)
    search_fields = ('user__email', 'session_key')


@admin.register(CartItem)
class CartItemAdmin(admin.ModelAdmin):
    list_display = ('id', 'cart', 'product', 'quantity', 'line_total')
    list_filter = ('cart__user',)
    search_fields = ('product__title',)


@admin.register(Order)
class OrderAdmin(admin.ModelAdmin):
    list_display = ('order_number', 'user', 'first_name', 'last_name', 'phone',
                    'total_amount', 'status', 'payment_status', 'created_at')
    list_filter = ('status', 'payment_status', 'payment_method', 'created_at')
    search_fields = ('order_number', 'first_name', 'last_name', 'phone', 'email')
    list_editable = ('status', 'payment_status')
    list_per_page = 25
    date_hierarchy = 'created_at'


@admin.register(OrderItem)
class OrderItemAdmin(admin.ModelAdmin):
    list_display = ('id', 'order', 'product_title', 'quantity', 'price', 'line_total')
    search_fields = ('order__order_number', 'product_title')


@admin.register(ShippingAddress)
class ShippingAddressAdmin(admin.ModelAdmin):
    list_display = ('title', 'user', 'recipient', 'phone', 'city', 'is_default')
    list_filter = ('is_default', 'city')
    search_fields = ('user__email', 'recipient', 'title')


@admin.register(Payment)
class PaymentAdmin(admin.ModelAdmin):
    list_display = ('order', 'amount', 'status', 'ref_id', 'created_at')
    list_filter = ('status', 'created_at')
    search_fields = ('order__order_number', 'ref_id', 'authority')


@admin.register(Discount)
class DiscountAdmin(admin.ModelAdmin):
    list_display = ('code', 'discount_percent', 'used_count', 'max_uses', 'is_active', 'expires_at')
    list_filter = ('is_active', 'expires_at')
    search_fields = ('code',)
    list_editable = ('is_active', 'discount_percent')


@admin.register(ContactMessage)
class ContactMessageAdmin(admin.ModelAdmin):
    list_display = ('name', 'email', 'subject', 'is_read', 'created_at')
    list_filter = ('is_read', 'created_at')
    search_fields = ('name', 'email', 'subject')
    list_editable = ('is_read',)

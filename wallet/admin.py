from django.contrib import admin
from .models import (
    Wallet, WalletTransaction, RefundPolicy, RefundPolicyChangeLog,
    RefundTransaction, OrderCancellation, ReturnRequest, ReturnRequestImage,
    ReturnStatusHistory, ReturnPickup, ReturnPickupAttempt, ReturnInspection,
    InspectionImage, ReturnedProduct, InventoryMovement, FinancialAuditLog,
)


# ---------- ReturnRequest ----------
class ReturnRequestImageInline(admin.TabularInline):
    model = ReturnRequestImage
    extra = 0
    fields = ("image", "uploaded_at")
    readonly_fields = ("uploaded_at",)


class ReturnStatusHistoryInline(admin.TabularInline):
    model = ReturnStatusHistory
    extra = 0
    fields = ("from_status", "to_status", "changed_by", "note", "created_at")
    readonly_fields = ("created_at",)


@admin.register(ReturnRequest)
class ReturnRequestAdmin(admin.ModelAdmin):
    list_display = (
        "id", "order", "order_item", "customer", "status", "reason",
        "refund_amount", "reviewed_by", "created_at",
    )
    list_filter = ("status", "reason", "created_at", "reviewed_by")
    search_fields = (
        "order__order_number", "order_item__product_title",
        "customer__email", "customer__first_name", "customer__last_name",
        "admin_note", "rejection_reason",
    )
    list_editable = ("status",)
    list_per_page = 25
    date_hierarchy = "created_at"
    inlines = [ReturnRequestImageInline, ReturnStatusHistoryInline]
    fieldsets = (
        ("초기 informations", {
            "fields": ("customer", "order", "order_item", "reason", "description"),
        }),
        ("Pickup info", {
            "fields": ("pickup_address", "pickup_phone"),
        }),
        ("Status & decision", {
            "fields": ("status", "admin_note", "customer_message", "rejection_reason",
                       "reviewed_by", "reviewed_at"),
        }),
        ("Refund", {
            "fields": ("refund_amount", "wallet_transaction"),
        }),
    )
    readonly_fields = ("created_at", "updated_at")


# ---------- ReturnedProduct ----------
@admin.register(ReturnedProduct)
class ReturnedProductAdmin(admin.ModelAdmin):
    list_display = (
        "product_title", "order", "customer", "quantity", "condition",
        "resalable", "restocked", "refund_amount", "refund_date",
    )
    list_filter = ("condition", "resalable", "restocked", "refund_date")
    search_fields = (
        "product_title", "order__order_number",
        "customer__email", "customer__first_name", "customer__last_name",
    )
    list_editable = ("condition", "resalable", "restocked")
    list_per_page = 25
    date_hierarchy = "refund_date"
    fieldsets = (
        ("Product info", {
            "fields": ("return_request", "product", "order", "customer",
                       "product_title", "product_weight", "quantity"),
        }),
        ("Condition & restock", {
            "fields": ("condition", "resalable", "restocked",
                       "restocked_by", "restocked_at"),
        }),
        ("Refund", {
            "fields": ("refund_amount", "refund_date", "condition_notes"),
        }),
    )
    readonly_fields = ("refund_date",)


# ---------- ReturnPickup ----------
@admin.register(ReturnPickup)
class ReturnPickupAdmin(admin.ModelAdmin):
    list_display = (
        "return_request", "courier_name", "courier_phone",
        "pickup_date", "pickup_time", "status",
    )
    list_filter = ("status", "pickup_date")
    search_fields = (
        "return_request__order__order_number",
        "courier_name", "courier_phone", "address",
    )
    list_editable = ("status",)
    list_per_page = 25


# ---------- ReturnInspection ----------
@admin.register(ReturnInspection)
class ReturnInspectionAdmin(admin.ModelAdmin):
    list_display = (
        "return_request", "inspector", "result", "inspection_date",
    )
    list_filter = ("result", "inspection_date")
    search_fields = (
        "return_request__order__order_number",
        "inspector__email", "inspector__first_name", "inspector__last_name",
        "notes",
    )
    list_editable = ("result",)
    list_per_page = 25


# ---------- OrderCancellation ----------
@admin.register(OrderCancellation)
class OrderCancellationAdmin(admin.ModelAdmin):
    list_display = (
        "order", "customer", "refund_percentage", "eligible_amount",
        "refund_amount", "status", "processed_by", "created_at",
    )
    list_filter = ("status", "created_at")
    search_fields = (
        "order__order_number", "customer__email",
        "customer__first_name", "customer__last_name", "reason",
    )
    list_editable = ("status",)
    list_per_page = 25
    date_hierarchy = "created_at"


# ---------- Wallet ----------
@admin.register(Wallet)
class WalletAdmin(admin.ModelAdmin):
    list_display = ("user", "balance", "currency", "updated_at")
    list_filter = ("currency", "updated_at")
    search_fields = ("user__email", "user__first_name", "user__last_name")
    list_per_page = 25


# ---------- WalletTransaction ----------
@admin.register(WalletTransaction)
class WalletTransactionAdmin(admin.ModelAdmin):
    list_display = (
        "wallet", "type", "status", "amount", "balance_after",
        "related_order", "created_at",
    )
    list_filter = ("type", "status", "created_at")
    search_fields = (
        "wallet__user__email", "description", "reference",
    )
    list_per_page = 25
    date_hierarchy = "created_at"


# ---------- RefundTransaction ----------
@admin.register(RefundTransaction)
class RefundTransactionAdmin(admin.ModelAdmin):
    list_display = (
        "idempotency_key", "type", "status", "original_amount",
        "refunded_amount", "related_order", "created_at",
    )
    list_filter = ("type", "status", "created_at")
    search_fields = (
        "idempotency_key", "reason", "related_order__order_number",
    )
    list_per_page = 25
    date_hierarchy = "created_at"


# ---------- RefundPolicy ----------
@admin.register(RefundPolicy)
class RefundPolicyAdmin(admin.ModelAdmin):
    list_display = ("name", "is_active", "version", "created_at")
    list_filter = ("is_active", "created_at")
    search_fields = ("name",)
    list_editable = ("is_active",)
    list_per_page = 25


# ---------- ReturnPickupAttempt ----------
@admin.register(ReturnPickupAttempt)
class ReturnPickupAttemptAdmin(admin.ModelAdmin):
    list_display = ("pickup", "attempt_number", "status", "created_at")
    list_filter = ("status", "created_at")
    search_fields = ("pickup__return_request__order__order_number", "reason")
    list_per_page = 25


# ---------- ReturnRequestImage ----------
@admin.register(ReturnRequestImage)
class ReturnRequestImageAdmin(admin.ModelAdmin):
    list_display = ("return_request", "uploaded_at")
    list_filter = ("uploaded_at",)
    search_fields = ("return_request__order__order_number",)
    list_per_page = 25


# ---------- ReturnStatusHistory ----------
@admin.register(ReturnStatusHistory)
class ReturnStatusHistoryAdmin(admin.ModelAdmin):
    list_display = ("return_request", "from_status", "to_status", "changed_by", "created_at")
    list_filter = ("to_status", "created_at")
    search_fields = ("return_request__order__order_number", "note")
    list_per_page = 25


# ---------- InspectionImage ----------
@admin.register(InspectionImage)
class InspectionImageAdmin(admin.ModelAdmin):
    list_display = ("inspection", "uploaded_at")
    list_filter = ("uploaded_at",)
    search_fields = ("inspection__return_request__order__order_number",)
    list_per_page = 25


# ---------- InventoryMovement ----------
@admin.register(InventoryMovement)
class InventoryMovementAdmin(admin.ModelAdmin):
    list_display = ("product", "movement_type", "quantity", "stock_after", "created_at")
    list_filter = ("movement_type", "created_at")
    search_fields = ("product__title", "reason")
    list_per_page = 25
    date_hierarchy = "created_at"


# ---------- FinancialAuditLog ----------
@admin.register(FinancialAuditLog)
class FinancialAuditLogAdmin(admin.ModelAdmin):
    list_display = (
        "transaction_id", "user", "transaction_type", "status",
        "original_amount", "refunded_amount", "created_at",
    )
    list_filter = ("transaction_type", "status", "created_at")
    search_fields = ("transaction_id", "user__email", "reason")
    list_per_page = 25
    date_hierarchy = "created_at"
    readonly_fields = ("transaction_id", "created_at")

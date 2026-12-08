from django.contrib import admin
from .models import Category, Product, ProductImage, ProductReview, ProductWeightVariant


class ProductImageInline(admin.TabularInline):
    model = ProductImage
    extra = 1
    fields = ("image", "is_main")


class ProductWeightVariantInline(admin.TabularInline):
    model = ProductWeightVariant
    extra = 0
    fields = ("weight_grams", "price_toman")


class ProductReviewInline(admin.TabularInline):
    model = ProductReview
    extra = 0
    fields = ("user", "name", "rating", "comment", "is_approved", "created_at")
    readonly_fields = ("created_at",)


@admin.register(Category)
class CategoryAdmin(admin.ModelAdmin):
    list_display = ("title", "slug", "is_active", "created_at")
    list_filter = ("is_active",)
    search_fields = ("title", "slug")
    prepopulated_fields = {"slug": ("title",)}
    list_editable = ("is_active",)


@admin.register(Product)
class ProductAdmin(admin.ModelAdmin):
    list_display = (
        "title", "category", "price", "discount_price", "stock",
        "is_active", "is_featured", "is_bestseller", "created_at"
    )
    list_filter = ("category", "is_active", "is_featured", "is_bestseller", "created_at")
    search_fields = ("title", "slug")
    prepopulated_fields = {"slug": ("title",)}
    list_editable = ("price", "discount_price", "stock", "is_active", "is_featured", "is_bestseller")
    inlines = [ProductWeightVariantInline, ProductImageInline, ProductReviewInline]
    list_per_page = 25


@admin.register(ProductImage)
class ProductImageAdmin(admin.ModelAdmin):
    list_display = ("product", "image", "is_main")
    list_filter = ("is_main",)
    search_fields = ("product__title",)


@admin.register(ProductReview)
class ProductReviewAdmin(admin.ModelAdmin):
    list_display = ("product", "name", "rating", "is_approved", "created_at")
    list_filter = ("rating", "is_approved", "created_at")
    search_fields = ("name", "comment", "product__title")
    list_editable = ("is_approved",)

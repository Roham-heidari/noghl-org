from django.shortcuts import render, get_object_or_404, redirect
from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.views.decorators.http import require_POST
from django.db.models import Q
from .models import Category, Product, ProductReview, ProductWeightVariant


def product_list(request):
    """لیست محصولات با فیلتر دسته‌بندی و مرتب‌سازی"""
    products = Product.objects.filter(is_active=True).select_related('category').prefetch_related('images')
    categories = Category.objects.filter(is_active=True)

    category_slug = request.GET.get('category')
    if category_slug:
        products = products.filter(category__slug=category_slug)

    q = request.GET.get('q')
    if q:
        products = products.filter(Q(title__icontains=q) | Q(short_description__icontains=q))

    sort = request.GET.get('sort', '-created_at')
    if sort == 'price_asc':
        products = products.order_by('price')
    elif sort == 'price_desc':
        products = products.order_by('-price')
    elif sort == 'bestselling':
        products = products.filter(is_bestseller=True).order_by('-created_at')
    elif sort == 'featured':
        products = products.filter(is_featured=True).order_by('-created_at')
    else:
        products = products.order_by('-created_at')

    current_category = None
    if category_slug:
        current_category = get_object_or_404(Category, slug=category_slug)

    context = {
        'products': products,
        'categories': categories,
        'current_category': current_category,
        'sort': sort,
        'q': q or '',
    }
    return render(request, 'shop/product_list.html', context)


def category_detail(request, slug):
    category = get_object_or_404(Category, slug=slug, is_active=True)
    products = Product.objects.filter(category=category, is_active=True).select_related('category').prefetch_related('images')
    categories = Category.objects.filter(is_active=True)

    sort = request.GET.get('sort', '-created_at')
    if sort == 'price_asc':
        products = products.order_by('price')
    elif sort == 'price_desc':
        products = products.order_by('-price')
    else:
        products = products.order_by('-created_at')

    context = {
        'category': category,
        'products': products,
        'categories': categories,
        'sort': sort,
    }
    return render(request, 'shop/category_detail.html', context)


def product_detail(request, slug):
    product = get_object_or_404(Product, slug=slug, is_active=True)
    images = product.images.all()
    weight_variants = product.weight_variants.all()
    if request.user.is_authenticated:
        reviews = product.reviews.filter(
            Q(is_approved=True) | Q(user=request.user)
        ).distinct().select_related('user')
    else:
        reviews = product.reviews.filter(is_approved=True).select_related('user')
    related = Product.objects.filter(
        category=product.category, is_active=True
    ).exclude(id=product.id).prefetch_related('images')[:4]

    avg_rating = 0
    if reviews:
        avg_rating = sum(r.rating for r in reviews) / len(reviews)

    context = {
        'product': product,
        'images': images,
        'weight_variants': weight_variants,
        'reviews': reviews,
        'related': related,
        'avg_rating': round(avg_rating, 1),
        'review_count': reviews.count(),
    }
    return render(request, 'shop/product_detail.html', context)


@login_required
@require_POST
def add_review(request, slug):
    """ثبت نظر مشتری برای یک محصول (فقط کاربران وارد به سایت)"""
    product = get_object_or_404(Product, slug=slug, is_active=True)
    rating = request.POST.get('rating')
    comment = (request.POST.get('comment') or '').strip()
    name = (request.POST.get('name') or '').strip() or request.user.get_full_name() or request.user.email

    if not rating or not comment:
        messages.error(request, 'لطفاً امتیاز و متن نظر را وارد کنید.')
        return redirect('shop:product_detail', slug=slug)

    try:
        rating = int(rating)
    except (ValueError, TypeError):
        rating = 5
    rating = max(1, min(5, rating))

    ProductReview.objects.create(
        product=product, user=request.user, name=name,
        rating=rating, comment=comment, is_approved=False,
    )
    messages.success(request, 'نظر شما با موفقیت ثبت شد و پس از بررسی و تایید نمایش داده می‌شود.')
    return redirect('shop:product_detail', slug=slug)

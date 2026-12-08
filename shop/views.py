from urllib.parse import urlencode

from django.shortcuts import render, get_object_or_404, redirect
from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.views.decorators.http import require_GET, require_POST
from django.core.paginator import Paginator
from django.http import JsonResponse
from django.db.models import Count, Q
from home.templatetags.persian import persian_number
from .models import (
    MAX_SEARCH_LENGTH, Category, Product, ProductReview, ProductWeightVariant,
    normalized_search_field, search_condition, search_terms,
)
from .search import parse_query


SEARCH_SORTS = {'relevance', 'price_asc', 'price_desc', '-created_at'}


def _query_error(query):
    if not query:
        return ''
    if len(query) > MAX_SEARCH_LENGTH:
        return 'too_long'
    return '' if parse_query(query).valid else 'invalid'


def _sort_products(products, sort):
    if sort == 'price_asc':
        return products.order_by_sale_price()
    if sort == 'price_desc':
        return products.order_by_sale_price(descending=True)
    if sort == '-created_at':
        return products.order_by('-created_at', '-pk')
    return products


def product_list(request):
    """لیست محصولات با فیلتر دسته‌بندی و مرتب‌سازی"""
    products = Product.objects.filter(is_active=True).select_related('category').prefetch_related('images', 'weight_variants')
    categories = Category.objects.filter(is_active=True)

    category_slug = request.GET.get('category')
    if category_slug:
        products = products.filter(category__slug=category_slug)

    raw_q = (request.GET.get('q') or '').strip()
    q = raw_q[:MAX_SEARCH_LENGTH]
    if q:
        products = products.filter(category__is_active=True).search(raw_q)

    default_sort = 'relevance' if q else '-created_at'
    sort = request.GET.get('sort', default_sort)
    if sort not in SEARCH_SORTS | {'bestselling', 'featured'}:
        sort = default_sort
    if sort == 'relevance' and not q:
        sort = '-created_at'
    if sort == 'bestselling':
        products = products.filter(is_bestseller=True).order_by('-created_at', '-pk')
    elif sort == 'featured':
        products = products.filter(is_featured=True).order_by('-created_at', '-pk')
    else:
        products = _sort_products(products, sort)

    current_category = None
    if category_slug:
        current_category = get_object_or_404(Category, slug=category_slug)

    context = {
        'products': products,
        'categories': categories,
        'current_category': current_category,
        'sort': sort,
        'q': q or '',
        'query_error': _query_error(raw_q),
    }
    return render(request, 'shop/product_list.html', context)


def category_detail(request, slug):
    category = get_object_or_404(Category, slug=slug, is_active=True)
    products = Product.objects.filter(category=category, is_active=True).select_related('category').prefetch_related('images', 'weight_variants')
    categories = Category.objects.filter(is_active=True)

    raw_q = (request.GET.get('q') or '').strip()
    q = raw_q[:MAX_SEARCH_LENGTH]
    if q:
        products = products.search(raw_q)
    default_sort = 'relevance' if q else '-created_at'
    sort = request.GET.get('sort', default_sort)
    if sort not in SEARCH_SORTS or (sort == 'relevance' and not q):
        sort = default_sort
    products = _sort_products(products, sort)

    context = {
        'category': category,
        'products': products,
        'categories': categories,
        'sort': sort,
        'q': q,
        'query_error': _query_error(raw_q),
    }
    return render(request, 'shop/category_detail.html', context)


def product_detail(request, slug):
    product = get_object_or_404(
        Product.objects.select_related('category').prefetch_related('images', 'weight_variants'),
        slug=slug, is_active=True,
    )
    images = product.images.all()
    purchase = product.purchase_options
    if request.user.is_authenticated:
        reviews = product.reviews.filter(
            Q(is_approved=True) | Q(user=request.user)
        ).distinct().select_related('user')
    else:
        reviews = product.reviews.filter(is_approved=True).select_related('user')
    related = Product.objects.filter(
        category=product.category, is_active=True
    ).exclude(id=product.id).select_related('category').prefetch_related('images', 'weight_variants')[:4]

    avg_rating = 0
    if reviews:
        avg_rating = sum(r.rating for r in reviews) / len(reviews)

    context = {
        'product': product,
        'images': images,
        'purchase': purchase,
        'weight_variants': purchase.variants,
        'reviews': reviews,
        'related': related,
        'avg_rating': round(avg_rating, 1),
        'review_count': reviews.count(),
    }
    return render(request, 'shop/product_detail.html', context)


@require_GET
def search(request):
    """صفحه نتایج جستجو با محدود کردن به دسته‌بندی و مرتب‌سازی"""
    raw_q = (request.GET.get('q') or '').strip()
    q = raw_q[:MAX_SEARCH_LENGTH]
    category_slug = request.GET.get('category') or ''
    sort = request.GET.get('sort', 'relevance')
    if sort not in SEARCH_SORTS:
        sort = 'relevance'

    products = Product.objects.none()
    categories = []
    if search_terms(q):
        matched = Product.objects.filter(is_active=True, category__is_active=True).search(raw_q)
        categories = list(
            Product.objects.filter(pk__in=matched.order_by().values('pk'))
            .values('category__slug', 'category__title')
            .annotate(total=Count('id'))
            .order_by('category__title')
        )
        if category_slug not in [cat['category__slug'] for cat in categories]:
            category_slug = ''

        products = matched.select_related('category').prefetch_related('images', 'weight_variants')
        if category_slug:
            products = products.filter(category__slug=category_slug)

        products = _sort_products(products, sort)
    else:
        category_slug = ''

    page_obj = Paginator(products, 12).get_page(request.GET.get('page'))
    query_params = {'q': q, 'sort': sort}
    if category_slug:
        query_params['category'] = category_slug

    context = {
        'products': page_obj,
        'page_obj': page_obj,
        'result_count': page_obj.paginator.count,
        'total_count': sum(category['total'] for category in categories),
        'q': q,
        'query_error': _query_error(raw_q),
        'categories': categories,
        'current_category': category_slug,
        'sort': sort,
        'pagination_query': urlencode(query_params),
    }
    return render(request, 'shop/search.html', context)


@require_GET
def search_suggest(request):
    """پیشنهادهای زنده هنگام تایپ در کادر جستجو"""
    raw_q = (request.GET.get('q') or '').strip()
    q = raw_q[:MAX_SEARCH_LENGTH]
    data = {'query': q, 'total': 0, 'products': [], 'categories': [], 'query_error': _query_error(raw_q)}
    if search_terms(q):
        matched = Product.objects.filter(is_active=True, category__is_active=True).search(raw_q)
        data['total'] = matched.count()
        for product in matched.select_related('category').prefetch_related('images', 'weight_variants')[:6]:
            image = product.image or next((item.image for item in product.images.all() if item.image), None)
            purchase = product.purchase_options
            data['products'].append({
                'title': product.title,
                'url': product.get_absolute_url(),
                'image': image.url if image else '',
                'price': persian_number(purchase.price) if purchase.price else 'قیمت نامشخص',
                'unit': 'تومان' if purchase.price else '',
                'can_purchase': purchase.can_purchase,
                'in_stock': product.is_in_stock,
                'category': product.category.title,
            })
        data['categories'] = [
            {'title': category.title, 'url': category.get_absolute_url()}
            for category in Category.objects.filter(is_active=True)
            .alias(_search_title=normalized_search_field('title'))
            .filter(search_condition(raw_q, '_search_title')).order_by('title', 'pk')[:4]
        ]
    return JsonResponse(data)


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

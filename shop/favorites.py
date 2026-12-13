from django.contrib import messages
from django.http import HttpResponseBadRequest, HttpResponseRedirect, JsonResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.utils.functional import SimpleLazyObject
from django.utils.http import url_has_allowed_host_and_scheme
from django.views.decorators.http import require_GET, require_POST

from .models import Favorite, Product


SESSION_KEY = 'favorite_product_ids'


def _favorite_ids(request):
    if request.user.is_authenticated:
        return request.user.favorites.order_by('-pk').values_list('product_id', flat=True)
    return reversed(request.session.get(SESSION_KEY, []))


def favorites_context(request):
    # Resolve all hearts together, and only on pages that render product cards.
    return {'favorite_ids': SimpleLazyObject(lambda: set(_favorite_ids(request)))}


def merge_guest_favorites(sender, request, user, **kwargs):
    ids = request.session.get(SESSION_KEY, [])
    if not ids:
        return
    available = set(Product.objects.filter(pk__in=ids, is_active=True).values_list('pk', flat=True))
    Favorite.objects.bulk_create(
        [Favorite(user=user, product_id=pk) for pk in ids if pk in available],
        ignore_conflicts=True,
    )
    del request.session[SESSION_KEY]


@require_GET
def favorite_list(request):
    ids = list(_favorite_ids(request))
    by_id = (
        Product.objects.filter(is_active=True).select_related('category')
        .prefetch_related('images', 'weight_variants').in_bulk(ids)
    )
    return render(request, 'shop/favorite_list.html', {
        'products': [by_id[pk] for pk in ids if pk in by_id],
        'favorite_ids': set(by_id),
    })


@require_POST
def update_favorite(request, product_id):
    product = get_object_or_404(Product, pk=product_id, is_active=True)
    intent = request.POST.get('intent')
    if intent not in ('save', 'remove'):
        return HttpResponseBadRequest('درخواست نامعتبر است.')
    saved = intent == 'save'
    if request.user.is_authenticated:
        if saved:
            Favorite.objects.get_or_create(user=request.user, product=product)
        else:
            request.user.favorites.filter(product=product).delete()
    else:
        ids = request.session.get(SESSION_KEY, [])
        if saved and product_id not in ids:
            request.session[SESSION_KEY] = [*ids, product_id]
        elif not saved and product_id in ids:
            request.session[SESSION_KEY] = [pk for pk in ids if pk != product_id]

    message = (f'«{product.title}» به علاقه‌مندی‌ها اضافه شد.' if saved
               else f'«{product.title}» از علاقه‌مندی‌ها حذف شد.')
    if request.headers.get('Accept') == 'application/json':
        return JsonResponse({'saved': saved, 'message': message})
    messages.success(request, message)
    next_url = request.POST.get('next', '')
    if next_url.startswith('/') and url_has_allowed_host_and_scheme(next_url, allowed_hosts=set()):
        return HttpResponseRedirect(next_url)
    return redirect('shop:favorite_list')

from .models import Cart
from shop.models import Category


def cart_info(request):
    """سبد خرید، تعداد اقلام و دسته‌بندی‌های ناوبری را در تمام قالب‌ها در دسترس قرار می‌دهد."""
    cart = None
    cart_item_count = 0
    if request.user.is_authenticated:
        cart = Cart.objects.filter(user=request.user, session_key__isnull=True).first()
    elif request.session.session_key:
        cart = Cart.objects.filter(
            session_key=request.session.session_key, user__isnull=True
        ).first()
    if cart:
        cart_item_count = cart.item_count
    return {
        'cart': cart,
        'cart_item_count': cart_item_count,
        'nav_categories': Category.objects.filter(is_active=True),
    }

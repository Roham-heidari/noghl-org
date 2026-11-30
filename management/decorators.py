from functools import wraps
from django.shortcuts import redirect
from django.contrib import messages


def manager_required(view_func):
    """دسترسی فقط برای مدیران (مدیر / スタッフ / سوپروازر)"""
    @wraps(view_func)
    def _wrapped_view(request, *args, **kwargs):
        if not request.user.is_authenticated:
            messages.warning(request, 'لطفاً ابتدا وارد سیستم شوید.')
            return redirect('account:login')
        if not request.user.is_manager:
            messages.error(request, 'دسترسی به این بخش فقط برای مدیران مجاز است.')
            return redirect('home:home')
        return view_func(request, *args, **kwargs)
    return _wrapped_view


def customer_required(view_func):
    """دسترسی فقط برای مشتریان (مقتضی است که مدیر نباشد)"""
    @wraps(view_func)
    def _wrapped_view(request, *args, **kwargs):
        if not request.user.is_authenticated:
            messages.warning(request, 'لطفاً ابتدا وارد سیستم شوید.')
            return redirect('account:login')
        if request.user.is_manager:
            messages.error(request, 'این بخش فقط برای مشتریان قابل دسترسی است.')
            return redirect('management:dashboard')
        return view_func(request, *args, **kwargs)
    return _wrapped_view

from django.utils.deprecation import MiddlewareMixin
from django.shortcuts import redirect
from django.contrib import messages


class ManagerAccessMiddleware(MiddlewareMixin):
    """میدل‌ویر کنترل دسترسی به مسیرهای مدیریت بر اساس نقش"""

    def process_request(self, request):
        if request.path.startswith('/management/') and not request.path.startswith('/management/login/'):
            if not request.user.is_authenticated:
                messages.warning(request, 'لطفاً ابتدا وارد سیستم شوید.')
                return redirect('management:login')
            if not request.user.is_manager:
                messages.error(request, 'دسترسی به این بخش فقط برای مدیران مجاز است.')
                return redirect('home:home')
        return None


class AuditLogMiddleware(MiddlewareMixin):
    """ثبت عملیات حساس برای حسابرسی امنیتی"""

    SENSITIVE_PATHS = [
        '/management/products/',
        '/management/orders/',
        '/management/users/',
        '/management/inventory/',
        '/management/contact-messages/',
        '/management/settings/',
    ]

    def process_response(self, request, response):
        if request.user.is_authenticated and any(
            request.path.startswith(p) for p in self.SENSITIVE_PATHS
        ):
            try:
                from .models import AuditLog
                resolver = getattr(request, 'resolver_match', None)
                AuditLog.objects.create(
                    user=request.user,
                    action=request.method,
                    model_name=resolver.url_name if resolver else '',
                    object_id=str(resolver.kwargs.get('pk', '')) if resolver else '',
                    ip_address=self._get_ip(request),
                    user_agent=request.META.get('HTTP_USER_AGENT', '')[:500],
                )
            except Exception:
                pass
        return response

    def _get_ip(self, request):
        x_forwarded_for = request.META.get('HTTP_X_FORWARDED_FOR')
        if x_forwarded_for:
            return x_forwarded_for.split(',')[0].strip()
        return request.META.get('REMOTE_ADDR')

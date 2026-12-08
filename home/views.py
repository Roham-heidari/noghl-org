from django.shortcuts import render, redirect
from django.contrib import messages
from shop.models import Category, Product
from orders.models import ContactMessage


def home_view(request):
    featured = Product.objects.filter(is_active=True, is_featured=True).select_related('category').prefetch_related('images', 'weight_variants')[:8]
    new_arrivals = Product.objects.filter(is_active=True).order_by('-created_at').select_related('category').prefetch_related('images', 'weight_variants')[:8]
    bestsellers = Product.objects.filter(is_active=True, is_bestseller=True).select_related('category').prefetch_related('images', 'weight_variants')[:8]
    categories = Category.objects.filter(is_active=True)
    context = {
        'featured': featured,
        'new_arrivals': new_arrivals,
        'bestsellers': bestsellers,
        'categories': categories,
    }
    return render(request, 'home.html', context)


def about_view(request):
    return render(request, 'about.html')


def contact_view(request):
    if request.method == 'POST':
        name = request.POST.get('name', '').strip()
        email = request.POST.get('email', '').strip()
        phone = request.POST.get('phone', '').strip()
        subject = request.POST.get('subject', '').strip()
        message = request.POST.get('message', '').strip()

        if not all([name, email, subject, message]):
            messages.error(request, 'لطفاً تمام فیلدهای الزامی را پر کنید.')
            return render(request, 'home/contact.html')

        # simple spam guard: require name and message of reasonable length
        if len(message) < 5:
            messages.error(request, 'پیام شما خیلی کوتاه است. لطفاً متن کامل‌تری بنویسید.')
            return render(request, 'home/contact.html')

        ContactMessage.objects.create(
            name=name, email=email, phone=phone, subject=subject, message=message,
        )
        messages.success(request, 'پیام شما با موفقیت ثبت شد. در أقرب زمان با شما تماس خواهیم گرفت.')
        return redirect('home:contact')

    return render(request, 'contact.html')

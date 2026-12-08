from django.core.management.base import BaseCommand
from django.core.files.base import ContentFile
from django.utils.text import slugify
from PIL import Image, ImageDraw, ImageFont
from io import BytesIO
from shop.models import Category, Product


# رنگ نمایانگر هر دسته‌بندی (تاتلی دانه)
CATEGORY_COLORS = {
    'noghl': '#D4A373',      # طلا خاتمی برای نقل
    'halva': '#B45309',      # طلای تیره برای حلوا
    'basloogh': '#7C3AED',   # بنفشی برای باسلوق
    'araqiat': '#15803D',    # سبز طبیعی برای عرقیات
}

CATEGORY_DATA = [
    {
        'slug': 'noghl',
        'title': 'نقل',
        'description': 'نقل نوگات سنتی ایران با بادمجان و عسل، طعم لذت‌باز و با کیفیت.',
    },
    {
        'slug': 'halva',
        'title': 'حلوا',
        'description': 'حلواهای سنتی ایرانی با طعم لذت‌باز و مواد با کیفیت.',
    },
    {
        'slug': 'basloogh',
        'title': 'باسلوق',
        'description': 'باسلوق سنتی با عرق گل، طعم لذت‌باز و مواد با کیفیت.',
    },
    {
        'slug': 'araqiat',
        'title': 'عرقیات گیاهی',
        'description': 'عرقیات گیاهی طبیعی از جمله عرق گل محمدی، عرق گاوزبان و عرق ناشاد.',
    },
]

PRODUCTS = [
    # (category_slug, title, description, price, discount_price, stock, weight_gram, featured, bestseller)
    ('noghl', 'نقل سوهان قزوینی', 'نقل سوهان قزوینی با مواد با کیفیت و طعم لذت‌باز، شامل بادمجان و عسل', 65000, 55000, 20, 400, True, False),
    ('noghl', 'نقل بادمجانای اصفهان', 'نقل بادمجانای اصفهان با بادمجان چرب و طعم فوق‌العاده', 58000, None, 15, 350, False, True),
    ('noghl', 'نقل عسلی', 'نقل عسلی با عسل طبیعی و طعم شیرین', 72000, 62000, 12, 450, False, False),
    ('halva', 'حلوا با عسل', 'حلوا با عسل طبیعی و طعم لذت‌باز', 45000, 38000, 25, 500, True, False),
    ('halva', 'حلوا کدو', 'حلوا کدو سنتی با طعم لذت‌باز', 42000, None, 18, 450, False, True),
    ('halva', 'حلوا عسل', 'حلوا عسل با عسل طبیعی و مواد با کیفیت', 52000, 44000, 14, 500, False, False),
    ('basloogh', 'باسلوق سنتی', 'باسلوق سنتی با عرق گل و طعم لذت‌باز', 38000, 32000, 30, 300, True, False),
    ('basloogh', 'باسلوق عرق گل', 'باسلوق با عرق گل محمدی و طعم عطرین', 46000, None, 20, 300, False, True),
    ('basloogh', 'بازلوق پریمیوم', 'بازلوق با طعم لذت‌باز و مواد با کیفیت', 54000, 48000, 10, 350, False, False),
    ('araqiat', 'عرق گل محمدی', 'عرق گل محمدی طبیعی و عطرین', 35000, 29000, 40, 200, False, True),
    ('araqiat', 'عرق گاوزبان', 'عرق گاوزبان برای تقویت قلب و اعصاب', 32000, None, 35, 200, False, False),
    ('araqiat', 'عرق ناشاد', 'عرق ناشاد با طعم خاص و خواص دارویی', 30000, 25000, 28, 200, False, False),
]


def make_placeholder_image(color_hex, text):
    """تصویر موقت با رنگ و متن می‌سازد."""
    img = Image.new('RGB', (600, 600), color_hex)
    draw = ImageDraw.Draw(img)
    try:
        font = ImageFont.load_default(size=40)
    except Exception:
        font = ImageFont.load_default()
    bbox = draw.textbbox((0, 0), text, font=font)
    w = bbox[2] - bbox[0]
    h = bbox[3] - bbox[1]
    draw.text(((600 - w) / 2, (600 - h) / 2), text, fill='#FFFFFF', font=font)
    buffer = BytesIO()
    img.save(buffer, format='PNG')
    return ContentFile(buffer.getvalue())


class Command(BaseCommand):
    help = 'دسته‌بندی‌ها و محصولات نمونه تاتلی دانه را می‌سازد.'

    def handle(self, *args, **options):
        category_objs = {}
        for data in CATEGORY_DATA:
            cat, created = Category.objects.get_or_create(
                slug=data['slug'],
                defaults={
                    'title': data['title'],
                    'description': data['description'],
                    'is_active': True,
                },
            )
            if not created:
                cat.title = data['title']
                cat.description = data['description']
                cat.is_active = True
                cat.save()
            if not cat.image:
                img = make_placeholder_image(CATEGORY_COLORS[data['slug']], data['title'])
                cat.image.save(f'category_{cat.id}.png', img, save=True)
            category_objs[data['slug']] = cat
            self.stdout.write(self.style.SUCCESS(f'دسته‌بندی: {cat.title}'))

        for (cat_slug, title, description, price, discount_price, stock,
             weight, featured, bestseller) in PRODUCTS:
            slug = slugify(title, allow_unicode=True) or title
            product, created = Product.objects.get_or_create(
                slug=slug,
                defaults={
                    'category': category_objs[cat_slug],
                    'title': title,
                    'description': description + ' این محصول با مواد با کیفیت در تاتلی دانه ارائه می‌شود.',
                    'price': price,
                    'discount_price': discount_price,
                    'weight': weight,
                    'stock': stock,
                    'is_active': True,
                    'is_featured': featured,
                    'is_bestseller': bestseller,
                },
            )
            if not created:
                product.category = category_objs[cat_slug]
                product.title = title
                if description not in product.description:
                    product.description = '\n\n'.join(filter(None, [product.description, description]))
                product.price = price
                product.discount_price = discount_price
                product.weight = weight
                product.stock = stock
                product.is_featured = featured
                product.is_bestseller = bestseller
                product.save()
            if not product.image:
                img = make_placeholder_image(CATEGORY_COLORS[cat_slug], title)
                product.image.save(f'product_{product.id}.png', img, save=True)
            self.stdout.write(self.style.SUCCESS(f'محصول: {product.title}'))

        self.stdout.write(self.style.SUCCESS('بازه‌ی نمایشی تاتلی دانه با موفقیت پر شد.'))

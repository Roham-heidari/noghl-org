"""Replace only the original catalog notes with short, sourced recipe lists."""
from importlib import import_module

from django.db import migrations, models


# See docs/ingredient-sources.md. These are common recipes. Only the producer
# or a manager with the product label can confirm this specific formulation.
COMMON_INGREDIENTS = {
    'نقل-بیدمشک': 'شکر\nآب\nعرق بیدمشک\nخلال بادام',
    'نقل-گردویی': 'شکر\nمغز گردو\nآب',
    'نقل-گردویی-دارچینی': 'شکر\nمغز گردو\nدارچین\nآب',
    'نقل-زعفرانی': 'شکر\nآب\nزعفران',
    'نقل-گل-محمدی': 'شکر\nآب\nگلبرگ گل محمدی',
    'نقل-گل-محمدی-گردویی': 'شکر\nمغز گردو\nآب\nگلبرگ گل محمدی\nگلاب',
    'حلوا-هویج': 'هویج\nمغز گردو\nشیره انگور\nهل\nگلاب',
    'حلوا-گردو': 'مغز گردو\nشیره انگور',
    'حلوا-شیره-انگور': 'شیره انگور\nمغز گردو',
    'حلوا-پسته': 'پودر پسته\nآرد سفید\nپودر قند\nکره\nروغن\nهل\nگلاب',
    'گلاب': 'آب\nگلبرگ گل محمدی',
    'بیدمشک': 'آب\nگل بیدمشک',
    'بادرنجبوی': 'آب\nبرگ بادرنجبویه',
    'نعنا': 'آب\nبرگ نعنا',
    'لوکوم-پسته': 'شکر\nنشاسته ذرت\nآب\nمغز پسته',
    'لوکوم-میوه': 'شکر\nنشاسته ذرت\nآب\nطعم‌دهنده‌های میوه‌ای',
    'باسلوق': 'نشاسته\nشکر\nگلاب',
    'سوجوق': 'شیره انگور\nنشاسته\nمغز گردو\nگلاب',
}


def shorten_ingredients(apps, schema_editor):
    original = import_module('shop.migrations.0005_product_ingredients').CATALOG_DETAILS
    products = apps.get_model('shop', 'Product').objects.using(schema_editor.connection.alias)
    for slug, ingredients in COMMON_INGREDIENTS.items():
        source, note = original[slug]
        products.filter(
            slug=slug, description__contains=source, ingredients=note, ingredients_partial=True,
        ).update(ingredients=ingredients)


class Migration(migrations.Migration):
    dependencies = [('shop', '0006_favorites')]

    operations = [
        migrations.AlterField(
            model_name='product', name='ingredients_partial',
            field=models.BooleanField(default=False, verbose_name='نمایش به‌عنوان «ترکیبات رایج»'),
        ),
        migrations.RunPython(shorten_ingredients, migrations.RunPython.noop),
    ]

from django.core.validators import MinValueValidator
from django.db import migrations, models


def merge_descriptions(apps, schema_editor):
    Product = apps.get_model('shop', 'Product')
    products = Product.objects.using(schema_editor.connection.alias)
    for product in products.only('pk', 'short_description', 'description').iterator():
        short = (product.short_description or '').strip()
        full = product.description or ''
        # Most legacy summaries are excerpts of the full text. Preserve any
        # additional information (including ingredients) without repeating excerpts.
        if short and short not in full:
            merged = f'{short}\n\n{full}' if full.strip() else short
            products.filter(pk=product.pk).update(description=merged)


class Migration(migrations.Migration):
    dependencies = [('shop', '0003_productweightvariant')]

    operations = [
        migrations.RunPython(merge_descriptions, migrations.RunPython.noop),
        migrations.RemoveField(model_name='product', name='short_description'),
        migrations.AlterField(
            model_name='product', name='description',
            field=models.TextField(
                verbose_name='توضیحات کامل',
                help_text='تمام اطلاعات محصول، از جمله ترکیبات و مواد اولیه در صورت وجود، را در توضیحات کامل وارد کنید.',
            ),
        ),
        migrations.AlterField(
            model_name='productweightvariant', name='weight_grams',
            field=models.PositiveIntegerField(verbose_name='وزن (گرم)', validators=[MinValueValidator(1)]),
        ),
        migrations.AlterField(
            model_name='productweightvariant', name='price_toman',
            field=models.PositiveIntegerField(verbose_name='قیمت (تومان)', validators=[MinValueValidator(1)]),
        ),
    ]

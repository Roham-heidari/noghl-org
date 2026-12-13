from django.conf import settings
from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [
        ('shop', '0005_product_ingredients'),
        migrations.swappable_dependency(settings.AUTH_USER_MODEL),
    ]

    operations = [
        migrations.CreateModel(
            name='Favorite',
            fields=[
                ('id', models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name='ID')),
                ('user', models.ForeignKey(on_delete=models.CASCADE, related_name='favorites', to=settings.AUTH_USER_MODEL)),
                ('product', models.ForeignKey(on_delete=models.CASCADE, related_name='favorites', to='shop.product')),
            ],
            options={
                'constraints': [
                    models.UniqueConstraint(fields=['user', 'product'], name='unique_favorite_product_per_user'),
                ],
            },
        ),
    ]

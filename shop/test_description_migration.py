from django.db import connection
from django.db.migrations.executor import MigrationExecutor
from django.test import TransactionTestCase


class ProductDescriptionMigrationTests(TransactionTestCase):
    """Exercise real legacy rows before the summary column is removed."""
    migrate_from = [('shop', '0003_productweightvariant')]
    migrate_to = [('shop', '0004_unify_product_descriptions')]

    def test_all_legacy_information_and_ingredients_survive_field_removal(self):
        executor = MigrationExecutor(connection)
        executor.migrate(self.migrate_from)
        try:
            old_apps = executor.loader.project_state(self.migrate_from).apps
            Category = old_apps.get_model('shop', 'Category')
            Product = old_apps.get_model('shop', 'Product')
            category = Category.objects.create(title='نقل', slug='migration-noghl')
            examples = [
                ('ترکیبات: گردو، شکر و گلاب', 'محصول تازه', 'ترکیبات: گردو، شکر و گلاب\n\nمحصول تازه'),
                ('ترکیبات: بادام', '', 'ترکیبات: بادام'),
                ('نقل گردویی', 'نقل گردویی تازه؛ ترکیبات: گردو', 'نقل گردویی تازه؛ ترکیبات: گردو'),
                ('', 'ترکیبات: گل محمدی', 'ترکیبات: گل محمدی'),
            ]
            ids = []
            for index, (short, full, expected) in enumerate(examples):
                product = Product.objects.create(
                    category=category, title=f'محصول {index}', slug=f'migration-{index}',
                    short_description=short, description=full, price=12345, weight=500, stock=3,
                )
                ids.append(product.pk)
            executor = MigrationExecutor(connection)
            executor.migrate(self.migrate_to)
            new_apps = executor.loader.project_state(self.migrate_to).apps
            Product = new_apps.get_model('shop', 'Product')
            self.assertNotIn('short_description', {field.name for field in Product._meta.fields})
            for product_id, (_, _, expected) in zip(ids, examples):
                product = Product.objects.get(pk=product_id)
                self.assertEqual(product.description, expected)
                self.assertEqual((product.price, product.weight, product.stock), (12345, 500, 3))
        finally:
            # Other test classes must see the latest schema even on failure.
            executor = MigrationExecutor(connection)
            executor.migrate(executor.loader.graph.leaf_nodes())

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


class ProductIngredientsMigrationTests(TransactionTestCase):
    def test_only_matching_catalog_descriptions_supply_partial_ingredients(self):
        before = [('shop', '0004_unify_product_descriptions')]
        after = [('shop', '0005_product_ingredients')]
        executor = MigrationExecutor(connection)
        executor.migrate(before)
        try:
            old = executor.loader.project_state(before).apps
            category = old.get_model('shop', 'Category').objects.create(title='نقل', slug='noghl')
            products = old.get_model('shop', 'Product').objects
            examples = (
                ('نقل-گردویی-دارچینی', 'مغز گردو و عطر گرم و دلنشین دارچین', 'مغز گردو\nرایحهٔ دارچین'),
                ('نقل-گردویی', 'محصول با دستور تازه', ''),
                ('unrelated', 'وجود مغز گردو', ''),
            )
            for slug, description, _ in examples:
                products.create(slug=slug, title=slug, description=description, category=category, price=15000)

            executor = MigrationExecutor(connection)
            executor.migrate(after)
            migrated = executor.loader.project_state(after).apps.get_model('shop', 'Product')
            for slug, description, expected in examples:
                with self.subTest(slug=slug):
                    product = migrated.objects.get(slug=slug)
                    self.assertEqual(product.description, description)
                    self.assertEqual(product.ingredients, expected)
                    self.assertEqual(product.ingredients_partial, bool(expected))

            migrated.objects.create(
                slug='حلوا-هویج', title='حلوا هویج', description='با ترکیب هویج تازه', category_id=category.pk,
                ingredients='هویج\nشکر', ingredients_partial=True, price=15000,
            )
            migrated.objects.create(
                slug='گلاب', title='گلاب', description='از گلبرگ‌های گل محمدی', category_id=category.pk,
                ingredients='گلبرگ‌های گل محمدی', ingredients_partial=False, price=15000,
            )
            compact = [('shop', '0007_compact_ingredients')]
            executor = MigrationExecutor(connection)
            executor.migrate(compact)
            products = executor.loader.project_state(compact).apps.get_model('shop', 'Product').objects
            walnut = products.get(slug='نقل-گردویی-دارچینی')
            self.assertEqual(walnut.ingredients, 'شکر\nمغز گردو\nدارچین\nآب')
            self.assertTrue(walnut.ingredients_partial)
            self.assertEqual(products.get(slug='حلوا-هویج').ingredients, 'هویج\nشکر')
            self.assertEqual(products.get(slug='گلاب').ingredients, 'گلبرگ‌های گل محمدی')
            self.assertEqual(products.get(slug='نقل-گردویی').ingredients, '')
        finally:
            executor = MigrationExecutor(connection)
            executor.migrate(executor.loader.graph.leaf_nodes())

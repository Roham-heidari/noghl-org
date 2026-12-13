from io import StringIO

from django.core.management import call_command
from django.core.management.base import CommandError
from django.db import connection
from django.db.migrations.executor import MigrationExecutor
from django.test import TransactionTestCase

from shop.models import Favorite, Product


class ReleaseMigrationTests(TransactionTestCase):
    def setUp(self):
        self.addCleanup(self.restore_schema)

    def restore_schema(self):
        executor = MigrationExecutor(connection)
        executor.migrate(executor.loader.graph.leaf_nodes())

    def test_upgrade_from_live_schema_preserves_product_and_can_restart(self):
        old = MigrationExecutor(connection).migrate([('shop', '0003_productweightvariant')]).apps
        category = old.get_model('shop', 'Category').objects.create(title='نقل', slug='noghl')
        row = old.get_model('shop', 'Product').objects.create(
            category=category, title='نقل گردویی', slug='نقل-گردویی', short_description='تازه',
            description='وجود مغز گردو', price=15000, stock=7, is_featured=True,
        )
        call_command('migrate_release', stdout=StringIO())
        call_command('migrate_release', stdout=StringIO())

        product = Product.objects.get(pk=row.pk)
        self.assertEqual(product.description, 'تازه\n\nوجود مغز گردو')
        self.assertEqual((product.price, product.stock), (15000, 7))
        self.assertIn('مغز گردو', product.ingredients)
        self.assertFalse(Favorite.objects.exists())
        self.assertEqual(self.client.get('/', secure=True).status_code, 200)
        self.assertEqual(self.client.get(product.get_absolute_url(), secure=True).status_code, 200)

    def test_resume_from_previous_release_without_rerunning_description_merge(self):
        MigrationExecutor(connection).migrate([('shop', '0004_unify_product_descriptions')])
        call_command('migrate_release', stdout=StringIO())
        executor = MigrationExecutor(connection)
        self.assertFalse(executor.migration_plan(executor.loader.graph.leaf_nodes()))

    def test_unrelated_migration_stops_before_any_writes(self):
        MigrationExecutor(connection).migrate([('shop', '0003_productweightvariant'), ('sessions', None)])
        before = MigrationExecutor(connection).loader.applied_migrations
        with self.assertRaisesMessage(CommandError, 'Unexpected migration plan'):
            call_command('migrate_release', stdout=StringIO())
        self.assertEqual(set(MigrationExecutor(connection).loader.applied_migrations), set(before))

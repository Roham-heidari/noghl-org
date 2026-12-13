from django.core.management import call_command
from django.core.management.base import BaseCommand, CommandError
from django.db import connection, transaction
from django.db.migrations.executor import MigrationExecutor


# Review this list with the migration files in each schema-changing release.
RELEASE_PLAN = (
    ('shop', '0004_unify_product_descriptions'),
    ('shop', '0005_product_ingredients'),
    ('shop', '0006_favorites'),
    ('shop', '0007_compact_ingredients'),
)


class Command(BaseCommand):
    help = 'Apply the reviewed release plan or stop before changing an unexpected database.'

    def handle(self, *args, **options):
        if connection.vendor == 'postgresql':
            # Concurrent Liara instances must check the plan one at a time.
            with transaction.atomic(), connection.cursor() as cursor:
                cursor.execute("SELECT pg_advisory_xact_lock(hashtext('tatli.migrate_release'))")
                self.apply_release()
        else:
            self.apply_release()

    def apply_release(self):
        executor = MigrationExecutor(connection)
        executor.loader.check_consistent_history(connection)
        plan = executor.migration_plan(executor.loader.graph.leaf_nodes())
        if not plan:
            self.stdout.write('No migrations to apply.')
            return

        pending = tuple((migration.app_label, migration.name) for migration, _ in plan)
        self.stdout.write('Pending migrations: ' + ', '.join('.'.join(key) for key in pending))
        # A deployment may already have applied the first part of the release.
        # Only the remaining forward steps through the reviewed target are safe.
        if pending != RELEASE_PLAN[-len(pending):] or any(backwards for _, backwards in plan):
            raise CommandError('Unexpected migration plan. Review python manage.py migrate --plan.')

        call_command('migrate', *RELEASE_PLAN[-1], interactive=False, stdout=self.stdout)

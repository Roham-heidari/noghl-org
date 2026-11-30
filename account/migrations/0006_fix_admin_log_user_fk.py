
from django.db import migrations


def fix_admin_log_fk(apps, schema_editor):
    connection = schema_editor.connection

    if connection.vendor != "sqlite":
        return

    with connection.cursor() as cursor:
        cursor.execute("""
            CREATE TABLE django_admin_log_new (
                id INTEGER NOT NULL PRIMARY KEY AUTOINCREMENT,
                object_id TEXT NULL,
                object_repr VARCHAR(200) NOT NULL,
                action_flag SMALLINT UNSIGNED NOT NULL
                    CHECK (action_flag >= 0),
                change_message TEXT NOT NULL,
                content_type_id INTEGER NULL
                    REFERENCES django_content_type(id)
                    DEFERRABLE INITIALLY DEFERRED,
                user_id INTEGER NOT NULL
                    REFERENCES account_user(id)
                    DEFERRABLE INITIALLY DEFERRED,
                action_time DATETIME NOT NULL
            )
        """)

        cursor.execute("""
            INSERT INTO django_admin_log_new (
                id, object_id, object_repr, action_flag,
                change_message, content_type_id, user_id, action_time
            )
            SELECT
                id, object_id, object_repr, action_flag,
                change_message, content_type_id, user_id, action_time
            FROM django_admin_log
        """)

        cursor.execute("DROP TABLE django_admin_log")
        cursor.execute("""
            ALTER TABLE django_admin_log_new
            RENAME TO django_admin_log
        """)


class Migration(migrations.Migration):

    dependencies = [
        ("account", "0005_alter_user_national_id_nullable"),
        ("admin", "0003_logentry_add_action_flag_choices"),
    ]

    operations = [
        migrations.RunPython(
            fix_admin_log_fk,
            reverse_code=migrations.RunPython.noop,
        ),
    ]

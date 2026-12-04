"""
Fork: remove what upstream's billing app left in the database.

The billing and cloud apps (Stripe subscriptions for hosted servers) are deleted from the
fork. Django does not drop the tables of an app that is gone, so this drops them, forgets
the app's migrations, and removes its content types (their permissions go with them).
A database that never had billing passes through unchanged.
"""

from django.db import migrations

DROP_TABLES = """
DROP TABLE IF EXISTS billing_stripewebhookevent;
DROP TABLE IF EXISTS billing_subscription;
DELETE FROM django_migrations WHERE app = 'billing';
"""


def remove_content_types(apps, schema_editor):
    ContentType = apps.get_model('contenttypes', 'ContentType')
    ContentType.objects.filter(app_label='billing').delete()


class Migration(migrations.Migration):
    dependencies = [
        ('users', '0019_map_link_template'),
        ('contenttypes', '0002_remove_content_type_name'),
        ('auth', '0012_alter_user_first_name_max_length'),
    ]

    operations = [
        migrations.RunSQL(DROP_TABLES, reverse_sql=migrations.RunSQL.noop),
        migrations.RunPython(remove_content_types, migrations.RunPython.noop),
    ]

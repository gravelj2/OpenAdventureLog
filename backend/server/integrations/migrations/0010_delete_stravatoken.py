from django.db import migrations


class Migration(migrations.Migration):

    dependencies = [
        ('integrations', '0009_alter_endurainintegration_auth_method'),
    ]

    operations = [
        migrations.DeleteModel(
            name='StravaToken',
        ),
    ]

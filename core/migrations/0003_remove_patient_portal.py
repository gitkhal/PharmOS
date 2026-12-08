from django.db import migrations


class Migration(migrations.Migration):

    dependencies = [
        ('core', '0002_simplify'),
    ]

    operations = [
        migrations.RemoveField(
            model_name='patient',
            name='user',
        ),
        migrations.DeleteModel(
            name='MedicineRequest',
        ),
    ]

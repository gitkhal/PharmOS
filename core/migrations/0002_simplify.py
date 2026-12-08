import django.db.models.deletion
import django.core.validators
from django.conf import settings
from django.db import migrations, models

class Migration(migrations.Migration):
    dependencies = [('core','0001_initial'), migrations.swappable_dependency(settings.AUTH_USER_MODEL)]
    operations = [
        migrations.AddField(model_name='product', name='max_units_30_days', field=models.PositiveIntegerField(default=0)),
        migrations.AddField(model_name='product', name='max_sales_30_days', field=models.PositiveIntegerField(default=0)),
        migrations.AddField(model_name='patient', name='user', field=models.OneToOneField(blank=True,null=True,on_delete=django.db.models.deletion.SET_NULL,related_name='patient_profile',to=settings.AUTH_USER_MODEL)),
        migrations.DeleteModel(name='AuditEvent'),
        migrations.CreateModel(name='MedicineRequest', fields=[
            ('id',models.BigAutoField(auto_created=True,primary_key=True,serialize=False,verbose_name='ID')),
            ('quantity',models.PositiveIntegerField(validators=[django.core.validators.MinValueValidator(1)])),
            ('created_at',models.DateTimeField(auto_now_add=True)),
            ('status',models.CharField(choices=[('pending','Pending'),('completed','Completed'),('cancelled','Cancelled')],default='pending',max_length=12)),
            ('patient',models.ForeignKey(on_delete=django.db.models.deletion.PROTECT,related_name='requests',to='core.patient')),
            ('product',models.ForeignKey(on_delete=django.db.models.deletion.PROTECT,to='core.product')),
            ('prescription',models.ForeignKey(blank=True,null=True,on_delete=django.db.models.deletion.PROTECT,to='core.prescription')),
            ('sale',models.OneToOneField(blank=True,null=True,on_delete=django.db.models.deletion.PROTECT,to='core.sale')),
        ],options={'ordering':['-created_at','-id']}),
    ]

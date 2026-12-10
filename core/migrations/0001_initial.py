from decimal import Decimal
from django.conf import settings
from django.core.validators import MinValueValidator
from django.db import migrations, models
from django.db.models import Q
from django.utils import timezone


class Migration(migrations.Migration):
    initial = True
    dependencies = [migrations.swappable_dependency(settings.AUTH_USER_MODEL)]
    operations = [
        migrations.CreateModel(
            name='Supplier',
            fields=[
                ('id', models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name='ID')),
                ('name', models.CharField(max_length=100, unique=True)),
                ('contact', models.CharField(max_length=100, blank=True)),
                ('phone', models.CharField(max_length=40, blank=True)),
                ('email', models.EmailField(blank=True)),
                ('lead_days', models.PositiveIntegerField(default=7, validators=[MinValueValidator(1)])),
            ],
            options={
                'ordering': ['name'],
            },
        ),
        migrations.CreateModel(
            name='Product',
            fields=[
                ('id', models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name='ID')),
                ('name', models.CharField(max_length=120)),
                ('barcode', models.CharField(max_length=50, unique=True)),
                ('category', models.CharField(max_length=60, blank=True)),
                ('price', models.DecimalField(max_digits=9, decimal_places=2, validators=[MinValueValidator(Decimal('0.01'))])),
                ('cost', models.DecimalField(max_digits=9, decimal_places=2, default=0, validators=[MinValueValidator(Decimal('0'))])),
                ('low_stock_threshold', models.PositiveIntegerField(default=10)),
                ('requires_prescription', models.BooleanField(default=False)),
                ('supplier', models.ForeignKey('core.supplier', on_delete=models.PROTECT, null=True, blank=True, related_name='products')),
            ],
            options={
                'ordering': ['name', 'id'],
            },
        ),
        migrations.CreateModel(
            name='Batch',
            fields=[
                ('id', models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name='ID')),
                ('product', models.ForeignKey('core.product', on_delete=models.PROTECT, related_name='batches')),
                ('number', models.CharField(max_length=50)),
                ('expiry_date', models.DateField()),
                ('quantity', models.PositiveIntegerField(default=0)),
                ('created_at', models.DateTimeField(auto_now_add=True)),
            ],
            options={
                'ordering': ['expiry_date', 'id'],
                'constraints': [models.UniqueConstraint(fields=['product', 'number'], name='unique_product_batch')],
            },
        ),
        migrations.CreateModel(
            name='Patient',
            fields=[
                ('id', models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name='ID')),
                ('name', models.CharField(max_length=120)),
                ('phone', models.CharField(max_length=40, blank=True)),
                ('date_of_birth', models.DateField(blank=True, null=True)),
                ('notes', models.TextField(blank=True)),
                ('created_at', models.DateTimeField(auto_now_add=True)),
            ],
            options={
                'ordering': ['name', 'id'],
            },
        ),
        migrations.CreateModel(
            name='Prescription',
            fields=[
                ('id', models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name='ID')),
                ('patient', models.ForeignKey('core.patient', on_delete=models.PROTECT, related_name='prescriptions')),
                ('product', models.ForeignKey('core.product', on_delete=models.PROTECT)),
                ('reference', models.CharField(max_length=50, unique=True)),
                ('prescriber', models.CharField(max_length=100)),
                ('quantity', models.PositiveIntegerField(validators=[MinValueValidator(1)])),
                ('issued', models.DateField(default=timezone.localdate)),
                ('valid_until', models.DateField()),
                ('status', models.CharField(max_length=12, choices=[('open', 'Open'), ('dispensed', 'Dispensed'), ('cancelled', 'Cancelled')], default='open')),
            ],
            options={
                'ordering': ['-issued', '-id'],
            },
        ),
        migrations.CreateModel(
            name='Sale',
            fields=[
                ('id', models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name='ID')),
                ('created_at', models.DateTimeField(default=timezone.now)),
                ('total', models.DecimalField(max_digits=12, decimal_places=2, default=0)),
                ('patient', models.ForeignKey('core.patient', null=True, blank=True, on_delete=models.PROTECT, related_name='sales')),
                ('pharmacist', models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name='sales')),
                ('prescription', models.OneToOneField('core.prescription', null=True, blank=True, on_delete=models.PROTECT, related_name='sale')),
            ],
            options={
                'ordering': ['-created_at', '-id'],
            },
        ),
        migrations.CreateModel(
            name='SaleLine',
            fields=[
                ('id', models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name='ID')),
                ('sale', models.ForeignKey('core.sale', on_delete=models.CASCADE, related_name='lines')),
                ('product', models.ForeignKey('core.product', on_delete=models.PROTECT)),
                ('batch', models.ForeignKey('core.batch', on_delete=models.PROTECT)),
                ('quantity', models.PositiveIntegerField(validators=[MinValueValidator(1)])),
                ('unit_price', models.DecimalField(max_digits=9, decimal_places=2)),
                ('product_name', models.CharField(max_length=120)),
                ('batch_number', models.CharField(max_length=50)),
                ('expiry_date', models.DateField()),
            ],
        ),
        migrations.CreateModel(
            name='PurchaseOrder',
            fields=[
                ('id', models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name='ID')),
                ('supplier', models.ForeignKey('core.supplier', on_delete=models.PROTECT, related_name='orders')),
                ('created_by', models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT)),
                ('created_at', models.DateTimeField(default=timezone.now)),
                ('status', models.CharField(max_length=12, choices=[('draft', 'Draft'), ('ordered', 'Ordered'), ('received', 'Received'), ('cancelled', 'Cancelled')], default='draft')),
                ('note', models.CharField(max_length=200, blank=True)),
            ],
            options={
                'ordering': ['-created_at', '-id'],
            },
        ),
        migrations.CreateModel(
            name='OrderLine',
            fields=[
                ('id', models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name='ID')),
                ('order', models.ForeignKey('core.purchaseorder', on_delete=models.CASCADE, related_name='lines')),
                ('product', models.ForeignKey('core.product', on_delete=models.PROTECT)),
                ('quantity', models.PositiveIntegerField(validators=[MinValueValidator(1)])),
                ('received', models.PositiveIntegerField(default=0)),
                ('unit_cost', models.DecimalField(max_digits=9, decimal_places=2, validators=[MinValueValidator(Decimal('0'))])),
            ],
            options={
                'constraints': [models.UniqueConstraint(fields=['order', 'product'], name='unique_order_product'), models.CheckConstraint(condition=Q(received__lte=models.F('quantity')), name='received_not_over_order')],
            },
        ),
        migrations.CreateModel(
            name='AuditEvent',
            fields=[
                ('id', models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name='ID')),
                ('actor', models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, null=True, blank=True)),
                ('action', models.CharField(max_length=60)),
                ('detail', models.CharField(max_length=250)),
                ('created_at', models.DateTimeField(auto_now_add=True)),
            ],
            options={
                'ordering': ['-created_at', '-id'],
            },
        ),
    ]

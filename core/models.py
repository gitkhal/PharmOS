from decimal import Decimal
from datetime import timedelta
from django.conf import settings
from django.core.validators import MinValueValidator
from django.db import models
from django.db.models import Q
from django.utils import timezone


class Supplier(models.Model):

    name = models.CharField(max_length=100, unique=True)
    contact = models.CharField(max_length=100, blank=True)
    phone = models.CharField(max_length=40, blank=True)
    email = models.EmailField(blank=True)
    lead_days = models.PositiveIntegerField(default=7, validators=[MinValueValidator(1)])
    class Meta:
        ordering = ['name']
    def __str__(self):
        return self.name


class Product(models.Model):

    name = models.CharField(max_length=120)
    barcode = models.CharField(max_length=50, unique=True)
    category = models.CharField(max_length=60, blank=True)
    price = models.DecimalField(max_digits=9, decimal_places=2, validators=[MinValueValidator(Decimal('0.01'))])
    cost = models.DecimalField(max_digits=9, decimal_places=2, default=0, validators=[MinValueValidator(Decimal('0'))])
    low_stock_threshold = models.PositiveIntegerField(default=10)

    max_units_30_days = models.PositiveIntegerField(default=0)
    max_sales_30_days = models.PositiveIntegerField(default=0)
    requires_prescription = models.BooleanField(default=False)
    supplier = models.ForeignKey(Supplier, on_delete=models.PROTECT, null=True, blank=True, related_name='products')
    class Meta:
        ordering = ['name', 'id']
    @property
    def available(self):

        return sum(b.quantity for b in self.batches.all() if not b.expired)

    @property
    def expiring(self):
        soon = timezone.localdate() + timedelta(days=60)
        return sum(b.quantity for b in self.batches.all() if not b.expired and b.expiry_date <= soon)

    @property
    def expired_units(self):
        return sum(b.quantity for b in self.batches.all() if b.expired)

    def __str__(self):
        return self.name


class Batch(models.Model):

    product = models.ForeignKey(Product, on_delete=models.PROTECT, related_name='batches')
    number = models.CharField(max_length=50)
    expiry_date = models.DateField()
    quantity = models.PositiveIntegerField(default=0)
    created_at = models.DateTimeField(auto_now_add=True)
    class Meta:
        ordering = ['expiry_date', 'id']
        constraints = [models.UniqueConstraint(fields=['product', 'number'], name='unique_product_batch')]
    @property
    def expired(self):

        return self.expiry_date <= timezone.localdate()
    def __str__(self):
        return f'{self.product.name} / {self.number}'


class Patient(models.Model):

    name = models.CharField(max_length=120)
    phone = models.CharField(max_length=40, blank=True)
    date_of_birth = models.DateField(blank=True, null=True)
    notes = models.TextField(blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    class Meta:
        ordering = ['name', 'id']
    def __str__(self):
        return self.name


class Prescription(models.Model):

    class Status(models.TextChoices):
        OPEN = 'open', 'Open'
        DISPENSED = 'dispensed', 'Dispensed'
        CANCELLED = 'cancelled', 'Cancelled'
    patient = models.ForeignKey(Patient, on_delete=models.PROTECT, related_name='prescriptions')
    product = models.ForeignKey(Product, on_delete=models.PROTECT)
    reference = models.CharField(max_length=50, unique=True)
    prescriber = models.CharField(max_length=100)
    quantity = models.PositiveIntegerField(validators=[MinValueValidator(1)])
    issued = models.DateField(default=timezone.localdate)
    valid_until = models.DateField()
    status = models.CharField(max_length=12, choices=Status.choices, default=Status.OPEN)
    class Meta:
        ordering = ['-issued', '-id']
    def __str__(self):
        return f'{self.reference} | {self.patient.name} | {self.product.name}'


class Sale(models.Model):

    created_at = models.DateTimeField(default=timezone.now)
    total = models.DecimalField(max_digits=12, decimal_places=2, default=0)
    patient = models.ForeignKey(Patient, null=True, blank=True, on_delete=models.PROTECT, related_name='sales')
    pharmacist = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name='sales')
    prescription = models.OneToOneField(Prescription, null=True, blank=True, on_delete=models.PROTECT, related_name='sale')
    class Meta:
        ordering = ['-created_at', '-id']
    def __str__(self):
        return f'Sale #{self.pk}'


class SaleLine(models.Model):

    sale = models.ForeignKey(Sale, on_delete=models.CASCADE, related_name='lines')
    product = models.ForeignKey(Product, on_delete=models.PROTECT)
    batch = models.ForeignKey(Batch, on_delete=models.PROTECT)
    quantity = models.PositiveIntegerField(validators=[MinValueValidator(1)])
    unit_price = models.DecimalField(max_digits=9, decimal_places=2)
    product_name = models.CharField(max_length=120)
    batch_number = models.CharField(max_length=50)
    expiry_date = models.DateField()
    @property
    def subtotal(self):
        return self.quantity * self.unit_price


class PurchaseOrder(models.Model):

    class Status(models.TextChoices):
        DRAFT = 'draft', 'Draft'
        ORDERED = 'ordered', 'Ordered'
        RECEIVED = 'received', 'Received'
        CANCELLED = 'cancelled', 'Cancelled'
    supplier = models.ForeignKey(Supplier, on_delete=models.PROTECT, related_name='orders')
    created_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT)
    created_at = models.DateTimeField(default=timezone.now)
    status = models.CharField(max_length=12, choices=Status.choices, default=Status.DRAFT)
    note = models.CharField(max_length=200, blank=True)
    class Meta:
        ordering = ['-created_at', '-id']
    @property
    def total(self):
        return sum((line.quantity * line.unit_cost for line in self.lines.all()), Decimal('0'))
    def __str__(self):
        return f'PO-{self.pk:04d}' if self.pk else 'New order'


class OrderLine(models.Model):

    order = models.ForeignKey(PurchaseOrder, on_delete=models.CASCADE, related_name='lines')
    product = models.ForeignKey(Product, on_delete=models.PROTECT)
    quantity = models.PositiveIntegerField(validators=[MinValueValidator(1)])
    received = models.PositiveIntegerField(default=0)
    unit_cost = models.DecimalField(max_digits=9, decimal_places=2, validators=[MinValueValidator(Decimal('0'))])
    class Meta:
        constraints = [
            models.UniqueConstraint(fields=['order', 'product'], name='unique_order_product'),
            models.CheckConstraint(condition=Q(received__lte=models.F('quantity')), name='received_not_over_order'),
        ]
    @property
    def remaining(self):
        return self.quantity - self.received

from django.db import transaction
from django.db.models import F
from django.utils import timezone
from core.models import Batch, Product

EXPIRY_WARNING_DAYS = 60


def inventory_queryset():

    return Product.objects.select_related('supplier').prefetch_related('batches')


def eligible_batches(product_id):

    return Batch.objects.filter(product_id=product_id, quantity__gt=0,
        expiry_date__gt=timezone.localdate()).order_by('expiry_date', 'id')


@transaction.atomic
def receive_batch(product, number, expiry, quantity, actor):

    if quantity < 1:
        raise ValueError('Received quantity must be positive.')
    if expiry <= timezone.localdate():
        raise ValueError('Cannot receive an expired batch.')
    number = number.strip().upper()
    if not number:
        raise ValueError('Enter a batch number.')
    batch, created = Batch.objects.get_or_create(product=product, number=number,
        defaults={'expiry_date': expiry, 'quantity': 0})
    if batch.expiry_date != expiry:
        raise ValueError('This batch number already exists with a different expiry date.')
    Batch.objects.filter(pk=batch.pk).update(quantity=F('quantity') + quantity)
    batch.refresh_from_db()
    return batch


@transaction.atomic
def adjust_batch(batch, new_quantity, reason, actor):

    if new_quantity < 0 or not reason.strip():
        raise ValueError('Enter a non-negative quantity and a reason.')
    current = Batch.objects.select_for_update().get(pk=batch.pk)
    old = current.quantity

    if Batch.objects.filter(pk=current.pk, quantity=old).update(quantity=new_quantity) != 1:
        raise ValueError('Stock changed. Please retry.')

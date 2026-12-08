from decimal import Decimal
from datetime import timedelta
from django.db import transaction
from django.db.models import F
from django.utils import timezone
from core.models import Batch, Product, Prescription, Sale, SaleLine
from .stock import eligible_batches


def allocate(product_id, quantity):

    if quantity < 1:
        raise ValueError('Quantity must be at least 1.')
    remaining = quantity
    allocation = []
    for batch in eligible_batches(product_id):
        units = min(remaining, batch.quantity)
        allocation.append((batch, units))
        remaining -= units
        if remaining == 0:
            return allocation
    raise ValueError(f'Insufficient unexpired stock: {quantity - remaining} available.')


def cart_preview(cart):

    rows, total = [], Decimal('0')
    for key, quantity in cart.items():
        product = Product.objects.filter(pk=int(key)).first()
        if product is None:
            raise ValueError('A product is no longer available. Clear the cart and retry.')
        quantity = int(quantity)
        if quantity < 1:
            raise ValueError('Invalid quantity in cart.')
        subtotal = product.price * quantity
        try:
            allocations, problem = allocate(product.pk, quantity), ''
        except ValueError as exc:
            allocations, problem = [], str(exc)
        rows.append({'product': product, 'quantity': quantity, 'subtotal': subtotal,
            'allocations': allocations, 'problem': problem})
        total += subtotal
    return rows, total


def check_limit(product, quantity, patient):

    unit_limit = product.max_units_30_days
    sale_limit = product.max_sales_30_days
    if not unit_limit and not sale_limit:
        return
    if patient is None:
        raise ValueError('A named patient is required for this product’s dispensing limit.')
    since = timezone.now() - timedelta(days=30)
    previous = SaleLine.objects.filter(product=product, sale__patient=patient, sale__created_at__gte=since)
    previous = list(previous)
    used = sum(line.quantity for line in previous)

    visits = len({line.sale_id for line in previous})
    if unit_limit and used + quantity > unit_limit:
        raise ValueError(f'{product.name}: 30-day unit limit exceeded ({used} already dispensed; limit {unit_limit}).')
    if sale_limit and visits + 1 > sale_limit:
        raise ValueError(f'{product.name}: 30-day purchase frequency limit exceeded (limit {sale_limit}).')

@transaction.atomic
def checkout(cart, actor, patient=None, prescription=None):

    if not cart:
        raise ValueError('The sale is empty.')
    rows, total = cart_preview(cart)
    if total > Decimal('9999999999.99'):
        raise ValueError('Sale total is too large. Split this transaction.')
    if any(row['problem'] for row in rows):
        raise ValueError('Stock has changed. Review the cart before checkout.')
    required = [row for row in rows if row['product'].requires_prescription]

    if required and prescription is None:
        raise ValueError('A recorded prescription is required for this product.')
    if len(required) > 1:
        raise ValueError('Dispense prescription products in separate sales.')
    if prescription is not None:
        rx = Prescription.objects.select_for_update().get(pk=prescription.pk)
        if rx.status != Prescription.Status.OPEN or rx.valid_until < timezone.localdate() or rx.issued > timezone.localdate():
            raise ValueError('This prescription is not currently valid.')
        if patient and patient.pk != rx.patient_id:
            raise ValueError('Prescription does not belong to the selected patient.')
        patient = rx.patient
        match = next((row for row in rows if row['product'].pk == rx.product_id), None)
        if not match or match['quantity'] != rx.quantity:
            raise ValueError('The cart must include the exact product and quantity on this prescription.')
        if required and required[0]['product'].pk != rx.product_id:
            raise ValueError('Prescription does not match the prescription-only product.')

        if Prescription.objects.filter(pk=rx.pk, status=Prescription.Status.OPEN).update(status=Prescription.Status.DISPENSED) != 1:
            raise ValueError('This prescription has already been processed.')
        prescription = rx

    for row in rows:
        check_limit(row['product'], row['quantity'], patient)
    sale = Sale.objects.create(patient=patient, pharmacist=actor, prescription=prescription, total=total)

    for row in rows:
        product = row['product']
        for batch, units in row['allocations']:
            changed = Batch.objects.filter(pk=batch.pk, quantity__gte=units,
                expiry_date__gt=timezone.localdate()).update(quantity=F('quantity') - units)
            if changed != 1:
                raise ValueError('Stock changed during checkout. Please try again.')
            SaleLine.objects.create(sale=sale, product=product, batch=batch, quantity=units,
                unit_price=product.price, product_name=product.name, batch_number=batch.number,
                expiry_date=batch.expiry_date)

    return sale

from django.db import transaction
from django.db.models import F
from core.models import OrderLine, PurchaseOrder
from .forecast import recommendations
from .stock import receive_batch


@transaction.atomic
def draft_from_recommendations(product_ids, actor, days=30, place=False):

    if place and not actor.is_staff:
        raise ValueError("Manager privileges are required to place orders.")
    wanted = set(product_ids)
    selected = [row for row in recommendations(days) if row['product'].pk in wanted
        and row['suggested'] > 0 and row['product'].supplier_id]
    if not selected:
        raise ValueError('Choose at least one actionable recommendation with a supplier.')
    drafts = {}
    for row in selected:
        product = row['product']
        if product.supplier_id not in drafts:
            drafts[product.supplier_id] = PurchaseOrder.objects.create(supplier=product.supplier,
                created_by=actor, status='ordered' if place else 'draft', note='Created from Smart Stock recommendations')
        OrderLine.objects.create(order=drafts[product.supplier_id], product=product,
            quantity=row['suggested'], unit_cost=product.cost)
    return list(drafts.values())


@transaction.atomic
def receive_order_line(line, number, expiry, quantity, actor):

    line = OrderLine.objects.select_related('order', 'product').get(pk=line.pk)
    if line.order.status != PurchaseOrder.Status.ORDERED:
        raise ValueError('Only approved orders can be received.')
    if quantity < 1 or quantity > line.remaining:
        raise ValueError(f'Enter between 1 and {line.remaining} remaining units.')

    updated = OrderLine.objects.filter(pk=line.pk, received__lte=F('quantity') - quantity,
        order__status=PurchaseOrder.Status.ORDERED).update(received=F('received') + quantity)
    if updated != 1:
        raise ValueError('Order changed. Please retry.')
    receive_batch(line.product, number, expiry, quantity, actor)
    if not line.order.lines.filter(received__lt=F('quantity')).exists():
        line.order.status = PurchaseOrder.Status.RECEIVED
        line.order.save(update_fields=['status'])

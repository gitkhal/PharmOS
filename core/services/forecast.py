from datetime import timedelta
from math import ceil, floor
from django.utils import timezone
from core.models import OrderLine, SaleLine
from .stock import inventory_queryset


def recommendations(days=30):

    days = max(7, min(90, int(days)))
    today = timezone.localdate()
    start = today - timedelta(days=days)
    rows = []
    for product in inventory_queryset():

        sold = sum(SaleLine.objects.filter(product=product, sale__created_at__date__gte=start,
            sale__created_at__date__lt=today).values_list('quantity', flat=True))
        rate = sold / days
        lead = product.supplier.lead_days if product.supplier else 7
        incoming = 0
        for line in OrderLine.objects.filter(product=product, order__status__in=['draft','ordered']):
            incoming += line.remaining

        cover = product.available / rate if rate else None
        target = ceil(rate * (lead + 14)) + product.low_stock_threshold
        suggested = max(0, target - product.available - incoming)

        days_until_order = max(0, floor((product.available - product.low_stock_threshold) / rate - lead)) if rate else 0
        order_date = today + timedelta(days=days_until_order) if suggested else None
        if not rate and product.available > product.low_stock_threshold:
            order_date = None
        risk = 'High' if product.available <= product.low_stock_threshold or (cover is not None and cover <= lead) else ('Watch' if suggested else 'Normal')
        rows.append(dict(product=product, sold=sold, days=days, daily_rate=rate, forecast=ceil(rate*30), cover=cover,
            lead=lead, incoming=incoming, target=target, suggested=suggested, risk=risk,
            cost=product.cost*suggested, has_history=bool(sold), order_date=order_date))
    return sorted(rows, key=lambda r: (r['risk']!='High', -r['suggested'], r['product'].name))

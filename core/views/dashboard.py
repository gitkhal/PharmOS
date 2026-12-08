from datetime import timedelta
from django.contrib.auth.decorators import login_required
from django.db.models import Sum
from django.shortcuts import render
from django.utils import timezone
from core.models import Batch, Prescription, Sale
from core.services.stock import inventory_queryset, EXPIRY_WARNING_DAYS
from core.services.forecast import recommendations


@login_required
def dashboard(request):
    today = timezone.localdate()
    products = list(inventory_queryset())
    low = sorted([p for p in products if p.available <= p.low_stock_threshold], key=lambda p: p.available)
    expiry = Batch.objects.filter(quantity__gt=0, expiry_date__gt=today,
        expiry_date__lte=today + timedelta(days=EXPIRY_WARNING_DAYS)).select_related('product')
    today_sales = Sale.objects.filter(created_at__date=today)
    sales_total = today_sales.aggregate(total=Sum('total'))['total'] or 0
    start = today - timedelta(days=6)

    values = []
    for offset in range(7):
        day = start + timedelta(days=offset)
        amount = Sale.objects.filter(created_at__date=day).aggregate(total=Sum('total'))['total'] or 0
        values.append({'day': day.strftime('%a'), 'amount': amount})
    highest = max([float(v['amount']) for v in values] + [1])
    for v in values:
        v['height'] = round(float(v['amount']) / highest * 100)
    smart = [r for r in recommendations() if r['suggested'] > 0]
    return render(request, 'core/dashboard.html', {'section': 'dashboard', 'product_count': len(products),
        'low_count': len(low), 'low': low[:5], 'expiry_count': expiry.count(), 'expiry': expiry[:4],
        'sales_total': sales_total, 'sale_count': today_sales.count(), 'recent_sales': Sale.objects.select_related('patient')[:5],
        'rx_count': Prescription.objects.filter(status='open', valid_until__gte=today, issued__lte=today).count(),
        'smart_count': len(smart), 'smart_top': smart[:3], 'chart': values, 'today': today})

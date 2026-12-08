from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.db import DatabaseError
from django.shortcuts import redirect, render
from django.views.decorators.http import require_POST
from core.services.forecast import recommendations
from core.services.orders import draft_from_recommendations


@login_required
def smart_stock(request):
    try:
        days = max(7, min(90, int(request.GET.get("days", 30))))
    except ValueError:
        days = 30
    rows = recommendations(days)
    active = [r for r in rows if r['suggested'] > 0]
    mode = request.GET.get('filter', 'action')
    return render(request, 'core/smart.html', {'section': 'smart', 'rows': rows if mode == 'all' else active,
        'mode': mode, 'days': days, 'action_count': len(active), 'high_count': sum(r['risk'] == 'High' for r in rows),
        'estimated_cost': sum(r['cost'] for r in active), 'units': sum(r['suggested'] for r in active)})


@login_required
@require_POST
def smart_draft(request):
    selected = [int(pk) for pk in request.POST.getlist('products') if pk.isdigit()]
    try:
        days = max(7, min(90, int(request.POST.get("days", 30))))
        place = request.POST.get("action") == "place"
        drafts = draft_from_recommendations(selected, request.user, days, place) 
        messages.success(request, f'{len(drafts)} purchase order(s) recorded as ' + ('ordered.' if place else 'drafts.'))
        if len(drafts) == 1:
            return redirect('order_detail', pk=drafts[0].pk)
        return redirect('orders')
    except (ValueError, DatabaseError) as exc:
        messages.error(request, str(exc) if isinstance(exc, ValueError) else 'Could not create drafts. Please retry.')
        return redirect('smart_stock')

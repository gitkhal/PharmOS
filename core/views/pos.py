from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.db import DatabaseError
from django.db.models import Q
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.views.decorators.http import require_POST
from core.forms import CheckoutForm
from core.models import Product, Sale, Patient, Prescription
from core.services.sales import allocate, cart_preview, checkout
from core.services.stock import inventory_queryset
from .common import form_errors


@login_required
def pos(request):
    cart = request.session.get('cart', {})
    q = request.GET.get('q', '').strip()

    products = inventory_queryset()
    if q:
        products = products.filter(Q(barcode=q) | Q(name__icontains=q))
    try:
        rows, total = cart_preview(cart)
    except (ValueError, TypeError):
        request.session['cart'] = {}
        rows, total = [], 0
        messages.error(request, 'An invalid cart was cleared.')
    initial = {}
    if request.GET.get('patient', '').isdigit():
        initial['patient'] = request.GET['patient']
    if request.GET.get('rx', '').isdigit():
        initial['prescription'] = request.GET['rx']
    return render(request, 'core/pos.html', {'section': 'pos', 'rows': rows, 'total': total,
        'products': products[:12], 'q': q, 'checkout_form': CheckoutForm(initial=initial),
        'selected_rx': initial.get('prescription', ''), 'selected_patient': initial.get('patient', '')})


@login_required
@require_POST
def cart_change(request):
    cart = request.session.get('cart', {})
    action = request.POST.get('action')
    q = request.POST.get('search', '').strip()

    from urllib.parse import urlencode
    context = {k: request.POST[k] for k in ('patient', 'rx') if request.POST.get(k, '').isdigit()}
    def back(search=''):
        params = {**context, **({'q': search} if search else {})}
        return redirect(reverse('pos') + ('?' + urlencode(params) if params else ''))
    if action == 'clear':
        request.session['cart'] = {}
        return back()
    if action == 'remove':
        cart.pop(request.POST.get('product_id', ''), None)
        request.session['cart'] = cart
        return back()
    if action != 'add':
        messages.error(request, 'Unknown cart action.')
        return back()
    try:
        quantity = int(request.POST.get('quantity', '1'))
        if not 1 <= quantity <= 1000000:
            raise ValueError
    except ValueError:
        messages.error(request, 'Enter a positive whole quantity.')
        return back(q)
    product_id = request.POST.get('product_id', '')
    if product_id.isdigit():
        product = Product.objects.filter(pk=int(product_id)).first()
    else:
        if not q:
            messages.error(request, 'Scan a barcode or enter a medicine name.')
            return back()
        product = Product.objects.filter(barcode=q).first()
        if product is None:
            matches = list(Product.objects.filter(name__icontains=q)[:2])
            if len(matches) > 1:
                messages.info(request, 'Multiple matches. Select the correct product below.')
                return back(q)
            product = matches[0] if matches else None
    if not product:
        messages.error(request, 'Medicine not found.')
        return back(q)
    key = str(product.pk)
    try:
        wanted = int(cart.get(key, 0)) + quantity
        allocate(product.pk, wanted)
        cart[key] = wanted
        request.session['cart'] = cart
        messages.success(request, f'{quantity} × {product.name} added.')
    except ValueError as exc:
        messages.error(request, str(exc))
    return back()


@login_required
@require_POST
def complete_sale(request):
    form = CheckoutForm(request.POST)
    if form.is_valid():
        try:
            sale = checkout(request.session.get('cart', {}), request.user, **form.cleaned_data)
            request.session['cart'] = {}
            messages.success(request, 'Sale recorded and stock deducted by earliest expiry.')
            return redirect('receipt', pk=sale.pk)
        except (ValueError, DatabaseError, Prescription.DoesNotExist) as exc:
            messages.error(request, str(exc) if isinstance(exc, ValueError) else 'Checkout could not be completed. No partial sale was saved. Retry.')
    else:
        form_errors(request, form)
    from urllib.parse import urlencode
    context = {key: request.POST[field] for key, field in [('patient', 'patient'), ('rx', 'prescription')]
        if request.POST.get(field, '').isdigit()}
    return redirect(reverse('pos') + ('?' + urlencode(context) if context else ''))


@login_required
def sales_history(request):
    q = request.GET.get('q', '').strip()
    sales = Sale.objects.select_related('patient', 'pharmacist')
    if q:
        query = Q(patient__name__icontains=q) | Q(pharmacist__username__icontains=q)
        if q.isdigit():
            query |= Q(pk=int(q))
        sales = sales.filter(query)
    from django.core.paginator import Paginator
    page = Paginator(sales, 25).get_page(request.GET.get('page'))
    return render(request, 'core/sales_history.html', {'section': 'pos', 'page': page, 'q': q})


@login_required
def receipt(request, pk):
    sale = get_object_or_404(Sale.objects.select_related('patient', 'pharmacist', 'prescription').prefetch_related('lines'), pk=pk)
    return render(request, 'core/receipt.html', {'section': 'pos', 'sale': sale})

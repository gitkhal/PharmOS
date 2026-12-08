from datetime import timedelta
from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.db import DatabaseError, transaction
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.utils import timezone
from django.views.decorators.http import require_POST
from core.forms import ProductForm, ReceiveForm, AdjustForm
from core.models import Product, Batch
from core.services.stock import inventory_queryset, receive_batch, adjust_batch
from .common import form_page, form_errors


@login_required
def inventory(request):
    products = list(inventory_queryset())
    q = request.GET.get('q', '').strip()
    mode = request.GET.get('filter', 'all')
    if q:

        term = q.lower()
        products = [p for p in products if term in p.name.lower() or term in p.barcode.lower()
                    or term in p.category.lower() or any(term in b.number.lower() for b in p.batches.all())]
    if mode == 'low':
        products = [p for p in products if p.available <= p.low_stock_threshold]
    elif mode == 'expiry':
        products = [p for p in products if p.expiring > 0]
    elif mode == 'expired':
        products = [p for p in products if p.expired_units > 0]
    else:
        mode = 'all'
    return render(request, 'core/inventory.html', {'section': 'inventory', 'products': products,
        'q': q, 'mode': mode, 'count': len(products)})


@login_required
def product_form(request, pk=None):
    product = get_object_or_404(Product, pk=pk) if pk else None
    form = ProductForm(request.POST if request.method == 'POST' else None, instance=product, manager=request.user.is_staff)
    if request.method == 'POST' and form.is_valid():
        try:
            saved = form.save()

            messages.success(request, 'Product saved. Stock is managed by batches.')
            return redirect('product_detail', pk=saved.pk)
        except DatabaseError:
            form.add_error(None, 'Could not save. Check the barcode and retry.')
    return form_page(request, form, 'Edit product' if pk else 'New product', 'inventory',
        reverse('product_detail', args=[pk]) if pk else reverse('inventory'),
        'The barcode identifies a product; each physical batch has its own expiry and quantity.')


@login_required
def product_detail(request, pk):
    product = get_object_or_404(inventory_queryset(), pk=pk)
    batches = product.batches.all()
    return render(request, 'core/product.html', {'section': 'inventory', 'product': product, 'batches': batches,
        'receive_form': ReceiveForm(), 'today': timezone.localdate(), 'soon': timezone.localdate() + timedelta(days=60)})


@login_required
@require_POST
def batch_receive(request, pk):
    product = get_object_or_404(Product, pk=pk)
    form = ReceiveForm(request.POST)
    if form.is_valid():
        try:
            receive_batch(product, actor=request.user, **form.cleaned_data)
            messages.success(request, 'Batch received and inventory updated.')
        except (ValueError, DatabaseError) as exc:
            messages.error(request, str(exc) if isinstance(exc, ValueError) else 'Stock update failed. Please retry.')
    else:
        form_errors(request, form)
    return redirect('product_detail', pk=pk)


@login_required
def batch_adjust(request, pk):
    batch = get_object_or_404(Batch.objects.select_related('product'), pk=pk)
    form = AdjustForm(request.POST if request.method == 'POST' else None, initial={'quantity': batch.quantity})
    if request.method == 'POST' and form.is_valid():
        try:
            adjust_batch(batch, form.cleaned_data['quantity'], form.cleaned_data['reason'], request.user)
            messages.success(request, 'Stock correction saved.')
            return redirect('product_detail', pk=batch.product_id)
        except (ValueError, DatabaseError) as exc:
            form.add_error(None, str(exc) if isinstance(exc, ValueError) else 'Stock changed. Retry.')
    return form_page(request, form, 'Adjust batch ' + batch.number, 'inventory', reverse('product_detail', args=[batch.product_id]),
        'Use for damage, expired stock removal or physical stock counts. Enter a reason to confirm the correction.')

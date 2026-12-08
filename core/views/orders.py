from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.db import DatabaseError, transaction
from django.db.models import F
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.views.decorators.http import require_POST
from core.forms import SupplierForm, OrderForm, OrderLineForm, ReceiveForm
from core.models import Supplier, PurchaseOrder, OrderLine
from core.services.orders import receive_order_line
from .common import form_page, form_errors, manager_required


@login_required
def orders(request):
    mode = request.GET.get('tab', 'orders')
    records = PurchaseOrder.objects.select_related('supplier', 'created_by').prefetch_related('lines')
    return render(request, 'core/orders.html', {'section': 'orders', 'tab': mode,
        'orders': records, 'suppliers': Supplier.objects.all()})


@login_required
def supplier_form(request, pk=None):
    supplier = get_object_or_404(Supplier, pk=pk) if pk else None
    form = SupplierForm(request.POST if request.method == 'POST' else None, instance=supplier)
    if request.method == 'POST' and form.is_valid():
        saved = form.save()

        messages.success(request, 'Supplier saved.')
        return redirect(reverse('orders') + '?tab=suppliers')
    return form_page(request, form, 'Edit supplier' if pk else 'New supplier', 'orders', reverse('orders') + '?tab=suppliers')


@login_required
def order_create(request):
    form = OrderForm(request.POST if request.method == 'POST' else None)
    if request.method == 'POST' and form.is_valid():
        with transaction.atomic():
            order = form.save(commit=False)
            order.created_by = request.user
            order.save()

        messages.success(request, 'Draft created. Add products before approval.')
        return redirect('order_detail', pk=order.pk)
    return form_page(request, form, 'New purchase order', 'orders', reverse('orders'), 'Create a draft for a supplier.')


@login_required
def order_detail(request, pk):
    order = get_object_or_404(PurchaseOrder.objects.select_related('supplier', 'created_by'), pk=pk)
    return render(request, 'core/order.html', {'section': 'orders', 'order': order,
        'lines': order.lines.select_related('product'), 'line_form': OrderLineForm(supplier=order.supplier)})


@login_required
@require_POST
def order_line_add(request, pk):
    order = get_object_or_404(PurchaseOrder, pk=pk)
    form = OrderLineForm(request.POST, supplier=order.supplier)
    if order.status != PurchaseOrder.Status.DRAFT:
        messages.error(request, 'Only drafts can be edited.')
    elif form.is_valid():
        try:
            with transaction.atomic():

                current = PurchaseOrder.objects.get(pk=pk)
                if current.status != PurchaseOrder.Status.DRAFT:
                    raise ValueError('This draft has already been approved.')
                product = form.cleaned_data['product']
                OrderLine.objects.update_or_create(order=current, product=product,
                    defaults={'quantity': form.cleaned_data['quantity'], 'unit_cost': product.cost})

            messages.success(request, 'Draft line saved (existing product quantity replaced).')
        except (ValueError, DatabaseError) as exc:
            messages.error(request, str(exc) if isinstance(exc, ValueError) else 'Unable to save line. Retry.')
    else:
        form_errors(request, form)
    return redirect('order_detail', pk=pk)


@login_required
@require_POST
def order_line_remove(request, pk):
    line = get_object_or_404(OrderLine.objects.select_related('order'), pk=pk)
    order_id = line.order_id
    with transaction.atomic():
        if line.order.status == PurchaseOrder.Status.DRAFT:
            OrderLine.objects.filter(pk=pk, order__status=PurchaseOrder.Status.DRAFT).delete()

            messages.success(request, 'Line removed.')
        else:
            messages.error(request, 'Only drafts can be edited.')
    return redirect('order_detail', pk=order_id)


@manager_required
@require_POST
def order_transition(request, pk):
    order = get_object_or_404(PurchaseOrder, pk=pk)
    action = request.POST.get('action')
    with transaction.atomic():
        if action == 'approve' and order.status == 'draft' and order.lines.exists():
            changed = PurchaseOrder.objects.filter(pk=pk, status='draft').update(status='ordered')
            if changed:

                messages.success(request, 'Order approved. Receive each delivery when it arrives.')
            else:
                messages.error(request, 'Order changed. Retry.')
        elif action == 'cancel' and order.status in ('draft', 'ordered') and not order.lines.filter(received__gt=0).exists():
            changed = PurchaseOrder.objects.filter(pk=pk, status=order.status).update(status='cancelled')
            if changed:

                messages.success(request, 'Order cancelled.')
            else:
                messages.error(request, 'Order changed. Retry.')
        else:
            messages.error(request, 'This order cannot make that transition.')
    return redirect('order_detail', pk=pk)


@login_required
def order_receive(request, pk):
    line = get_object_or_404(OrderLine.objects.select_related('order', 'product'), pk=pk)
    if line.order.status != 'ordered' or line.remaining <= 0:
        messages.error(request, 'No outstanding approved units on this line.')
        return redirect('order_detail', pk=line.order_id)
    form = ReceiveForm(request.POST if request.method == 'POST' else None, initial={'quantity': line.remaining})
    if request.method == 'POST' and form.is_valid():
        try:
            receive_order_line(line, actor=request.user, **form.cleaned_data)
            messages.success(request, 'Delivery received. Inventory and order updated.')
            return redirect('order_detail', pk=line.order_id)
        except (ValueError, DatabaseError) as exc:
            form.add_error(None, str(exc) if isinstance(exc, ValueError) else 'Unable to receive. No partial update was saved.')
    return form_page(request, form, 'Receive ' + line.product.name, 'orders', reverse('order_detail', args=[line.order_id]),
        f'{line.remaining} units outstanding on {line.order}. Partial delivery is supported.', 'Receive stock')

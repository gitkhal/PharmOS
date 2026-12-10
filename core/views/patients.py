from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.db import DatabaseError, transaction
from django.db.models import Q
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.utils import timezone
from django.views.decorators.http import require_POST
from core.forms import PatientForm, PrescriptionForm
from core.models import Patient, Prescription
from .common import form_page


@login_required
def patients(request):
    q = request.GET.get('q', '').strip()
    mode = request.GET.get('filter', 'all')
    records = Patient.objects.all()
    if q:
        records = records.filter(Q(name__icontains=q) | Q(phone__icontains=q))
    if mode == 'open':
        records = records.filter(prescriptions__status='open', prescriptions__valid_until__gte=timezone.localdate(), prescriptions__issued__lte=timezone.localdate()).distinct()
    return render(request, 'core/patients.html', {'section': 'patients', 'patients': records,
        'q': q, 'mode': mode, 'count': records.count()})


@login_required
def patient_form(request, pk=None):
    patient = get_object_or_404(Patient, pk=pk) if pk else None
    form = PatientForm(request.POST if request.method == 'POST' else None, instance=patient)
    if request.method == 'POST' and form.is_valid():
        saved = form.save()

        messages.success(request, 'Patient record saved.')
        return redirect('patient_detail', pk=saved.pk)
    return form_page(request, form, 'Edit patient' if pk else 'New patient', 'patients',
        reverse('patient_detail', args=[pk]) if pk else reverse('patients'))


@login_required
def patient_detail(request, pk):
    patient = get_object_or_404(Patient, pk=pk)
    return render(request, 'core/patient.html', {'section': 'patients', 'patient': patient,
        'prescriptions': patient.prescriptions.select_related('product'), 'sales': patient.sales.all(),
        'today': timezone.localdate()})


@login_required
def prescription_add(request, pk):
    patient = get_object_or_404(Patient, pk=pk)
    form = PrescriptionForm(request.POST if request.method == 'POST' else None, initial={'issued': timezone.localdate()})
    if request.method == 'POST' and form.is_valid():
        try:
            with transaction.atomic():
                rx = form.save(commit=False)
                rx.patient = patient
                rx.save()

            messages.success(request, 'Prescription recorded.')
            return redirect('patient_detail', pk=pk)
        except DatabaseError:
            form.add_error(None, 'Check the unique prescription reference and retry.')
    return form_page(request, form, 'Record prescription', 'patients', reverse('patient_detail', args=[pk]),
        'Record an existing prescription; PharmOS does not issue or clinically validate prescriptions.')


@login_required
@require_POST
def prescription_cancel(request, pk):
    rx = get_object_or_404(Prescription, pk=pk)
    with transaction.atomic():
        if Prescription.objects.filter(pk=pk, status='open').update(status='cancelled'):

            messages.success(request, 'Prescription cancelled.')
        else:
            messages.error(request, 'Only open prescriptions can be cancelled.')
    return redirect('patient_detail', pk=rx.patient_id)

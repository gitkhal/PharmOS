from django import forms
from django.contrib.auth.forms import UserCreationForm
from django.contrib.auth import get_user_model
from django.utils import timezone
from .models import Product, Supplier, Patient, Prescription, PurchaseOrder, OrderLine

DATE = forms.DateInput(format='%Y-%m-%d', attrs={'type': 'date'})


class ProductForm(forms.ModelForm):
    class Meta:
        model = Product
        fields = ['name', 'barcode', 'category', 'price', 'cost', 'low_stock_threshold', 'requires_prescription', 'max_units_30_days', 'max_sales_30_days', 'supplier']
        labels = {'price': 'Selling price ($)', 'cost': 'Purchase cost ($)', 'low_stock_threshold': 'Reorder threshold', 'max_units_30_days': 'Patient unit limit / 30 days (0 = off)', 'max_sales_30_days': 'Patient purchase count / 30 days (0 = off)'}
    def __init__(self, *args, manager=True, **kwargs):
        super().__init__(*args, **kwargs)

        if not manager:
            for field in ('requires_prescription', 'max_units_30_days', 'max_sales_30_days'):
                self.fields.pop(field)
    def clean_barcode(self):
        return self.cleaned_data['barcode'].strip()


class ReceiveForm(forms.Form):

    number = forms.CharField(max_length=50, label='Batch number')
    expiry = forms.DateField(widget=DATE, label='Expiry date')
    quantity = forms.IntegerField(min_value=1, max_value=1000000)
    def clean_expiry(self):
        expiry = self.cleaned_data['expiry']
        if expiry <= timezone.localdate():
            raise forms.ValidationError('Expiry must be after today.')
        return expiry


class AdjustForm(forms.Form):
    quantity = forms.IntegerField(min_value=0, max_value=1000000, label='Actual units on hand')
    reason = forms.CharField(max_length=150)


class PatientForm(forms.ModelForm):
    class Meta:
        model = Patient
        fields = ['name', 'phone', 'date_of_birth', 'notes']
        widgets = {'date_of_birth': DATE, 'notes': forms.Textarea(attrs={'rows': 3})}
    def clean_date_of_birth(self):
        dob = self.cleaned_data['date_of_birth']
        if dob and dob > timezone.localdate():
            raise forms.ValidationError('Date of birth cannot be in the future.')
        return dob


class PrescriptionForm(forms.ModelForm):
    class Meta:
        model = Prescription
        fields = ['reference', 'product', 'prescriber', 'quantity', 'issued', 'valid_until']
        widgets = {'issued': DATE, 'valid_until': DATE}
    def clean(self):
        values = super().clean()
        issued, valid = values.get('issued'), values.get('valid_until')
        if issued and issued > timezone.localdate():
            self.add_error('issued', 'Issue date cannot be in the future.')
        if issued and valid and valid < issued:
            self.add_error('valid_until', 'Validity must end on or after the issue date.')
        return values


class CheckoutForm(forms.Form):
    patient = forms.ModelChoiceField(queryset=Patient.objects.all(), required=False, empty_label='Walk-in customer')
    prescription = forms.ModelChoiceField(queryset=Prescription.objects.none(), required=False, empty_label='No prescription')
    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields['prescription'].queryset = Prescription.objects.filter(status=Prescription.Status.OPEN,
            valid_until__gte=timezone.localdate(), issued__lte=timezone.localdate()).select_related('patient', 'product')


class SupplierForm(forms.ModelForm):
    class Meta:
        model = Supplier
        fields = ['name', 'contact', 'phone', 'email', 'lead_days']
        labels = {'lead_days': 'Delivery lead time (days)'}


class OrderForm(forms.ModelForm):
    class Meta:
        model = PurchaseOrder
        fields = ['supplier', 'note']


class OrderLineForm(forms.Form):
    product = forms.ModelChoiceField(queryset=Product.objects.none())
    quantity = forms.IntegerField(min_value=1, max_value=1000000)
    def __init__(self, *args, supplier, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields['product'].queryset = Product.objects.filter(supplier=supplier)


class AccountForm(UserCreationForm):

    first_name = forms.CharField(max_length=150)
    last_name = forms.CharField(max_length=150, required=False)
    is_staff = forms.BooleanField(required=False, label='Manager privileges')
    class Meta(UserCreationForm.Meta):
        model = get_user_model()
        fields = ['username', 'first_name', 'last_name', 'is_staff']

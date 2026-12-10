from django.contrib import admin
from .models import Supplier, Product, Batch, Patient, Prescription, Sale, SaleLine, PurchaseOrder, OrderLine

class ReadOnlyAdmin(admin.ModelAdmin):
    def has_add_permission(self, request): return False
    def has_change_permission(self, request, obj=None): return False
    def has_delete_permission(self, request, obj=None): return False

for model in (Supplier, Product, Batch, Patient, Prescription, Sale, SaleLine, PurchaseOrder, OrderLine):
    admin.site.register(model, ReadOnlyAdmin)

from datetime import date, timedelta
from decimal import Decimal
from django.contrib.auth import get_user_model
from django.core.management.base import BaseCommand, CommandError
from django.db import transaction
from django.utils import timezone
from core.models import (Supplier, Product, Batch, Patient, Prescription, Sale,
                         SaleLine, PurchaseOrder, OrderLine)


class Command(BaseCommand):
    help = 'Seed a fresh database (never overwrite existing stock).'

    @transaction.atomic
    def handle(self, *args, **options):
        if Product.objects.exists() or Sale.objects.exists() or Patient.objects.exists() or Supplier.objects.exists():
            self.stdout.write(self.style.WARNING('Existing records found. Seed skipped to preserve your data.'))
            return
        today = timezone.localdate()
        User = get_user_model()
        accounts = []

        for username, first, last, manager in [('pharmacist1','Pharmacist','One',True), ('pharmacist2','Pharmacist','Two',False)]:
            if User.objects.filter(username=username).exists():
                raise CommandError('An initial username already exists. Use a fresh database.')
            accounts.append(User.objects.create_user(username=username, password='1234', first_name=first, last_name=last, is_staff=manager))
        manager = accounts[0]
        suppliers = [Supplier.objects.create(name=name, contact=contact, email=email, lead_days=lead) for name,contact,email,lead in [
            ('MedSupply','Sales representative','orders@medsupply.example',5),
            ('HealthSource','Sales representative','orders@healthsource.example',8),
            ('Care Distribution','Sales representative','orders@caredistribution.example',3)]]

        catalog = [
            ('100001','Amoxicillin 500 mg','Antibiotics','4.50','2.60',12,True,0,8),
            ('100002','Panadol 500 mg','Pain relief','2.50','1.35',15,False,0,38),
            ('100003','Vitamin D3 1000 IU','Supplements','6.75','3.90',12,False,1,8),
            ('100004','Ibuprofen 400 mg','Pain relief','3.25','1.80',15,False,0,24),
            ('100005','Cetirizine 10 mg','Allergy','4.25','2.40',10,False,1,17),
            ('100006','Metformin 500 mg','Diabetes','5.80','3.10',12,True,2,14),
            ('100007','Omeprazole 20 mg','Digestive','5.50','3.20',12,True,2,28),
            ('100008','Oral rehydration salts','Digestive','1.75','0.85',10,False,1,7),
            ('100009','Saline nasal spray','Respiratory','4.50','2.45',8,False,2,32),
            ('100010','Hydrocortisone cream 1%','Skin care','5.25','3.00',8,False,2,19),
            ('100011','Vitamin C 500 mg','Supplements','5.00','2.50',10,False,1,40),
            ('100012','Sterile gauze pack','First aid','2.00','0.80',10,False,0,33),
            ('100013','Digital thermometer','First aid','9.50','5.00',5,False,2,6),
            ('100014','Hand sanitiser 100 mL','First aid','2.75','1.50',8,False,1,35),
            ('100015','Loratadine 10 mg','Allergy','4.00','2.15',10,False,0,0),
        ]
        products, batches = {}, {}
        for code,name,category,price,cost,threshold,rx,supplier,stock in catalog:
            p = Product.objects.create(barcode=code,name=name,category=category,price=Decimal(price),cost=Decimal(cost),low_stock_threshold=threshold,requires_prescription=rx,supplier=suppliers[supplier])
            products[code] = p

            batches[code] = Batch.objects.create(product=p,number=f'LOT-{code[-3:]}-B',expiry_date=today+timedelta(days=240),quantity=stock)

        Batch.objects.create(product=products['100002'],number='PAN-EARLY',expiry_date=today+timedelta(days=20),quantity=3)
        Batch.objects.create(product=products['100002'],number='PAN-EXPIRED',expiry_date=today-timedelta(days=3),quantity=4)
        for code, days, qty in [('100004',18,6),('100005',42,4),('100010',50,3)]:
            Batch.objects.create(product=products[code],number=f'SOON-{code[-3:]}',expiry_date=today+timedelta(days=days),quantity=qty)
        patients = [Patient.objects.create(name=name,phone='',date_of_birth=date(1975+i*5, 4, 12),notes='Fictional initial record.') for i,name in enumerate(['Nour Haddad','Karim Mansour','Layla Nassar','Omar Saleh','Maya Daher','Rami Khoury'],1)]

        products['100005'].max_units_30_days = 4
        products['100005'].max_sales_30_days = 2
        products['100005'].save(update_fields=['max_units_30_days','max_sales_30_days'])

        for i,(code,quantity) in enumerate([('100001',2),('100006',1),('100007',1),('100001',1),('100006',2),('100007',1)]):
            Prescription.objects.create(patient=patients[i],product=products[code],reference=f'RX-{i+1:03d}',prescriber='Prescriber',quantity=quantity,issued=today-timedelta(days=2),valid_until=today+timedelta(days=30))
        Prescription.objects.create(patient=patients[0],product=products['100001'],reference='RX-EXPIRED',prescriber='Prescriber',quantity=1,issued=today-timedelta(days=60),valid_until=today-timedelta(days=10))


        codes=['100002','100003','100004','100005','100008','100009','100010','100011','100012','100013','100014','100015']
        def historical_sale(code, qty, days_ago, actor, patient=None, rx=None):
            p,b=products[code],batches[code]
            sale=Sale.objects.create(pharmacist=actor,patient=patient,prescription=rx,total=p.price*qty,created_at=timezone.now()-timedelta(days=days_ago))
            SaleLine.objects.create(sale=sale,product=p,batch=b,quantity=qty,unit_price=p.price,product_name=p.name,batch_number=b.number,expiry_date=b.expiry_date)
            return sale
        for day in range(30,0,-1):
            for offset in range(3):
                code=codes[(day*3+offset)%len(codes)]
                historical_sale(code,1+(day+offset)%3,day,accounts[(day+offset)%2],patients[day%6] if offset==0 else None)
            historical_sale('100003', 4 if day<=14 else 1,day,accounts[1])
            if day%3==0: historical_sale('100002',3,day,accounts[1])
        for i,code in enumerate(['100004','100008','100011']):
            historical_sale(code,i+1,0,accounts[i%2],patients[i])
        past_rx=Prescription.objects.create(patient=patients[1],product=products['100006'],reference='RX-PAST',prescriber='Prescriber',quantity=1,issued=today-timedelta(days=10),valid_until=today+timedelta(days=10),status='dispensed')
        historical_sale('100006',1,5,accounts[1],patients[1],past_rx)

        for supplier,code,qty,status,received in [(suppliers[0],'100012',24,'received',24),(suppliers[2],'100009',15,'ordered',5),(suppliers[1],'100011',10,'draft',0)]:
            po=PurchaseOrder.objects.create(supplier=supplier,created_by=manager,status=status,note='Initial purchase order')
            OrderLine.objects.create(order=po,product=products[code],quantity=qty,received=received,unit_cost=products[code].cost)

        self.stdout.write(self.style.SUCCESS(f'Database ready: {Product.objects.count()} products, {Batch.objects.count()} batches, {Sale.objects.count()} sales, {Patient.objects.count()} patients.'))
        self.stdout.write('Login: pharmacist1 or pharmacist2 / 1234.')

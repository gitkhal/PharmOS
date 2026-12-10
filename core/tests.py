from datetime import timedelta
from decimal import Decimal
from django.contrib.auth import get_user_model
from django.test import TestCase
from django.urls import reverse
from django.utils import timezone
from core.models import Batch, Patient, Prescription, Product, PurchaseOrder, OrderLine, Sale, Supplier
from core.services.sales import allocate, checkout
from core.services.stock import inventory_queryset, receive_batch
from core.services.forecast import recommendations
from core.services.orders import draft_from_recommendations, receive_order_line


class WorkflowTests(TestCase):
    def setUp(self):
        self.today = timezone.localdate()
        self.manager = get_user_model().objects.create_user(username='manager',password='test-pass-123',is_staff=True)
        self.staff = get_user_model().objects.create_user(username='staff',password='test-pass-123')
        self.supplier=Supplier.objects.create(name='Test supply',lead_days=5)
        self.product=Product.objects.create(name='Test product',barcode='ABC',price=Decimal('2.50'),cost=Decimal('1.00'),low_stock_threshold=10,supplier=self.supplier)
        self.first=Batch.objects.create(product=self.product,number='FIRST',expiry_date=self.today+timedelta(days=10),quantity=3)
        self.later=Batch.objects.create(product=self.product,number='LATER',expiry_date=self.today+timedelta(days=100),quantity=8)
        self.expired=Batch.objects.create(product=self.product,number='EXPIRED',expiry_date=self.today-timedelta(days=1),quantity=7)
        self.client.force_login(self.manager)

    def test_all_workspace_pages_and_details(self):

        for name in ['dashboard','inventory','pos','patients','orders','smart_stock','settings_page','sales_history','product_add','patient_add','order_create','supplier_add']:
            with self.subTest(page=name): self.assertEqual(self.client.get(reverse(name)).status_code,200)
        self.assertEqual(self.client.get(reverse('product_detail',args=[self.product.pk])).status_code,200)

    def test_anonymous_redirect(self):
        self.client.logout()
        self.assertEqual(self.client.get(reverse('inventory')).status_code,302)

    def test_fefo_allocation(self):
        self.assertEqual([(b.number,n) for b,n in allocate(self.product.pk,5)],[('FIRST',3),('LATER',2)])
        self.assertEqual(inventory_queryset().get(pk=self.product.pk).available,11)

    def test_checkout_splits_stock_and_preserves_receipt(self):
        sale=checkout({str(self.product.pk):5},self.manager)
        self.assertEqual(sale.total,Decimal('12.50'))
        self.assertEqual(sale.lines.count(),2)
        self.first.refresh_from_db(); self.later.refresh_from_db(); self.expired.refresh_from_db()
        self.assertEqual((self.first.quantity,self.later.quantity,self.expired.quantity),(0,6,7))
        self.assertEqual(self.client.get(reverse('receipt',args=[sale.pk])).status_code,200)

    def test_rejects_overselling_and_expired_stock(self):
        with self.assertRaises(ValueError): checkout({str(self.product.pk):12},self.manager)
        self.assertFalse(Sale.objects.exists())
        self.first.refresh_from_db(); self.assertEqual(self.first.quantity,3)

    def test_empty_sale_and_bad_quantity(self):
        with self.assertRaises(ValueError): checkout({},self.manager)
        with self.assertRaises(ValueError): allocate(self.product.pk,0)

    def test_scanner_cart_and_checkout(self):
        self.client.post(reverse('cart_change'),{'action':'add','search':'ABC','quantity':5})
        self.assertEqual(self.client.session['cart'][str(self.product.pk)],5)
        response=self.client.post(reverse('complete_sale'),{})
        self.assertEqual(response.status_code,302)
        self.assertEqual(Sale.objects.count(),1)
        self.assertEqual(self.client.session['cart'],{})

    def test_rx_required_and_single_use(self):
        self.product.requires_prescription=True; self.product.save()
        patient=Patient.objects.create(name='Test patient')
        rx=Prescription.objects.create(patient=patient,product=self.product,reference='RX1',prescriber='Test',quantity=2,issued=self.today,valid_until=self.today+timedelta(days=2))
        with self.assertRaises(ValueError): checkout({str(self.product.pk):2},self.manager)
        with self.assertRaises(ValueError): checkout({str(self.product.pk):1},self.manager,prescription=rx)
        sale=checkout({str(self.product.pk):2},self.manager,prescription=rx)
        rx.refresh_from_db(); self.assertEqual(rx.status,'dispensed'); self.assertEqual(sale.patient,patient)
        with self.assertRaises(ValueError): checkout({str(self.product.pk):2},self.manager,prescription=rx)
        self.assertEqual(Sale.objects.count(),1)

    def test_receive_existing_batch_and_reject_conflicting_expiry(self):
        receive_batch(self.product,'FIRST',self.first.expiry_date,2,self.manager)
        self.first.refresh_from_db(); self.assertEqual(self.first.quantity,5)
        with self.assertRaises(ValueError): receive_batch(self.product,'FIRST',self.today+timedelta(days=11),1,self.manager)
        self.first.refresh_from_db(); self.assertEqual(self.first.quantity,5)

    def test_order_receiving_is_partial_and_not_repeatable(self):
        order=PurchaseOrder.objects.create(supplier=self.supplier,created_by=self.manager,status='ordered')
        line=OrderLine.objects.create(order=order,product=self.product,quantity=5,unit_cost=self.product.cost)
        receive_order_line(line,'NEW',self.today+timedelta(days=90),2,self.manager)
        line.refresh_from_db(); order.refresh_from_db(); self.assertEqual(line.remaining,3); self.assertEqual(order.status,'ordered')
        with self.assertRaises(ValueError): receive_order_line(line,'NEW',self.today+timedelta(days=90),4,self.manager)
        receive_order_line(line,'NEW',self.today+timedelta(days=90),3,self.manager)
        order.refresh_from_db(); self.assertEqual(order.status,'received')
        self.assertEqual(Batch.objects.get(product=self.product,number='NEW').quantity,5)
        with self.assertRaises(ValueError): receive_order_line(line,'NEW',self.today+timedelta(days=90),1,self.manager)

    def test_forecast_and_draft_dedup(self):
        self.first.quantity=0; self.first.save(); self.later.quantity=2; self.later.save()
        row=recommendations()[0]; self.assertEqual(row['suggested'],8)
        drafts=draft_from_recommendations([self.product.pk],self.manager)
        self.assertEqual(drafts[0].lines.get().quantity,8)
        self.assertEqual(recommendations()[0]['suggested'],0)
        with self.assertRaises(ValueError): draft_from_recommendations([self.product.pk],self.manager)

    def test_forecast_uses_historical_sales(self):
        sale=checkout({str(self.product.pk):3},self.manager)
        sale.created_at=timezone.now()-timedelta(days=2); sale.save()
        self.assertGreater(recommendations()[0]['daily_rate'],0)
        self.assertGreater(recommendations()[0]['forecast'],0)

    def test_manager_only_approval(self):
        order=PurchaseOrder.objects.create(supplier=self.supplier,created_by=self.manager)
        OrderLine.objects.create(order=order,product=self.product,quantity=2,unit_cost=self.product.cost)
        self.client.force_login(self.staff)
        self.client.post(reverse('order_transition',args=[order.pk]),{'action':'approve'})
        order.refresh_from_db(); self.assertEqual(order.status,'draft')
        self.client.force_login(self.manager)
        self.client.post(reverse('order_transition',args=[order.pk]),{'action':'approve'})
        order.refresh_from_db(); self.assertEqual(order.status,'ordered')

    def test_checkout_rolls_back_after_partial_write(self):
        from unittest.mock import patch
        from core.models import SaleLine
        create = SaleLine.objects.create
        def fail_second(**kwargs):
            if kwargs['batch'].pk == self.later.pk:
                raise ValueError('Simulated second-line failure')
            return create(**kwargs)
        with patch.object(SaleLine.objects, 'create', side_effect=fail_second):
            with self.assertRaises(ValueError): checkout({str(self.product.pk):5},self.manager)
        self.first.refresh_from_db(); self.later.refresh_from_db()
        self.assertEqual((self.first.quantity,self.later.quantity),(3,8))
        self.assertFalse(Sale.objects.exists())

    def test_receive_rolls_back_on_conflicting_expiry(self):
        order=PurchaseOrder.objects.create(supplier=self.supplier,created_by=self.manager,status='ordered')
        line=OrderLine.objects.create(order=order,product=self.product,quantity=4,unit_cost=self.product.cost)
        with self.assertRaises(ValueError): receive_order_line(line,'FIRST',self.today+timedelta(days=11),2,self.manager)
        line.refresh_from_db(); self.first.refresh_from_db()
        self.assertEqual(line.received,0); self.assertEqual(self.first.quantity,3)


class InitialDataTests(TestCase):
    def test_seed_once_and_render_populated_workspaces(self):
        from django.core.management import call_command
        call_command('seed_data')
        before=(Product.objects.count(),Batch.objects.count(),Sale.objects.count())
        self.assertEqual(before[0],15)
        self.assertGreater(before[2],100)
        call_command('seed_data')
        self.assertEqual(before,(Product.objects.count(),Batch.objects.count(),Sale.objects.count()))
        self.assertEqual(set(get_user_model().objects.values_list('username',flat=True)), {'pharmacist1','pharmacist2'})
        self.assertTrue(get_user_model().objects.get(username='pharmacist1').check_password('1234'))
        self.assertTrue(get_user_model().objects.get(username='pharmacist2').check_password('1234'))
        self.client.force_login(get_user_model().objects.get(username='pharmacist1'))
        for name in ['dashboard','inventory','pos','patients','orders','smart_stock','settings_page']:
            with self.subTest(page=name): self.assertEqual(self.client.get(reverse(name)).status_code,200)
        for name,pk in [('product_detail',Product.objects.first().pk),('patient_detail',Patient.objects.first().pk),('order_detail',PurchaseOrder.objects.first().pk),('receipt',Sale.objects.first().pk)]:
            self.assertEqual(self.client.get(reverse(name,args=[pk])).status_code,200)


class AdditionalWorkflowTests(TestCase):

    def setUp(self):
        self.today = timezone.localdate()
        User = get_user_model()
        self.manager = User.objects.create_user(username='mgr',password='test-pass-123',is_staff=True)
        self.staff = User.objects.create_user(username='staff2',password='test-pass-123')
        self.patient = Patient.objects.create(name='Customer')
        self.supplier = Supplier.objects.create(name='Test supplier',lead_days=5)
        self.product = Product.objects.create(name='Test medicine',barcode='XYZ',price=Decimal('2.50'),cost=Decimal('1.00'),supplier=self.supplier,low_stock_threshold=10)
        Batch.objects.create(product=self.product,number='EARLY',expiry_date=self.today+timedelta(days=20),quantity=1)
        Batch.objects.create(product=self.product,number='LATE',expiry_date=self.today+timedelta(days=60),quantity=5)
        Batch.objects.create(product=self.product,number='OLD',expiry_date=self.today,quantity=10)
        self.client.force_login(self.manager)

    def ask(self,text):
        return self.client.post(reverse('chat'),{'message':text}).json()

    def test_frequency_counts_sales_not_batch_lines(self):
        self.product.max_sales_30_days=2; self.product.save()
        checkout({str(self.product.pk):2},self.manager,self.patient)
        checkout({str(self.product.pk):1},self.manager,self.patient)
        with self.assertRaisesRegex(ValueError,'frequency'):
            checkout({str(self.product.pk):1},self.manager,self.patient)
        self.assertEqual(Sale.objects.count(),2)

    def test_unit_limit_and_anonymous_block(self):
        self.product.max_units_30_days=3; self.product.save()
        with self.assertRaisesRegex(ValueError,'named patient'):
            checkout({str(self.product.pk):1},self.manager)
        checkout({str(self.product.pk):2},self.manager,self.patient)
        with self.assertRaisesRegex(ValueError,'unit limit'):
            checkout({str(self.product.pk):2},self.manager,self.patient)
        self.assertEqual(Sale.objects.count(),1)

    def test_patient_portal_removed(self):
        for path in ('/patient-portal/', '/patient-portal/request/', '/patient-portal/cancel/', f'/patients/{self.patient.pk}/login/'):
            self.assertEqual(self.client.get(path).status_code,404)
        self.assertIn('Unknown command',self.ask('request 2 Test medicine')['reply'])
        response = self.client.get(reverse('patient_detail',args=[self.patient.pk]))
        self.assertEqual(response.status_code,200)
        self.assertNotContains(response,'Create portal login')

    def test_chat_sale_and_expired_exclusion(self):
        self.assertIn('6 sellable',self.ask('stock XYZ')['reply'])
        self.assertIn('Insufficient',self.ask('cart_add search=XYZ quantity=7')['reply'])
        self.assertIn('added',self.ask('cart_add search=XYZ quantity=2')['reply'])
        self.assertIn('Sale recorded',self.ask('checkout')['reply'])
        self.assertEqual(Sale.objects.count(),1)
        self.assertEqual(Batch.objects.get(number='OLD').quantity,10)

    def test_chat_reorder_role_and_dedup(self):
        self.client.force_login(self.staff)
        self.assertIn('Manager',self.ask('reorder XYZ')['reply'])
        self.assertFalse(PurchaseOrder.objects.exists())
        self.client.force_login(self.manager)
        self.assertIn('ordered',self.ask('reorder XYZ')['reply'])
        self.assertEqual(PurchaseOrder.objects.get().status,'ordered')
        self.ask('reorder XYZ')
        self.assertEqual(PurchaseOrder.objects.count(),1)

    def test_forecast_window_and_order_date(self):
        sale=checkout({str(self.product.pk):2},self.manager)
        sale.created_at=timezone.now()-timedelta(days=10); sale.save()
        self.assertEqual(recommendations(7)[0]['sold'],0)
        row=recommendations(30)[0]
        self.assertEqual(row['sold'],2)
        self.assertAlmostEqual(row['daily_rate'],2/30)
        self.assertEqual(row['order_date'],self.today)

    def test_manager_only_policy_fields(self):
        self.client.force_login(self.staff)
        self.assertIn('Manager',self.ask(f'edit_product id={self.product.pk} max_sales_30_days=0')['reply'])
        response=self.client.get(reverse('product_edit',args=[self.product.pk]))
        self.assertNotContains(response,'max_sales_30_days')

    def test_gemini_write_requires_confirmation(self):
        from unittest.mock import patch
        with patch('core.views.chat.translate_with_gemini',return_value='reorder XYZ'):
            response=self.ask('ask: restock the test medicine')
        self.assertTrue(response['confirm'])
        self.assertFalse(PurchaseOrder.objects.exists())
        self.assertIn('ordered',self.ask('confirm')['reply'])
        self.assertEqual(PurchaseOrder.objects.count(),1)
        self.assertIn('No pending',self.ask('confirm')['reply'])

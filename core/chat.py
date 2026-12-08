import json
import os
import re
import shlex
from urllib.request import Request, urlopen
from django.contrib import messages
from django.db.models import Sum
from django.http import QueryDict
from django.urls import reverse
from django.utils import timezone
from core.models import Product, Sale, Patient, Supplier, PurchaseOrder, Prescription
from core.services.stock import inventory_queryset
from core.services.forecast import recommendations
from core.services.orders import draft_from_recommendations
from core.views import inventory, pos, patients, orders, settings


ACTIONS = {
    'add_product': (inventory.product_form, 'product_add', False, 'name barcode category price cost low_stock_threshold requires_prescription max_units_30_days max_sales_30_days supplier'),
    'edit_product': (inventory.product_form, 'product_edit', True, 'name barcode category price cost low_stock_threshold requires_prescription max_units_30_days max_sales_30_days supplier'),
    'receive': (inventory.batch_receive, 'product_detail', True, 'number expiry quantity'),
    'adjust': (inventory.batch_adjust, 'batch_adjust', True, 'quantity reason'),
    'add_patient': (patients.patient_form, 'patient_add', False, 'name phone date_of_birth notes'),
    'edit_patient': (patients.patient_form, 'patient_edit', True, 'name phone date_of_birth notes'),
    'record_rx': (patients.prescription_add, 'prescription_add', True, 'reference product prescriber quantity issued valid_until'),
    'cancel_rx': (patients.prescription_cancel, 'prescription_cancel', True, ''),
    'cart_add': (pos.cart_change, 'pos', False, 'search product_id quantity'),
    'cart_remove': (pos.cart_change, 'pos', False, 'product_id'),
    'cart_clear': (pos.cart_change, 'pos', False, ''),
    'checkout': (pos.complete_sale, 'pos', False, 'patient prescription'),
    'add_supplier': (orders.supplier_form, 'supplier_add', False, 'name contact phone email lead_days'),
    'edit_supplier': (orders.supplier_form, 'supplier_edit', True, 'name contact phone email lead_days'),
    'new_order': (orders.order_create, 'order_create', False, 'supplier note'),
    'order_line': (orders.order_line_add, 'order_detail', True, 'product quantity'),
    'remove_line': (orders.order_line_remove, 'orders', True, ''),
    'approve_order': (orders.order_transition, 'order_detail', True, ''),
    'cancel_order': (orders.order_transition, 'order_detail', True, ''),
    'receive_order': (orders.order_receive, 'order_receive', True, 'number expiry quantity'),
    'toggle_account': (settings.account_toggle, 'settings_page', True, ''),
}
FIXED = {'cart_add': 'add', 'cart_remove': 'remove', 'cart_clear': 'clear',
         'approve_order': 'approve', 'cancel_order': 'cancel'}
MANAGER_ACTIONS = {'approve_order', 'cancel_order', 'toggle_account'}
PAGES = {'dashboard':'dashboard','inventory':'inventory','pos':'pos','patients':'patients',
         'orders':'orders','smart':'smart_stock','settings':'settings_page','sales':'sales_history',
         'accounts':'account_create','password':'change_password','backup':'settings_page'}
DETAILS = {'product':'product_detail','patient':'patient_detail','order':'order_detail','receipt':'receipt'}


def result(text, link=None):
    return {'reply': text, 'link': link or ''}


def find_product(value):

    if not value.strip():
        raise ValueError('Enter a product name or barcode.')
    exact = Product.objects.filter(barcode=value).first() or Product.objects.filter(name__iexact=value).first()
    if exact:
        return exact
    matches = list(Product.objects.filter(name__icontains=value)[:2])
    if len(matches) != 1:
        raise ValueError('Product not found or ambiguous. Use the exact barcode.')
    return matches[0]


def parse(message):

    message = message.strip()
    lower = message.lower().rstrip('?!')
    if lower in ('help','hello','hi','what can you do'):
        return 'help', {}
    if lower in ('low stock','show low stock','what is low in stock','what is low on stock'):
        return 'low_stock', {}
    if lower in ('expired','expired stock','show expired stock','expiring','near expiry'):
        return 'expired' if 'expired' in lower else 'expiring', {}
    if lower in ('today sales',"today's sales",'sales today','how much did we sell today'):
        return 'today_sales', {}
    match = re.fullmatch(r'(?:how much|how many|check stock of|stock of|stock for|stock)\s+(.+?)(?:\s+(?:is|are) (?:left|available|in stock))?\??', message, re.I)
    if match and '=' not in message:
        return 'stock', {'product':match[1]}

    match = re.fullmatch(r'(?:please )?(?:order|restock|reorder)\s+(.+?)\s+(?:based on|using) (?:the )?(?:last )?(\d+) days', message, re.I)
    if match:
        return 'reorder', {'product':match[1], 'days':match[2]}
    if lower.startswith('order ') and '=' not in message:
        return 'reorder', {'product':message[6:]}
    parts = shlex.split(message)
    if not parts:
        raise ValueError('Enter a command.')
    action = parts[0].lower().replace('-', '_')
    fields, positional = {}, []
    for part in parts[1:]:
        if '=' in part:
            key, value = part.split('=', 1)
            fields[key] = value
        else:
            positional.append(part)
    if positional:
        key = 'page' if action == 'open' else 'id' if action in ACTIONS or action in DETAILS else 'product'
        if key in fields:
            raise ValueError('Use either a positional value or a named value, not both.')
        fields[key] = ' '.join(positional)
    return action, fields


def run_view(request, action, fields):

    if action in MANAGER_ACTIONS and not request.user.is_staff:
        raise ValueError('Manager privileges are required for this action.')
    view, route, needs_id, allowed = ACTIONS[action]
    fields = fields.copy()
    pk = int(fields.pop('id')) if needs_id and 'id' in fields else None
    if needs_id and (pk is None or pk < 1):
        raise ValueError('Provide the record ID, e.g. id=12.')
    if action in ("add_product", "edit_product") and not request.user.is_staff and set(fields) & {"requires_prescription", "max_units_30_days", "max_sales_30_days"}:
        raise ValueError("Manager privileges are required to change dispensing policies.")
    if set(fields) - set(allowed.split()):
        raise ValueError('Allowed fields: ' + (allowed or 'none'))

    edit_models = {'edit_product': Product, 'edit_patient': Patient, 'edit_supplier': Supplier}
    if action in edit_models:
        instance = edit_models[action].objects.filter(pk=pk).first()
        if not instance:
            raise ValueError('Record not found.')
        for name in allowed.split():
            if name not in fields:
                value = getattr(instance, name)
                fields[name] = str(value.pk if hasattr(value, 'pk') else value) if value is not None else ''

    post = QueryDict('', mutable=True)
    post.update(fields)
    if action in FIXED:
        post['action'] = FIXED[action]
    original = request.POST
    request.POST = post
    try:
        response = view(request, pk=pk) if needs_id else view(request)
    finally:
        request.POST = original
    notices = [str(message) for message in messages.get_messages(request)]
    link = response.get('Location', '')
    if not link:

        link = reverse(route, args=[pk]) if needs_id and route not in ('orders','patients','settings_page') else reverse(route)
    if notices:
        return result('\n'.join(notices), link)
    if response.status_code == 302:
        return result('Operation completed. Open the linked page to review the result.', link)
    return result('The form could not be saved. Check the required fields and validation on the linked page.', link)


def execute(request, action, fields):

    if action == 'help':
        return result('Examples: stock Panadol | low stock | expired | today sales | forecast 100003 days=30 | reorder 100003 days=30 | cart_add search=100002 quantity=2 | checkout | open patients. All commands and fields are in README.md.')
    if action in ACTIONS:
        return run_view(request, action, fields)
    if action == 'open':
        page = fields.get('page','').lower()
        if page not in PAGES:
            raise ValueError('Choose dashboard, inventory, pos, patients, orders, smart, settings or sales.')
        if page in ('accounts','backup') and not request.user.is_staff:
            raise ValueError('Manager privileges are required.')
        return result('Open the workspace.', reverse(PAGES[page]))
    if action in DETAILS:
        return result('Open the record.', reverse(DETAILS[action], args=[int(fields['id'])]))
    if action == 'stock':
        product = inventory_queryset().get(pk=find_product(fields.get('product','')).pk)
        batches = '; '.join(f'{b.number}: {b.quantity} units, expires {b.expiry_date}' for b in product.batches.all())
        return result(f'{product.name}: {product.available} sellable, {product.expired_units} expired.\n{batches}', reverse('product_detail',args=[product.pk]))
    if action in ('low_stock','expired','expiring'):
        products = inventory_queryset()
        if action == 'low_stock':
            rows = [p for p in products if p.available <= p.low_stock_threshold]; mode = 'low'
            text = [f'{p.name}: {p.available} sellable (threshold {p.low_stock_threshold})' for p in rows]
        elif action == 'expired':
            mode = 'expired'; text = [f'{p.name}: {p.expired_units} expired' for p in products if p.expired_units]
        else:
            mode = 'expiry'; text = [f'{p.name}: {p.expiring} expiring units' for p in products if p.expiring]
        return result('\n'.join(text) or 'No matching products.', reverse('inventory')+'?filter='+mode)
    if action == 'today_sales':
        sales = Sale.objects.filter(created_at__date=timezone.localdate())
        total = sales.aggregate(amount=Sum('total'))['amount'] or 0
        return result(f'Today: {sales.count()} completed sales, ${total:.2f} total.', reverse('sales_history'))
    if action in ('forecast','reorder','draft'):
        days = int(fields.get('days',30))
        if not 7 <= days <= 90:
            raise ValueError('Choose a history window from 7 to 90 days.')
        value = fields.get('product','all')
        product_id = None if value.lower() == 'all' else find_product(value).pk
        rows = [r for r in recommendations(days) if product_id is None or r['product'].pk == product_id]
        if action == 'forecast':
            if product_id is None:
                rows = [r for r in rows if r['suggested']]
            text = '\n'.join(f"{r['product'].name}: {r['sold']} sold / {days} days; {r['daily_rate']:.2f}/day; lead {r['lead']}d; buy {r['suggested']}; order by {r['order_date'] or 'not needed'}." for r in rows)
            return result(text or 'No additional stock recommended.', reverse('smart_stock')+f'?days={days}')

        if action == 'reorder' and not request.user.is_staff:
            raise ValueError('Manager privileges are required to place orders. Use draft to prepare one.')
        created = draft_from_recommendations([r['product'].pk for r in rows], request.user, days, action=='reorder')
        labels = ', '.join(str(order) for order in created)
        return result(f'{labels} recorded locally as '+('ordered. No supplier message was sent.' if action=='reorder' else 'drafts.'), reverse('orders'))
    raise ValueError('Unknown command. Type help, or use ask: followed by a request without patient-identifying information if Gemini is enabled.')


def translate_with_gemini(message):

    key = os.environ.get('GEMINI_API_KEY')
    model = os.environ.get('GEMINI_MODEL','gemini-3.1-flash-lite')
    if not key:
        raise ValueError('Gemini is not configured. Local commands work without an API key.')
    if not re.fullmatch(r'[A-Za-z0-9._-]+',model):
        raise ValueError('Invalid GEMINI_MODEL setting.')
    commands = '\n'.join(f'{name}: '+('id required; ' if info[2] else '')+info[3] for name,info in ACTIONS.items())
    instruction = ('Translate the user request to exactly one PharmOS command, no markdown. '
        'Syntax: action key=value; quote multiword values. Never invent IDs, medical advice, passwords, or quantities. '
        'If ambiguous return help. Common commands: stock product=NAME, low_stock, expired, expiring, today_sales, '
        'forecast product=NAME days=30, reorder product=NAME days=30, draft product=NAME days=30, open page=NAME. '
        'For other actions use these exact fields:\n'+commands)
    payload = {'systemInstruction':{'parts':[{'text':instruction}]},'contents':[{'parts':[{'text':message}]}],
               'generationConfig':{'temperature':0,'maxOutputTokens':1024}}
    req = Request(f'https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent',
        data=json.dumps(payload).encode(),headers={'Content-Type':'application/json','x-goog-api-key':key},method='POST')
    try:
        with urlopen(req, timeout=12) as response:
            data = json.load(response)
        command = data['candidates'][0]['content']['parts'][-1]['text'].strip()
        if '\n' in command or len(command)>1000:
            raise ValueError('Invalid translation.')
        return command
    except Exception:

        raise ValueError('Gemini unavailable or returned an invalid command. Use local commands instead.')

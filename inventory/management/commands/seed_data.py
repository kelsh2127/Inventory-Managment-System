"""
Seed command — 5 records per module for all 20 features.
Run: python manage.py seed_data
"""
from django.core.management.base import BaseCommand
from django.contrib.auth.models import User, Group, Permission
from django.utils import timezone
from datetime import timedelta, date
from decimal import Decimal
import random

from inventory.models import (
    Category, Supplier, Product, InventoryTransaction, SystemSettings,
    Store, Customer, PurchaseOrder, PurchaseOrderItem,
    Sale, SaleItem,
    Return, ReturnItem, Message,
    Account, Voucher, VoucherEntry, UserProfile,
)


class Command(BaseCommand):
    help = 'Seed database with 5 demo records per module'

    def handle(self, *args, **kwargs):
        w = self.stdout.write
        ok = self.style.SUCCESS
        w('Seeding demo data...\n')

        # ── System Settings ──────────────────────────────────────────
        cfg = SystemSettings.get()
        cfg.app_title = 'InvManager Pro'
        cfg.company_name = 'Demo Trading Co.'
        cfg.company_email = 'info@demotrade.com'
        cfg.company_phone = '+1-555-0100'
        cfg.company_address = '123 Business Ave, Commerce City'
        cfg.currency_symbol = '$'
        cfg.currency_code = 'USD'
        cfg.tax_rate = Decimal('10.00')
        cfg.language = 'en'
        cfg.save()
        w(ok('  ✓ System settings updated'))

        # ── Users ────────────────────────────────────────────────────
        users_data = [
            ('admin',    'admin@demo.com',   'admin123',  'Admin',    'User',    True,  True),
            ('manager',  'mgr@demo.com',     'pass1234',  'Sarah',    'Manager', True,  False),
            ('sales',    'sales@demo.com',   'pass1234',  'Emma',     'Sales',   False, False),
        ]
        created_users = []
        for uname, email, pwd, fn, ln, is_super, is_staff in users_data:
            if not User.objects.filter(username=uname).exists():
                if is_super:
                    u = User.objects.create_superuser(uname, email, pwd, first_name=fn, last_name=ln)
                else:
                    u = User.objects.create_user(uname, email, pwd, first_name=fn, last_name=ln, is_staff=is_staff)
                UserProfile.objects.get_or_create(user=u, defaults={'phone': f'+1-555-010{len(created_users)}'})
                w(f'    Created user: {uname} / {pwd}')
            else:
                u = User.objects.get(username=uname)
            created_users.append(u)
        w(ok(f'  ✓ {len(created_users)} users ready'))

        admin = created_users[0]

        # ── Roles / Groups ───────────────────────────────────────────
        for role_name in ['Manager', 'Sales Officer']:
            Group.objects.get_or_create(name=role_name)
        w(ok('  ✓ Manager and Sales Officer roles created'))

        # Assign roles to seed users
        manager_group = Group.objects.get(name='Manager')
        sales_group   = Group.objects.get(name='Sales Officer')
        role_map = {
            'admin':     manager_group,
            'manager':   manager_group,
            'sales':     sales_group,
        }
        for uname, grp in role_map.items():
            try:
                u = User.objects.get(username=uname)
                u.groups.add(grp)
            except User.DoesNotExist:
                pass
        w(ok('  ✓ Roles assigned to seed users'))

        # ── Categories ───────────────────────────────────────────────
        cats_data = [
            ('Electronics',     'Phones, laptops, accessories'),
            ('Office Supplies',  'Stationery, paper, pens'),
            ('Furniture',        'Desks, chairs, shelves'),
            ('Clothing',         'Shirts, trousers, shoes'),
            ('Food & Beverages', 'Snacks, drinks, groceries'),
        ]
        cats = []
        for name, desc in cats_data:
            c, _ = Category.objects.get_or_create(name=name, defaults={'description': desc})
            cats.append(c)
        w(ok(f'  ✓ {len(cats)} categories'))

        # ── Suppliers ────────────────────────────────────────────────
        sups_data = [
            ('TechWorld Ltd',  'Alice Johnson', 'alice@techworld.com',  '+1-555-0201', '10 Tech Park, Silicon Valley'),
            ('OfficeHub Inc',  'Bob Smith',     'bob@officehub.com',    '+1-555-0202', '22 Office Blvd, New York'),
            ('FurniCo',        'Carol White',   'carol@furnico.com',    '+1-555-0203', '5 Furniture Lane, Chicago'),
            ('FashionPlus',    'David Brown',   'david@fashionplus.com','+1-555-0204', '88 Fashion St, Los Angeles'),
            ('FreshMart',      'Eva Green',     'eva@freshmart.com',    '+1-555-0205', '3 Market Rd, Houston'),
        ]
        sups = []
        for name, contact, email, phone, addr in sups_data:
            s, _ = Supplier.objects.get_or_create(name=name, defaults={
                'contact_person': contact, 'email': email, 'phone': phone, 'address': addr
            })
            sups.append(s)
        w(ok(f'  ✓ {len(sups)} suppliers'))

        # ── Stores ───────────────────────────────────────────────────
        stores_data = [
            ('Main Warehouse',  '100 Warehouse Rd',  '+1-555-0301', 'wh@demo.com'),
            ('Downtown Store',  '5 Main St',         '+1-555-0302', 'dt@demo.com'),
            ('North Branch',    '77 North Ave',      '+1-555-0303', 'nb@demo.com'),
            ('South Branch',    '12 South Blvd',     '+1-555-0304', 'sb@demo.com'),
            ('Online Depot',    '999 Cloud St',      '+1-555-0305', 'od@demo.com'),
        ]
        stores = []
        for name, addr, phone, email in stores_data:
            st, _ = Store.objects.get_or_create(name=name, defaults={
                'address': addr, 'phone': phone, 'email': email, 'is_active': True
            })
            stores.append(st)
        w(ok(f'  ✓ {len(stores)} stores'))

        # ── Products ─────────────────────────────────────────────────
        prods_data = [
            ('Laptop Pro 15"',       'LP-001', cats[0], sups[0], 899.99, 650.00, 25, 5, 3),
            ('Wireless Mouse',       'WM-002', cats[0], sups[0],  29.99,  12.00, 80, 15, 10),
            ('A4 Paper Ream',        'AP-003', cats[1], sups[1],   8.99,   4.50,  7, 20, 15),
            ('Office Chair',         'OC-004', cats[2], sups[2], 249.99, 130.00, 12,  3,  2),
            ('Men\'s T-Shirt (L)',   'MT-005', cats[3], sups[3],  19.99,   8.00,  2, 10,  5),
        ]
        prods = []
        for name, sku, cat, sup, price, cost, qty, thresh, reorder in prods_data:
            p, _ = Product.objects.get_or_create(sku=sku, defaults={
                'name': name, 'category': cat, 'supplier': sup,
                'price': Decimal(str(price)), 'cost_price': Decimal(str(cost)),
                'stock_quantity': qty, 'low_stock_threshold': thresh,
                'reorder_level': reorder,
                'description': f'Demo product: {name}',
            })
            prods.append(p)
        w(ok(f'  ✓ {len(prods)} products'))

        # ── Customers ────────────────────────────────────────────────
        custs_data = [
            ('Abebe Kebede',   'abebe@email.com',   '+251-911-001', 'Addis Ababa, Ethiopia',  5000, 120),
            ('Meseret Alemu',  'meseret@email.com', '+251-911-002', 'Dire Dawa, Ethiopia',    2500,  80),
            ('Daniel Tesfaye', 'daniel@email.com',  '+251-911-003', 'Hawassa, Ethiopia',      3000,  45),
            ('Tigist Haile',   'tigist@email.com',  '+251-911-004', 'Bahir Dar, Ethiopia',    1500,  20),
            ('Yonas Girma',    'yonas@email.com',   '+251-911-005', 'Mekelle, Ethiopia',      4000, 200),
        ]
        custs = []
        for name, email, phone, addr, credit, points in custs_data:
            c, _ = Customer.objects.get_or_create(name=name, defaults={
                'email': email, 'phone': phone, 'address': addr,
                'credit_limit': Decimal(str(credit)),
                'loyalty_points': points,
            })
            custs.append(c)
        w(ok(f'  ✓ {len(custs)} customers'))

        # ── Purchase Orders ──────────────────────────────────────────
        pos = []
        po_statuses = ['DRAFT', 'ORDERED', 'RECEIVED', 'ORDERED', 'RECEIVED']
        for i, (sup, status) in enumerate(zip(sups, po_statuses)):
            po, _ = PurchaseOrder.objects.get_or_create(
                supplier=sup,
                defaults={
                    'store': stores[i % len(stores)],
                    'status': status,
                    'order_date': date.today() - timedelta(days=i * 5),
                    'expected_date': date.today() + timedelta(days=7),
                    'notes': f'Demo PO #{i+1}',
                    'created_by': admin,
                }
            )
            # Add items
            if not po.items.exists():
                PurchaseOrderItem.objects.create(
                    order=po, product=prods[i % len(prods)],
                    quantity=10 + i * 2, unit_cost=prods[i % len(prods)].cost_price
                )
            pos.append(po)
        w(ok(f'  ✓ {len(pos)} purchase orders'))

        # ── Receiving (now merged into PurchaseOrder) ────────────────
        # Mark received POs using the is_received flag directly on the PO.
        for i, po in enumerate(pos[:5]):
            if po.status == 'RECEIVED' and not po.is_received:
                po.is_received    = True
                po.received_date  = date.today() - timedelta(days=i * 3)
                po.received_by    = admin
                po.receiving_notes = f'Received batch #{i+1}'
                po.save(update_fields=['is_received', 'received_date', 'received_by', 'receiving_notes'])
                for item in po.items.all():
                    item.received_qty = item.quantity
                    item.save(update_fields=['received_qty'])
        w(ok('  ✓ 5 purchase orders marked as received'))

        # ── Sales ────────────────────────────────────────────────────
        sales_list = []
        sale_statuses = ['COMPLETED', 'COMPLETED', 'COMPLETED', 'PENDING', 'CANCELLED']
        for i, (cust, status) in enumerate(zip(custs, sale_statuses)):
            sale, _ = Sale.objects.get_or_create(
                customer=cust,
                defaults={
                    'store': stores[i % len(stores)],
                    'status': status,
                    'sale_date': date.today() - timedelta(days=i * 2),
                    'notes': f'Demo sale #{i+1}',
                    'created_by': admin,
                }
            )
            if not sale.items.exists():
                prod = prods[i % len(prods)]
                SaleItem.objects.create(
                    sale=sale, product=prod,
                    quantity=1 + i % 3, unit_price=prod.price
                )
            sales_list.append(sale)
        w(ok(f'  ✓ {len(sales_list)} sales'))

        # ── Returns ──────────────────────────────────────────────────
        ret_types = ['CUSTOMER', 'CUSTOMER', 'SUPPLIER', 'CUSTOMER', 'SUPPLIER']
        for i, rtype in enumerate(ret_types):
            ret, _ = Return.objects.get_or_create(
                return_type=rtype,
                return_date=date.today() - timedelta(days=i + 1),
                defaults={
                    'customer': custs[i % len(custs)] if rtype == 'CUSTOMER' else None,
                    'supplier': sups[i % len(sups)] if rtype == 'SUPPLIER' else None,
                    'sale': sales_list[i % len(sales_list)] if rtype == 'CUSTOMER' else None,
                    'notes': f'Demo return #{i+1}',
                    'created_by': admin,
                }
            )
            if not ret.items.exists():
                ReturnItem.objects.create(
                    ret=ret, product=prods[i % len(prods)],
                    quantity=1, reason='Defective item'
                )
        w(ok('  ✓ 5 returns'))

        # ── Leases (now Sale rows with sale_type='LEASE') ────────────
        lease_statuses = ['ACTIVE', 'ACTIVE', 'RETURNED', 'OVERDUE', 'ACTIVE']
        for i, (cust, lstatus) in enumerate(zip(custs, lease_statuses)):
            prod = prods[i % len(prods)]
            lease, _ = Sale.objects.get_or_create(
                sale_type='LEASE',
                customer=cust,
                defaults={
                    'status':        'COMPLETED',
                    'sale_date':     date.today() - timedelta(days=10 + i * 3),
                    'lease_end_date': date.today() - timedelta(days=i - 5),
                    'daily_rate':    Decimal('5.00') + i,
                    'lease_status':  lstatus,
                    'notes':         f'Demo lease #{i+1}',
                    'created_by':    admin,
                }
            )
            if not lease.items.exists():
                SaleItem.objects.create(
                    sale=lease, product=prod,
                    quantity=1 + i % 2,
                    unit_price=Decimal('5.00') + i,
                    discount=0,
                )
        w(ok('  ✓ 5 leases (as Sale rows with sale_type=LEASE)'))

        # ── Stock Transactions ───────────────────────────────────────
        if InventoryTransaction.objects.count() < 5:
            tx_data = [
                (prods[0], 'RESTOCK',  20, 'Initial stock'),
                (prods[1], 'SALE',     -3, 'Walk-in sale'),
                (prods[2], 'RESTOCK',  15, 'Supplier delivery'),
                (prods[3], 'DAMAGE',   -1, 'Damaged in transit'),
                (prods[4], 'RETURN',    2, 'Customer return'),
            ]
            for prod, ttype, qty, note in tx_data:
                InventoryTransaction.objects.create(
                    product=prod, transaction_type=ttype,
                    quantity=qty, notes=note, created_by=admin
                )
        w(ok('  ✓ 5 stock transactions'))

        # ── Messages ─────────────────────────────────────────────────
        if Message.objects.count() < 5:
            msg_data = [
                (created_users[0], created_users[1], 'Low stock alert',    'Laptop Pro is running low on stock.'),
                (created_users[1], created_users[2], 'New sale created',   'Sale #S-0001 has been completed.'),
                (created_users[2], created_users[0], 'PO approval needed', 'PO-0003 needs your approval.'),
                (created_users[0], created_users[3], 'Receiving reminder', 'Please receive PO-0002 today.'),
                (created_users[3], created_users[0], 'Stock adjusted',     'Adjusted stock for Office Chair.'),
            ]
            for sender, recipient, subject, body in msg_data:
                Message.objects.create(
                    sender=sender, recipient=recipient,
                    subject=subject, body=body
                )
        w(ok('  ✓ 5 messages'))

        # ── Accounts (Chart of Accounts) ─────────────────────────────
        accounts_data = [
            ('1001', 'Cash',              'ASSET'),
            ('1002', 'Accounts Receivable','ASSET'),
            ('2001', 'Accounts Payable',  'LIABILITY'),
            ('4001', 'Sales Revenue',     'INCOME'),
            ('5001', 'Cost of Goods Sold','EXPENSE'),
        ]
        accs = []
        for code, name, atype in accounts_data:
            a, _ = Account.objects.get_or_create(code=code, defaults={
                'name': name, 'account_type': atype, 'is_active': True
            })
            accs.append(a)
        w(ok('  ✓ 5 accounts (chart of accounts)'))

        # ── Vouchers ─────────────────────────────────────────────────
        if Voucher.objects.count() < 5:
            vouchers_data = [
                ('DEBIT',   'DV-001', 'Payment to TechWorld Ltd'),
                ('CREDIT',  'CV-001', 'Receipt from Abebe Kebede'),
                ('JOURNAL', 'JV-001', 'Month-end adjustment'),
                ('CONTRA',  'CON-001','Cash transfer to bank'),
                ('DEBIT',   'DV-002', 'Office supplies purchase'),
            ]
            for vtype, vnum, desc in vouchers_data:
                v = Voucher.objects.create(
                    voucher_type=vtype, voucher_number=vnum,
                    date=date.today(), description=desc,
                    status='APPROVED', created_by=admin, approved_by=admin,
                    approved_at=timezone.now()
                )
                VoucherEntry.objects.create(
                    voucher=v, account=accs[0],
                    debit=Decimal('500.00'), credit=Decimal('0.00'),
                    narration=desc
                )
                VoucherEntry.objects.create(
                    voucher=v, account=accs[2],
                    debit=Decimal('0.00'), credit=Decimal('500.00'),
                    narration=desc
                )
        w(ok('  ✓ 5 vouchers with entries'))

        # ── Summary ──────────────────────────────────────────────────
        w('\n' + ok('=' * 50))
        w(ok('  SEED COMPLETE — Login credentials:'))
        w(ok('  admin    / admin123  (superuser)'))
        w(ok('  manager  / pass1234  (staff)'))
        w(ok('  sales    / pass1234'))
        w(ok('=' * 50))

"""
Management command: seed_roles
Creates the two operational roles (Django Groups) with correct permissions,
and assigns existing seed users to their roles.

Run: python manage.py seed_roles
"""
from django.core.management.base import BaseCommand
from django.contrib.auth.models import User, Group, Permission
from django.contrib.contenttypes.models import ContentType


# Permissions granted to Sales Officer (app_label.codename)
SALES_PERMISSIONS = [
    # Customer
    'inventory.view_customer',
    'inventory.add_customer',
    'inventory.change_customer',
    # Sale
    'inventory.view_sale',
    'inventory.add_sale',
    'inventory.change_sale',
    # SaleItem
    'inventory.view_saleitem',
    'inventory.add_saleitem',
    'inventory.change_saleitem',
    # Return
    'inventory.view_return',
    'inventory.add_return',
    'inventory.view_returnitem',
    'inventory.add_returnitem',
    # Message
    'inventory.view_message',
    'inventory.add_message',
    # Product (view only for sales)
    'inventory.view_product',
    'inventory.view_category',
]


class Command(BaseCommand):
    help = 'Seed Manager and Sales Officer roles with correct permissions'

    def handle(self, *args, **kwargs):
        w = self.stdout.write
        ok = self.style.SUCCESS
        warn = self.style.WARNING

        # ── Create / update Manager group ────────────────────────────
        manager_group, created = Group.objects.get_or_create(name='Manager')
        # Managers get ALL permissions
        all_perms = Permission.objects.all()
        manager_group.permissions.set(all_perms)
        w(ok(f'  ✓ Manager group {"created" if created else "updated"} with all permissions'))

        # ── Create / update Sales Officer group ──────────────────────
        sales_group, created = Group.objects.get_or_create(name='Sales Officer')
        sales_perms = []
        for perm_str in SALES_PERMISSIONS:
            app_label, codename = perm_str.split('.')
            try:
                perm = Permission.objects.get(
                    codename=codename,
                    content_type__app_label=app_label,
                )
                sales_perms.append(perm)
            except Permission.DoesNotExist:
                w(warn(f'  ⚠ Permission not found: {perm_str}'))
        sales_group.permissions.set(sales_perms)
        w(ok(f'  ✓ Sales Officer group {"created" if created else "updated"} with {len(sales_perms)} permissions'))

        # ── Assign seed users to roles ────────────────────────────────
        assignments = {
            'admin':     'Manager',
            'manager':   'Manager',
            'cashier':   'Sales Officer',
            'warehouse': 'Manager',
            'sales':     'Sales Officer',
        }
        for username, role_name in assignments.items():
            try:
                user = User.objects.get(username=username)
                group = Group.objects.get(name=role_name)
                user.groups.add(group)
                w(ok(f'  ✓ {username} → {role_name}'))
            except User.DoesNotExist:
                w(warn(f'  ⚠ User not found: {username}'))

        w(ok('\n  ROLES SEEDED SUCCESSFULLY'))
        w(ok('  Manager    → admin, manager, warehouse'))
        w(ok('  Sales Officer → cashier, sales'))

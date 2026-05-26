# Generated migration — merges Receiving/ReceivingItem into PurchaseOrder
# and Lease into Sale (with sale_type discriminator).
#
# Step 1: Add new fields to PurchaseOrder, PurchaseOrderItem, Sale
# Step 2: Data migration — copy existing Receiving/Lease rows into the new fields
# Step 3: Drop inventory_receiving, inventory_receivingitem, inventory_lease tables

from django.conf import settings
from django.db import migrations, models
import django.db.models.deletion
import django.utils.timezone


def migrate_data_forward(apps, schema_editor):
    """
    Copy data from Receiving/ReceivingItem into PurchaseOrder/PurchaseOrderItem,
    and copy Lease rows into Sale rows.
    Uses apps.get_model() so it works with the historical model state.
    """
    Receiving         = apps.get_model('inventory', 'Receiving')
    ReceivingItem     = apps.get_model('inventory', 'ReceivingItem')
    PurchaseOrder     = apps.get_model('inventory', 'PurchaseOrder')
    PurchaseOrderItem = apps.get_model('inventory', 'PurchaseOrderItem')
    Lease             = apps.get_model('inventory', 'Lease')
    Sale              = apps.get_model('inventory', 'Sale')
    SaleItem          = apps.get_model('inventory', 'SaleItem')

    # ── Migrate Receiving → PurchaseOrder ─────────────────────────────────────
    for rcv in Receiving.objects.select_related('purchase_order').all():
        if rcv.purchase_order_id:
            po = PurchaseOrder.objects.get(pk=rcv.purchase_order_id)
            # Mark the PO as received with the receiving metadata
            po.is_received     = True
            po.received_date   = rcv.received_date
            po.received_by_id  = rcv.received_by_id
            po.receiving_notes = rcv.notes or ''
            po.save()

            # Copy received quantities from ReceivingItems to PurchaseOrderItems
            for ri in ReceivingItem.objects.filter(receiving=rcv):
                poi = PurchaseOrderItem.objects.filter(
                    order=po, product_id=ri.product_id
                ).first()
                if poi:
                    poi.received_qty = ri.quantity
                    poi.save()
                else:
                    # Preserve data even if no matching PO line exists
                    PurchaseOrderItem.objects.create(
                        order_id=po.pk,
                        product_id=ri.product_id,
                        quantity=ri.quantity,
                        unit_cost=ri.unit_cost,
                        received_qty=ri.quantity,
                    )

    # ── Migrate Lease → Sale ──────────────────────────────────────────────────
    for lease in Lease.objects.all():
        sale = Sale(
            customer_id  = lease.customer_id,
            store_id     = None,
            status       = 'COMPLETED',
            sale_date    = lease.start_date,
            notes        = lease.notes or '',
            created_by_id = lease.created_by_id,
            sale_type    = 'LEASE',
            lease_end_date = lease.end_date,
            daily_rate   = lease.daily_rate,
            lease_status = lease.status,
        )
        sale.save()
        # Create a SaleItem for the leased product
        if lease.product_id:
            SaleItem.objects.create(
                sale_id    = sale.pk,
                product_id = lease.product_id,
                quantity   = lease.quantity,
                unit_price = lease.daily_rate or 0,
                discount   = 0,
            )


class Migration(migrations.Migration):

    dependencies = [
        migrations.swappable_dependency(settings.AUTH_USER_MODEL),
        ('inventory', '0010_sale_approval_fields'),
    ]

    operations = [

        # ── Step 1a: Add receiving fields to PurchaseOrder ────────────────────
        migrations.AddField(
            model_name='purchaseorder',
            name='is_received',
            field=models.BooleanField(default=False,
                help_text='True once goods have been physically received'),
        ),
        migrations.AddField(
            model_name='purchaseorder',
            name='received_date',
            field=models.DateField(null=True, blank=True),
        ),
        migrations.AddField(
            model_name='purchaseorder',
            name='received_by',
            field=models.ForeignKey(
                null=True, blank=True,
                on_delete=django.db.models.deletion.SET_NULL,
                related_name='received_orders',
                to=settings.AUTH_USER_MODEL,
            ),
        ),
        migrations.AddField(
            model_name='purchaseorder',
            name='receiving_notes',
            field=models.TextField(blank=True,
                help_text='Notes recorded at time of goods receipt'),
        ),

        # ── Step 1b: Add received_qty to PurchaseOrderItem ────────────────────
        migrations.AddField(
            model_name='purchaseorderitem',
            name='received_qty',
            field=models.PositiveIntegerField(default=0,
                help_text='Quantity actually received (may differ from ordered)'),
        ),

        # ── Step 1c: Add lease fields to Sale ─────────────────────────────────
        migrations.AddField(
            model_name='sale',
            name='sale_type',
            field=models.CharField(
                max_length=5,
                choices=[('SALE', 'Sale'), ('LEASE', 'Lease')],
                default='SALE',
            ),
        ),
        migrations.AddField(
            model_name='sale',
            name='lease_end_date',
            field=models.DateField(null=True, blank=True),
        ),
        migrations.AddField(
            model_name='sale',
            name='daily_rate',
            field=models.DecimalField(max_digits=10, decimal_places=2,
                null=True, blank=True),
        ),
        migrations.AddField(
            model_name='sale',
            name='lease_status',
            field=models.CharField(
                max_length=10,
                choices=[
                    ('ACTIVE',    'Active'),
                    ('RETURNED',  'Returned'),
                    ('OVERDUE',   'Overdue'),
                    ('CANCELLED', 'Cancelled'),
                ],
                null=True, blank=True,
            ),
        ),

        # ── Step 2: Data migration ─────────────────────────────────────────────
        migrations.RunPython(
            code=migrate_data_forward,
            reverse_code=migrations.RunPython.noop,
        ),

        # ── Step 3: Drop old tables ────────────────────────────────────────────
        migrations.DeleteModel(name='ReceivingItem'),
        migrations.DeleteModel(name='Receiving'),
        migrations.DeleteModel(name='Lease'),
    ]

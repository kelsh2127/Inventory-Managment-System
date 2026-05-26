"""
admin.py — Django Admin registrations for the Inventory Management System.

Each model registered here becomes manageable through the /admin/ interface.
Inline classes allow editing related items (e.g. order lines) on the same page
as the parent record.
"""

from django.contrib import admin
from .models import (
    Category, Supplier, Product, InventoryTransaction, SystemSettings,
    Store, Customer, PurchaseOrder, PurchaseOrderItem,
    Sale, SaleItem,
    Return, ReturnItem, Message,
)


# ─── Product Catalogue ────────────────────────────────────────────────────────

@admin.register(Category)
class CategoryAdmin(admin.ModelAdmin):
    # Show name and creation date in the list view
    list_display = ['name', 'created_at']
    search_fields = ['name']


@admin.register(Supplier)
class SupplierAdmin(admin.ModelAdmin):
    # Key contact details visible at a glance
    list_display = ['name', 'contact_person', 'email', 'phone']
    search_fields = ['name', 'email']


@admin.register(Product)
class ProductAdmin(admin.ModelAdmin):
    # Show stock level and low-stock flag so admins can spot problems quickly
    list_display = ['name', 'sku', 'category', 'supplier', 'price', 'cost_price', 'stock_quantity', 'is_low_stock']
    list_filter  = ['category', 'supplier']
    search_fields = ['name', 'sku']
    # Timestamps are auto-set — make them read-only to prevent accidental edits
    readonly_fields = ['created_at', 'updated_at']


# ─── Stock Movements ──────────────────────────────────────────────────────────

@admin.register(InventoryTransaction)
class InventoryTransactionAdmin(admin.ModelAdmin):
    # Show what changed, by how much, who did it, and when
    list_display  = ['product', 'transaction_type', 'quantity', 'created_by', 'created_at']
    list_filter   = ['transaction_type', 'created_at']
    search_fields = ['product__name']
    readonly_fields = ['created_at']  # Auto-set on save


# ─── System Configuration ─────────────────────────────────────────────────────

@admin.register(SystemSettings)
class SystemSettingsAdmin(admin.ModelAdmin):
    # Only one row ever exists (singleton), show the most useful fields
    list_display = ['company_name', 'currency_symbol', 'low_stock_default_threshold']


# ─── Stores ───────────────────────────────────────────────────────────────────

@admin.register(Store)
class StoreAdmin(admin.ModelAdmin):
    list_display  = ['name', 'phone', 'email', 'is_active']
    search_fields = ['name']


# ─── Customers ────────────────────────────────────────────────────────────────

@admin.register(Customer)
class CustomerAdmin(admin.ModelAdmin):
    list_display  = ['name', 'email', 'phone']
    search_fields = ['name', 'email']


# ─── Purchase Orders ──────────────────────────────────────────────────────────

class PurchaseOrderItemInline(admin.TabularInline):
    """
    Inline editor for individual line items on a Purchase Order.
    'extra = 1' shows one blank row ready to fill in.
    """
    model = PurchaseOrderItem
    extra = 1


@admin.register(PurchaseOrder)
class PurchaseOrderAdmin(admin.ModelAdmin):
    list_display = ['__str__', 'supplier', 'status', 'order_date', 'is_received', 'received_date']
    list_filter  = ['status', 'is_received']
    # Embed line items directly on the PO edit page
    inlines = [PurchaseOrderItemInline]


# ─── Receiving (merged into PurchaseOrder) ────────────────────────────────────
# Receiving data is now stored directly on PurchaseOrder (is_received, received_date,
# received_by, receiving_notes) and on PurchaseOrderItem (received_qty).
# Use the PurchaseOrderAdmin above to manage goods receipt.


# ─── Sales ────────────────────────────────────────────────────────────────────

class SaleItemInline(admin.TabularInline):
    """Inline editor for products sold within a single sale."""
    model = SaleItem
    extra = 1


@admin.register(Sale)
class SaleAdmin(admin.ModelAdmin):
    # sale_type distinguishes normal sales (SALE) from lease agreements (LEASE)
    list_display = ['__str__', 'sale_type', 'customer', 'status', 'sale_date']
    list_filter  = ['status', 'sale_type']
    inlines = [SaleItemInline]


# Leases are now Sale rows with sale_type='LEASE' — filter in SaleAdmin above.


# ─── Internal Messages ────────────────────────────────────────────────────────

@admin.register(Message)
class MessageAdmin(admin.ModelAdmin):
    # Filter by read/unread to quickly find unattended messages
    list_display = ['sender', 'recipient', 'subject', 'is_read', 'created_at']
    list_filter  = ['is_read']

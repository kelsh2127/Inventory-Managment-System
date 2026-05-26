"""
models.py — Database models for the Inventory Management System.

Each class maps to a database table. Models are grouped by domain:
  - Product catalogue  : Category, Supplier, Product, InventoryTransaction
  - Operations         : Store, Customer, PurchaseOrder, Receiving, Sale, Return, Lease
  - Communication      : Message
  - Configuration      : SystemSettings
  - Users              : UserProfile, UserActivityLog
  - Accounting         : Account, Voucher, VoucherEntry
"""

from django.db import models
from django.contrib.auth.models import User
from django.utils import timezone


# ─── Product Catalogue ────────────────────────────────────────────────────────

class Category(models.Model):
    """Groups products into logical families (e.g. Electronics, Clothing)."""
    name        = models.CharField(max_length=100, unique=True)
    description = models.TextField(blank=True)
    created_at  = models.DateTimeField(auto_now_add=True)

    class Meta:
        verbose_name_plural = 'Categories'
        ordering = ['name']

    def __str__(self):
        return self.name


class Supplier(models.Model):
    """A company or individual that supplies products to the business."""
    name           = models.CharField(max_length=150)
    contact_person = models.CharField(max_length=100, blank=True)
    email          = models.EmailField(blank=True)
    phone          = models.CharField(max_length=20, blank=True)
    address        = models.TextField(blank=True)
    created_at     = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['name']

    def __str__(self):
        return self.name


class Product(models.Model):
    """
    A stockable item sold or leased by the business.

    Key fields:
      - sku              : Unique stock-keeping unit code for barcode/search
      - price            : Selling price shown to customers
      - cost_price       : Purchase cost used for profit/valuation reports
      - stock_quantity   : Current units on hand (updated by transactions)
      - low_stock_threshold : Alert fires when stock falls to or below this
      - reorder_level    : Suggested reorder trigger point
    """
    name                = models.CharField(max_length=200)
    sku                 = models.CharField(max_length=50, unique=True, db_index=True)
    category            = models.ForeignKey(Category, on_delete=models.SET_NULL, null=True, related_name='products')
    supplier            = models.ForeignKey(Supplier, on_delete=models.SET_NULL, null=True, blank=True, related_name='products')
    description         = models.TextField(blank=True)
    price               = models.DecimalField(max_digits=10, decimal_places=2)
    cost_price          = models.DecimalField(max_digits=10, decimal_places=2, default=0)
    stock_quantity      = models.PositiveIntegerField(default=0)
    low_stock_threshold = models.PositiveIntegerField(default=10)
    reorder_level       = models.PositiveIntegerField(default=5, help_text='Trigger reorder when stock falls to this level')
    image               = models.ImageField(upload_to='products/', blank=True, null=True)
    created_at          = models.DateTimeField(auto_now_add=True)
    updated_at          = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ['name']
        indexes = [
            models.Index(fields=['sku']),   # Fast SKU lookups
            models.Index(fields=['name']),  # Fast name searches
        ]

    def __str__(self):
        return f"{self.name} ({self.sku})"

    @property
    def is_low_stock(self):
        """True when current stock is at or below the alert threshold."""
        return self.stock_quantity <= self.low_stock_threshold

    @property
    def stock_value(self):
        """Total cost value of units on hand (cost_price × quantity)."""
        return self.cost_price * self.stock_quantity


class InventoryTransaction(models.Model):
    """
    Records every stock movement — restocks, sales, returns, damage, adjustments.

    The save() method automatically adjusts the product's stock_quantity
    when a new transaction is created (not on updates).
    """
    TRANSACTION_TYPES = [
        ('RESTOCK', 'Restock'),
        ('SALE',    'Sale'),
        ('RETURN',  'Return'),
        ('DAMAGE',  'Damage / Loss'),
        ('ADJUST',  'Adjustment'),
    ]

    product          = models.ForeignKey(Product, on_delete=models.CASCADE, related_name='transactions')
    transaction_type = models.CharField(max_length=10, choices=TRANSACTION_TYPES)
    # Positive = stock added, negative = stock removed
    quantity         = models.IntegerField()
    notes            = models.TextField(blank=True)
    created_by       = models.ForeignKey(User, on_delete=models.SET_NULL, null=True)
    created_at       = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['-created_at']

    def __str__(self):
        return f"{self.transaction_type} - {self.product.name} ({self.quantity:+d})"

    def save(self, *args, **kwargs):
        # Only adjust stock on first save (pk is None = new record)
        if self.pk is None:
            # Clamp to 0 so stock never goes negative
            self.product.stock_quantity = max(0, self.product.stock_quantity + self.quantity)
            self.product.save()
        super().save(*args, **kwargs)


# ─── Store ────────────────────────────────────────────────────────────────────

class Store(models.Model):
    """
    A physical or virtual location where stock is held and sales are made.
    Sales and purchase orders can be linked to a specific store.
    """
    name       = models.CharField(max_length=150)
    address    = models.TextField(blank=True)
    phone      = models.CharField(max_length=20, blank=True)
    email      = models.EmailField(blank=True)
    is_active  = models.BooleanField(default=True)  # Inactive stores are hidden from dropdowns
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['name']

    def __str__(self):
        return self.name


# ─── Customer ─────────────────────────────────────────────────────────────────

class Customer(models.Model):
    """
    A person or organisation that buys from the business.

    credit_limit    : Maximum outstanding balance allowed before blocking new credit sales
    loyalty_points  : Accumulated reward points (can be used for discounts)
    """
    name           = models.CharField(max_length=150, db_index=True)
    email          = models.EmailField(blank=True, unique=True, null=True)
    phone          = models.CharField(max_length=20, blank=True, db_index=True)
    address        = models.TextField(blank=True)
    credit_limit   = models.DecimalField(max_digits=12, decimal_places=2, default=0)
    loyalty_points = models.PositiveIntegerField(default=0)
    created_at     = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['name']

    def __str__(self):
        return self.name

    @property
    def total_spent(self):
        """Sum of all completed sale totals for this customer."""
        return sum(s.total for s in self.sales.filter(status='COMPLETED').prefetch_related('items'))

    @property
    def outstanding_balance(self):
        """Sum of pending (credit) sales not yet paid."""
        return sum(s.total for s in self.sales.filter(status='PENDING').prefetch_related('items'))


# ─── Purchase Order ───────────────────────────────────────────────────────────

class PurchaseOrder(models.Model):
    """
    An order placed with a supplier to restock products.

    Workflow: DRAFT → ORDERED → RECEIVED (or CANCELLED)
    When is_received=True, received_date/received_by/receiving_notes capture
    the goods-receipt details (previously a separate Receiving table).
    """
    STATUS_CHOICES = [
        ('DRAFT',     'Draft'),
        ('ORDERED',   'Ordered'),
        ('RECEIVED',  'Received'),
        ('CANCELLED', 'Cancelled'),
    ]
    supplier        = models.ForeignKey(Supplier, on_delete=models.SET_NULL, null=True, related_name='purchase_orders')
    store           = models.ForeignKey(Store, on_delete=models.SET_NULL, null=True, blank=True, related_name='purchase_orders')
    status          = models.CharField(max_length=10, choices=STATUS_CHOICES, default='DRAFT')
    order_date      = models.DateField(default=timezone.now)
    expected_date   = models.DateField(null=True, blank=True)
    notes           = models.TextField(blank=True)
    created_by      = models.ForeignKey(User, on_delete=models.SET_NULL, null=True)
    created_at      = models.DateTimeField(auto_now_add=True)
    # ── Goods-receipt fields (merged from Receiving) ──────────────────────────
    is_received     = models.BooleanField(default=False,
                        help_text='True once goods have been physically received')
    received_date   = models.DateField(null=True, blank=True)
    received_by     = models.ForeignKey(User, on_delete=models.SET_NULL, null=True, blank=True,
                        related_name='received_orders')
    receiving_notes = models.TextField(blank=True,
                        help_text='Notes recorded at time of goods receipt')

    class Meta:
        ordering = ['-created_at']

    def __str__(self):
        return f"PO-{self.pk:04d} ({self.supplier})"

    @property
    def total(self):
        """Sum of all line item subtotals (unit_cost × quantity)."""
        return sum(item.subtotal for item in self.items.all())


class PurchaseOrderItem(models.Model):
    """
    A single product line on a Purchase Order.
    received_qty tracks how many units were actually received
    (may differ from the ordered quantity).
    """
    order        = models.ForeignKey(PurchaseOrder, on_delete=models.CASCADE, related_name='items')
    product      = models.ForeignKey(Product, on_delete=models.CASCADE)
    quantity     = models.PositiveIntegerField(default=1)
    unit_cost    = models.DecimalField(max_digits=10, decimal_places=2)
    received_qty = models.PositiveIntegerField(default=0,
                     help_text='Quantity actually received (may differ from ordered)')

    @property
    def subtotal(self):
        return self.unit_cost * self.quantity

    def __str__(self):
        return f"{self.product.name} x{self.quantity}"


# ─── Sales ────────────────────────────────────────────────────────────────────

class Sale(models.Model):
    """
    A sales transaction OR a lease agreement — unified by sale_type.

    sale_type = 'SALE'  : Normal product sale, stock deducted on completion
    sale_type = 'LEASE' : Time-based rental; lease_end_date, daily_rate,
                          and lease_status carry the rental-specific data.
                          (Previously a separate Lease table)

    Status workflow for sales:
      COMPLETED        : Normal sale, stock deducted immediately
      PENDING          : Draft / credit sale
      PENDING_APPROVAL : Total exceeds APPROVAL_THRESHOLD — manager must approve
      CANCELLED        : Sale was voided

    lease_status tracks the rental lifecycle: ACTIVE → RETURNED / OVERDUE / CANCELLED
    """
    STATUS_CHOICES = [
        ('PENDING',          'Pending'),
        ('PENDING_APPROVAL', 'Pending Approval'),
        ('COMPLETED',        'Completed'),
        ('CANCELLED',        'Cancelled'),
    ]
    SALE_TYPE_CHOICES = [
        ('SALE',  'Sale'),
        ('LEASE', 'Lease'),
    ]
    LEASE_STATUS_CHOICES = [
        ('ACTIVE',    'Active'),
        ('RETURNED',  'Returned'),
        ('OVERDUE',   'Overdue'),
        ('CANCELLED', 'Cancelled'),
    ]
    # Sales above this value are held for manager approval
    APPROVAL_THRESHOLD = 50000

    # ── Core sale fields ──────────────────────────────────────────────────────
    sale_type   = models.CharField(max_length=5, choices=SALE_TYPE_CHOICES, default='SALE')
    customer    = models.ForeignKey(Customer, on_delete=models.SET_NULL, null=True, blank=True, related_name='sales')
    store       = models.ForeignKey(Store, on_delete=models.SET_NULL, null=True, blank=True)
    status      = models.CharField(max_length=20, choices=STATUS_CHOICES, default='COMPLETED')
    sale_date   = models.DateField(default=timezone.now)
    notes       = models.TextField(blank=True)
    created_by  = models.ForeignKey(User, on_delete=models.SET_NULL, null=True, related_name='created_sales')
    approved_by = models.ForeignKey(User, on_delete=models.SET_NULL, null=True, blank=True, related_name='approved_sales')
    approved_at = models.DateTimeField(null=True, blank=True)
    created_at  = models.DateTimeField(auto_now_add=True)
    # ── Lease-specific fields (null for normal sales) ─────────────────────────
    lease_end_date = models.DateField(null=True, blank=True)
    daily_rate     = models.DecimalField(max_digits=10, decimal_places=2, null=True, blank=True)
    lease_status   = models.CharField(max_length=10, choices=LEASE_STATUS_CHOICES, null=True, blank=True)

    class Meta:
        ordering = ['-created_at']

    def __str__(self):
        prefix = 'LEASE' if self.sale_type == 'LEASE' else 'SALE'
        return f"{prefix}-{self.pk:04d}"

    @property
    def total(self):
        """Grand total of all line items after discounts."""
        return sum(item.subtotal for item in self.items.all())

    @property
    def total_cost(self):
        """For leases: daily_rate × days × quantity of first item."""
        if self.sale_type == 'LEASE' and self.lease_end_date and self.daily_rate:
            days = (self.lease_end_date - self.sale_date).days or 1
            qty = sum(i.quantity for i in self.items.all())
            return self.daily_rate * days * qty
        return self.total


class SaleItem(models.Model):
    """
    A single product line within a Sale.
    discount is stored as a percentage (0–100).
    subtotal applies the discount: unit_price × quantity × (1 - discount/100)
    """
    sale       = models.ForeignKey(Sale, on_delete=models.CASCADE, related_name='items')
    product    = models.ForeignKey(Product, on_delete=models.CASCADE)
    quantity   = models.PositiveIntegerField(default=1)
    unit_price = models.DecimalField(max_digits=10, decimal_places=2)
    discount   = models.DecimalField(max_digits=5, decimal_places=2, default=0,
                                     help_text='Discount percentage (0–100)')

    @property
    def subtotal(self):
        """Line total after applying the percentage discount."""
        discount_factor = 1 - (self.discount / 100)
        return round(self.unit_price * self.quantity * discount_factor, 2)

    def __str__(self):
        return f"{self.product.name} x{self.quantity}"


# ─── Returns ──────────────────────────────────────────────────────────────────

class Return(models.Model):
    """
    Records a product return — either from a customer (refund/exchange)
    or back to a supplier (defective/excess stock).
    """
    TYPE_CHOICES = [
        ('CUSTOMER', 'Customer Return'),
        ('SUPPLIER', 'Supplier Return'),
    ]
    return_type = models.CharField(max_length=10, choices=TYPE_CHOICES, default='CUSTOMER')
    # Optional link to the original sale (for customer returns)
    sale        = models.ForeignKey(Sale, on_delete=models.SET_NULL, null=True, blank=True, related_name='returns')
    customer    = models.ForeignKey(Customer, on_delete=models.SET_NULL, null=True, blank=True)
    supplier    = models.ForeignKey(Supplier, on_delete=models.SET_NULL, null=True, blank=True)
    return_date = models.DateField(default=timezone.now)
    notes       = models.TextField(blank=True)
    created_by  = models.ForeignKey(User, on_delete=models.SET_NULL, null=True)
    created_at  = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['-created_at']

    def __str__(self):
        return f"RET-{self.pk:04d} ({self.return_type})"


class ReturnItem(models.Model):
    """A single product line within a Return record."""
    ret      = models.ForeignKey(Return, on_delete=models.CASCADE, related_name='items')
    product  = models.ForeignKey(Product, on_delete=models.CASCADE)
    quantity = models.PositiveIntegerField(default=1)
    reason   = models.CharField(max_length=200, blank=True)  # Why this item was returned

    def __str__(self):
        return f"{self.product.name} x{self.quantity}"


# ─── Internal Messages ────────────────────────────────────────────────────────

class Message(models.Model):
    """
    Internal messaging between system users (e.g. sales officer → manager).
    is_read is set to True when the recipient opens the message.
    The unread count drives the badge on the topbar envelope icon.
    """
    sender    = models.ForeignKey(User, on_delete=models.CASCADE, related_name='sent_messages')
    recipient = models.ForeignKey(User, on_delete=models.CASCADE, related_name='received_messages')
    subject   = models.CharField(max_length=200)
    body      = models.TextField()
    is_read   = models.BooleanField(default=False)  # False = unread (shows badge)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['-created_at']

    def __str__(self):
        return f"{self.sender} -> {self.recipient}: {self.subject}"


# ─── System Settings (Singleton) ──────────────────────────────────────────────

class SystemSettings(models.Model):
    """
    Application-wide configuration stored in the database.
    Only one row ever exists (pk=1). Always access via SystemSettings.get().

    Sections:
      - Company identity  : name, address, logo, favicon
      - Localisation      : language, timezone, date format
      - Finance           : currency symbol/code, tax rate
      - Stock             : default low-stock threshold
      - Theme             : primary colour, sidebar style
      - Email / SMTP      : outgoing mail server settings
    """
    # ── Company identity ──────────────────────────────────────────────────────
    app_title       = models.CharField(max_length=150, default='Inventory Manager')
    company_name    = models.CharField(max_length=100, default='My Company')
    company_address = models.TextField(blank=True)
    company_email   = models.EmailField(blank=True)
    company_phone   = models.CharField(max_length=20, blank=True)
    favicon         = models.ImageField(upload_to='favicon/', blank=True, null=True)
    company_logo    = models.ImageField(upload_to='logo/', blank=True, null=True)

    # ── Localisation ──────────────────────────────────────────────────────────
    language    = models.CharField(max_length=10, default='en',
        choices=[('en','English'),('ar','Arabic'),('am','Amharic')])
    timezone    = models.CharField(max_length=50, default='UTC')
    date_format = models.CharField(max_length=20, default='%Y-%m-%d')

    # ── Finance ───────────────────────────────────────────────────────────────
    currency_symbol = models.CharField(max_length=5, default='$')
    currency_code   = models.CharField(max_length=5, default='USD')
    tax_rate        = models.DecimalField(max_digits=5, decimal_places=2, default=0)

    # ── Stock ─────────────────────────────────────────────────────────────────
    low_stock_default_threshold = models.PositiveIntegerField(default=10)

    # ── Theme ─────────────────────────────────────────────────────────────────
    theme_color  = models.CharField(max_length=20, default='#3a7bd5')
    sidebar_dark = models.BooleanField(default=True)

    # ── Email / SMTP ──────────────────────────────────────────────────────────
    smtp_host           = models.CharField(max_length=100, blank=True)
    smtp_port           = models.PositiveIntegerField(default=587)
    smtp_user           = models.CharField(max_length=100, blank=True)
    smtp_password       = models.CharField(max_length=100, blank=True)
    smtp_use_tls        = models.BooleanField(default=True)
    email_from          = models.EmailField(blank=True)
    email_notifications = models.BooleanField(default=False)  # Master on/off switch

    class Meta:
        verbose_name        = 'System Settings'
        verbose_name_plural = 'System Settings'

    def __str__(self):
        return 'System Settings'

    @classmethod
    def get(cls):
        """Return the singleton settings row, creating it if it doesn't exist."""
        obj, _ = cls.objects.get_or_create(pk=1)
        return obj


# ─── User Profile ─────────────────────────────────────────────────────────────

class UserProfile(models.Model):
    """
    Extends Django's built-in User with extra fields.
    Created automatically via the post_save signal below.
    """
    user   = models.OneToOneField(User, on_delete=models.CASCADE, related_name='profile')
    avatar = models.ImageField(upload_to='avatars/', blank=True, null=True)
    phone  = models.CharField(max_length=20, blank=True)
    bio    = models.TextField(blank=True)

    def __str__(self):
        return f"{self.user.username} profile"

    @property
    def avatar_url(self):
        """Return the avatar URL, or None if no avatar is set."""
        if self.avatar:
            return self.avatar.url
        return None


# Signal: automatically create a UserProfile whenever a new User is saved
from django.db.models.signals import post_save
from django.dispatch import receiver

@receiver(post_save, sender=User)
def create_user_profile(sender, instance, created, **kwargs):
    """Create a blank UserProfile for every new User account."""
    if created:
        UserProfile.objects.get_or_create(user=instance)


# ─── User Activity Log ────────────────────────────────────────────────────────

class UserActivityLog(models.Model):
    """
    Audit trail — records significant actions taken by each user
    (e.g. 'Created sale SALE-0012', 'Approved sale SALE-0009').
    IP address is stored for security auditing.
    """
    user       = models.ForeignKey(User, on_delete=models.CASCADE, related_name='activity_logs')
    action     = models.CharField(max_length=200)
    ip_address = models.GenericIPAddressField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['-created_at']

    def __str__(self):
        return f"{self.user} — {self.action}"


# ─── Accounts (Chart of Accounts) ────────────────────────────────────────────

class Account(models.Model):
    """
    A node in the Chart of Accounts tree.
    Supports a parent–child hierarchy (e.g. Assets → Cash → Petty Cash).

    Balance calculation follows standard accounting rules:
      - ASSET / EXPENSE  : balance = total debits − total credits
      - LIABILITY / EQUITY / INCOME : balance = total credits − total debits
    """
    TYPE_CHOICES = [
        ('ASSET',     'Asset'),
        ('LIABILITY', 'Liability'),
        ('EQUITY',    'Equity'),
        ('INCOME',    'Income'),
        ('EXPENSE',   'Expense'),
    ]
    code         = models.CharField(max_length=20, unique=True)   # e.g. '1001'
    name         = models.CharField(max_length=150)
    account_type = models.CharField(max_length=10, choices=TYPE_CHOICES)
    # Self-referential FK for the account hierarchy
    parent       = models.ForeignKey('self', on_delete=models.SET_NULL, null=True, blank=True, related_name='children')
    description  = models.TextField(blank=True)
    is_active    = models.BooleanField(default=True)
    created_at   = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['code']

    def __str__(self):
        return f"{self.code} - {self.name}"

    @property
    def balance(self):
        """Net balance of this account based on all voucher entries."""
        debit  = sum(e.debit  for e in self.voucher_entries.all())
        credit = sum(e.credit for e in self.voucher_entries.all())
        # Assets and expenses have a natural debit balance
        if self.account_type in ('ASSET', 'EXPENSE'):
            return debit - credit
        # Liabilities, equity, and income have a natural credit balance
        return credit - debit


class Voucher(models.Model):
    """
    A financial document that records one or more accounting entries.

    Types:
      DEBIT   — money paid out (e.g. paying a supplier)
      CREDIT  — money received (e.g. customer payment)
      CONTRA  — transfer between two cash/bank accounts
      JOURNAL — general adjusting entry

    A voucher is balanced when total debits == total credits.
    Workflow: DRAFT → PENDING (submitted) → APPROVED or REJECTED
    """
    TYPE_CHOICES = [
        ('DEBIT',   'Debit Voucher'),
        ('CREDIT',  'Credit Voucher'),
        ('CONTRA',  'Contra Voucher'),
        ('JOURNAL', 'Journal Voucher'),
    ]
    STATUS_CHOICES = [
        ('DRAFT',    'Draft'),
        ('PENDING',  'Pending Approval'),
        ('APPROVED', 'Approved'),
        ('REJECTED', 'Rejected'),
    ]
    voucher_type   = models.CharField(max_length=10, choices=TYPE_CHOICES)
    voucher_number = models.CharField(max_length=30, unique=True, db_index=True)
    date           = models.DateField(default=timezone.now)
    description    = models.TextField(blank=True)
    status         = models.CharField(max_length=10, choices=STATUS_CHOICES, default='DRAFT')
    created_by     = models.ForeignKey(User, on_delete=models.SET_NULL, null=True, related_name='vouchers_created')
    approved_by    = models.ForeignKey(User, on_delete=models.SET_NULL, null=True, blank=True, related_name='vouchers_approved')
    approved_at    = models.DateTimeField(null=True, blank=True)
    created_at     = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['-date', '-created_at']

    def __str__(self):
        return f"{self.get_voucher_type_display()} #{self.voucher_number}"

    @property
    def total_debit(self):
        """Sum of all debit amounts across entries."""
        return sum(e.debit for e in self.entries.all())

    @property
    def total_credit(self):
        """Sum of all credit amounts across entries."""
        return sum(e.credit for e in self.entries.all())

    @property
    def is_balanced(self):
        """True when debits equal credits — required before approval."""
        return self.total_debit == self.total_credit


class VoucherEntry(models.Model):
    """
    A single debit or credit line within a Voucher.
    Each entry affects one Account. A balanced voucher has
    at least two entries where sum(debit) == sum(credit).
    """
    voucher   = models.ForeignKey(Voucher, on_delete=models.CASCADE, related_name='entries')
    # PROTECT prevents deleting an account that has voucher entries
    account   = models.ForeignKey(Account, on_delete=models.PROTECT, related_name='voucher_entries')
    debit     = models.DecimalField(max_digits=12, decimal_places=2, default=0)
    credit    = models.DecimalField(max_digits=12, decimal_places=2, default=0)
    narration = models.CharField(max_length=200, blank=True)  # Brief description of this line

    def __str__(self):
        return f"{self.account} | Dr:{self.debit} Cr:{self.credit}"

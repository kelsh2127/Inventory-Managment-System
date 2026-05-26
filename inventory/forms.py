"""
forms.py — Django form classes for the Inventory Management System.

Each form class maps to a model or a standalone action (search, quick-adjust).
ModelForms auto-generate fields from the model definition; custom __init__
methods are used to set friendly placeholder labels on foreign-key dropdowns.

Form index:
  Auth / Users     : RegisterForm, UserEditForm, GroupForm
  Products         : ProductForm, CategoryForm, SupplierForm, ProductSearchForm
  Stock            : InventoryTransactionForm, QuickAdjustForm
  Operations       : StoreForm, CustomerForm
  Purchasing       : PurchaseOrderForm, PurchaseOrderItemForm, ReceivingForm, ReceivingItemForm
  Sales            : SaleForm, SaleItemForm
  Returns          : ReturnForm, ReturnItemForm
  Leases           : LeaseForm
  Messaging        : MessageForm
  Settings         : SystemSettingsForm
  Accounts         : AccountForm, VoucherForm, VoucherEntryForm
"""

from django import forms
from django.contrib.auth.forms import UserCreationForm
from django.contrib.auth.models import User, Group
from .models import (
    Product, Category, Supplier, InventoryTransaction, SystemSettings,
    Store, Customer, PurchaseOrder, PurchaseOrderItem,
    Sale, SaleItem, Return, ReturnItem,
    Message,
)


# ─── Auth / User Management ───────────────────────────────────────────────────

class RegisterForm(UserCreationForm):
    """
    New user self-registration form.
    Extends Django's built-in UserCreationForm with email and name fields.
    """
    email      = forms.EmailField(required=True)
    first_name = forms.CharField(max_length=50)
    last_name  = forms.CharField(max_length=50)

    class Meta:
        model  = User
        fields = ['username', 'first_name', 'last_name', 'email', 'password1', 'password2']


class UserEditForm(forms.ModelForm):
    """
    Admin form for editing an existing user's account details and group membership.
    CheckboxSelectMultiple lets admins assign multiple groups at once.
    """
    class Meta:
        model   = User
        fields  = ['username', 'first_name', 'last_name', 'email', 'is_staff', 'is_active', 'groups']
        widgets = {'groups': forms.CheckboxSelectMultiple()}


class GroupForm(forms.ModelForm):
    """
    Form for creating or editing a Django permission Group.
    Loads all available permissions so admins can fine-tune what each role can do.
    """
    permissions = forms.ModelMultipleChoiceField(
        queryset=None,
        widget=forms.CheckboxSelectMultiple(),
        required=False,
    )

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        from django.contrib.auth.models import Permission
        # Load permissions sorted by app and codename for readability
        self.fields['permissions'].queryset = Permission.objects.select_related('content_type').order_by(
            'content_type__app_label', 'codename'
        )

    class Meta:
        model  = Group
        fields = ['name', 'permissions']


# ─── Products ─────────────────────────────────────────────────────────────────

class ProductForm(forms.ModelForm):
    """Form for creating and editing products in the catalogue."""

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        # Friendly placeholder text for optional FK dropdowns
        self.fields['category'].empty_label = 'Select Category'
        self.fields['supplier'].empty_label = 'Select Supplier (optional)'

    class Meta:
        model   = Product
        fields  = ['name', 'sku', 'category', 'supplier', 'description',
                   'price', 'cost_price', 'stock_quantity', 'low_stock_threshold',
                   'reorder_level', 'image']
        widgets = {'description': forms.Textarea(attrs={'rows': 3})}


class CategoryForm(forms.ModelForm):
    """Form for creating and editing product categories."""

    class Meta:
        model   = Category
        fields  = ['name', 'description']
        widgets = {'description': forms.Textarea(attrs={'rows': 3})}


class SupplierForm(forms.ModelForm):
    """Form for creating and editing supplier records."""

    class Meta:
        model   = Supplier
        fields  = ['name', 'contact_person', 'email', 'phone', 'address']
        widgets = {'address': forms.Textarea(attrs={'rows': 3})}


class ProductSearchForm(forms.Form):
    """
    Filter form on the product list page.
    All fields are optional — submitting with no values shows all products.
    """
    query    = forms.CharField(required=False, widget=forms.TextInput(
        attrs={'placeholder': 'Search products...', 'class': 'form-control'}))
    category = forms.ModelChoiceField(queryset=Category.objects.all(),
                                      required=False, empty_label='All Categories')
    supplier = forms.ModelChoiceField(queryset=Supplier.objects.all(),
                                      required=False, empty_label='All Suppliers')


# ─── Stock Management ─────────────────────────────────────────────────────────

class InventoryTransactionForm(forms.ModelForm):
    """
    Form for recording a stock movement (restock, damage, manual adjustment).
    Validates that removal transactions don't exceed available stock.
    """

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields['product'].empty_label = 'Select Product'
        # Replace the default blank choice with a readable prompt
        self.fields['transaction_type'].choices = [
            ('',        'Select Transaction Type'),
            ('RESTOCK', 'Restock'),
            ('SALE',    'Sale'),
            ('RETURN',  'Return'),
            ('DAMAGE',  'Damage / Loss'),
            ('ADJUST',  'Manual Adjustment'),
        ]

    class Meta:
        model   = InventoryTransaction
        fields  = ['product', 'transaction_type', 'quantity', 'notes']
        widgets = {'notes': forms.Textarea(attrs={'rows': 2})}

    def clean(self):
        """Prevent removing more stock than is currently available."""
        cleaned  = super().clean()
        product  = cleaned.get('product')
        qty      = cleaned.get('quantity')
        t_type   = cleaned.get('transaction_type')
        if product and qty and t_type in ('SALE', 'DAMAGE', 'ADJUST'):
            if qty < 0 and abs(qty) > product.stock_quantity:
                raise forms.ValidationError('Insufficient stock for this transaction.')
        return cleaned


class QuickAdjustForm(forms.Form):
    """
    Lightweight inline form on the product list page.
    Allows a quick +/- stock adjustment without navigating away.
    """
    REASON_CHOICES = [
        ('SALE',    'Sale'),
        ('RESTOCK', 'Restock'),
        ('RETURN',  'Return'),
        ('DAMAGE',  'Damage / Loss'),
        ('ADJUST',  'Manual Adjustment'),
    ]
    quantity = forms.IntegerField(
        widget=forms.NumberInput(attrs={'class': 'form-control form-control-sm', 'style': 'width:80px'}))
    reason   = forms.ChoiceField(choices=REASON_CHOICES,
                                 widget=forms.Select(attrs={'class': 'form-select form-select-sm'}))
    notes    = forms.CharField(required=False,
                               widget=forms.TextInput(attrs={'class': 'form-control form-control-sm',
                                                             'placeholder': 'Optional note'}))


# ─── Stores ───────────────────────────────────────────────────────────────────

class StoreForm(forms.ModelForm):
    """Form for creating and editing store locations."""

    class Meta:
        model   = Store
        fields  = ['name', 'address', 'phone', 'email', 'is_active']
        widgets = {'address': forms.Textarea(attrs={'rows': 3})}


# ─── Customers ────────────────────────────────────────────────────────────────

class CustomerForm(forms.ModelForm):
    """Form for creating and editing customer records."""

    class Meta:
        model   = Customer
        fields  = ['name', 'email', 'phone', 'address', 'credit_limit', 'loyalty_points']
        widgets = {'address': forms.Textarea(attrs={'rows': 2})}
        labels  = {
            'credit_limit':   'Credit Limit',
            'loyalty_points': 'Loyalty Points',
        }


# ─── Purchase Orders ──────────────────────────────────────────────────────────

class PurchaseOrderForm(forms.ModelForm):
    """Form for creating and editing purchase orders sent to suppliers."""

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields['supplier'].empty_label = 'Select Supplier'
        self.fields['store'].empty_label    = 'Select Store (optional)'

    class Meta:
        model   = PurchaseOrder
        fields  = ['supplier', 'store', 'status', 'order_date', 'expected_date', 'notes']
        widgets = {
            'order_date':    forms.DateInput(attrs={'type': 'date'}),
            'expected_date': forms.DateInput(attrs={'type': 'date'}),
            'notes':         forms.Textarea(attrs={'rows': 2}),
        }


class PurchaseOrderItemForm(forms.ModelForm):
    """Form for adding a product line to a purchase order."""

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields['product'].empty_label = 'Select Product'

    class Meta:
        model  = PurchaseOrderItem
        fields = ['product', 'quantity', 'unit_cost']


# ─── Receiving (Goods-In) ─────────────────────────────────────────────────────

class PurchaseOrderReceiveForm(forms.ModelForm):
    """
    Form for marking a Purchase Order as received.
    Captures the goods-receipt details directly on the PO
    (replaces the old separate ReceivingForm).
    """
    class Meta:
        model   = PurchaseOrder
        fields  = ['received_date', 'receiving_notes']
        widgets = {
            'received_date':   forms.DateInput(attrs={'type': 'date'}),
            'receiving_notes': forms.Textarea(attrs={'rows': 2}),
        }
        labels = {
            'received_date':   'Date Received',
            'receiving_notes': 'Receiving Notes',
        }


# ─── Sales ────────────────────────────────────────────────────────────────────

class SaleForm(forms.ModelForm):
    """Form for creating a sale header (customer, store, date, status)."""

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields['customer'].empty_label = 'Walk-in Customer'  # Blank = anonymous walk-in
        self.fields['store'].empty_label    = 'Select Store'

    class Meta:
        model   = Sale
        fields  = ['customer', 'store', 'status', 'sale_date', 'notes']
        widgets = {
            'sale_date': forms.DateInput(attrs={'type': 'date'}),
            'notes':     forms.Textarea(attrs={'rows': 2}),
        }


class SaleItemForm(forms.ModelForm):
    """Form for adding a product line to an existing sale (used in sale_detail view)."""

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields['product'].empty_label = 'Select Product'

    class Meta:
        model  = SaleItem
        fields = ['product', 'quantity', 'unit_price']


# ─── Returns ──────────────────────────────────────────────────────────────────

class ReturnForm(forms.ModelForm):
    """
    Form for creating a return record.
    All FK fields are optional because a return may be:
      - Customer return linked to a sale
      - Supplier return with no sale reference
    """

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields['sale'].empty_label     = 'Select Sale (optional)'
        self.fields['customer'].empty_label = 'Select Customer (optional)'
        self.fields['supplier'].empty_label = 'Select Supplier (optional)'

    class Meta:
        model   = Return
        fields  = ['return_type', 'sale', 'customer', 'supplier', 'return_date', 'notes']
        widgets = {
            'return_date': forms.DateInput(attrs={'type': 'date'}),
            'notes':       forms.Textarea(attrs={'rows': 2}),
        }


class ReturnItemForm(forms.ModelForm):
    """Form for adding a product line to a return record."""

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields['product'].empty_label = 'Select Product'

    class Meta:
        model  = ReturnItem
        fields = ['product', 'quantity', 'reason']


# ─── Leases ───────────────────────────────────────────────────────────────────

class LeaseInSaleForm(forms.ModelForm):
    """
    Form for creating a lease agreement using the unified Sale model.
    sale_type is fixed to 'LEASE'; lease_end_date, daily_rate, and
    lease_status are the rental-specific fields.
    """
    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields['customer'].empty_label = 'Select Customer'
        self.fields['store'].empty_label    = 'Select Store (optional)'

    class Meta:
        model   = Sale
        fields  = ['customer', 'store', 'sale_date', 'lease_end_date',
                   'daily_rate', 'lease_status', 'notes']
        widgets = {
            'sale_date':      forms.DateInput(attrs={'type': 'date'}),
            'lease_end_date': forms.DateInput(attrs={'type': 'date'}),
            'notes':          forms.Textarea(attrs={'rows': 2}),
        }
        labels = {
            'sale_date':      'Start Date',
            'lease_end_date': 'End Date',
            'daily_rate':     'Daily Rate',
            'lease_status':   'Lease Status',
        }


# ─── Internal Messaging ───────────────────────────────────────────────────────

class MessageForm(forms.ModelForm):
    """
    Form for composing an internal message to another system user.
    Only active users are shown in the recipient dropdown.
    """

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields['recipient'].empty_label = 'Select Recipient'
        # Only show active users — inactive accounts can't receive messages
        self.fields['recipient'].queryset = User.objects.filter(
            is_active=True
        ).order_by('first_name', 'username')

    class Meta:
        model   = Message
        fields  = ['recipient', 'subject', 'body']
        widgets = {'body': forms.Textarea(attrs={'rows': 4})}


# ─── System Settings ──────────────────────────────────────────────────────────

class SystemSettingsForm(forms.ModelForm):
    """
    Master settings form — covers all sections of SystemSettings:
    company info, localisation, finance, stock thresholds, theme, and SMTP.
    """

    class Meta:
        model  = SystemSettings
        fields = [
            'app_title', 'company_name', 'company_address',
            'company_email', 'company_phone',
            'favicon', 'company_logo',
            'language', 'timezone', 'date_format',
            'currency_symbol', 'currency_code', 'tax_rate',
            'low_stock_default_threshold',
            'theme_color', 'sidebar_dark',
            'smtp_host', 'smtp_port', 'smtp_user', 'smtp_password',
            'smtp_use_tls', 'email_from', 'email_notifications',
        ]
        widgets = {
            'company_address': forms.Textarea(attrs={'rows': 2}),
            'smtp_password':   forms.PasswordInput(render_value=True),  # Show existing value
            'theme_color':     forms.TextInput(attrs={'type': 'color'}),  # Native colour picker
        }
        labels = {
            'app_title':      'Application Title',
            'company_name':   'Company Name',
            'company_address':'Address',
            'company_email':  'Email Address',
            'company_phone':  'Phone',
            'favicon':        'Favicon',
            'company_logo':   'Logo',
            'tax_rate':       'Tax Rate (%)',
            'email_from':     'From Email Address',
        }


# ─── Accounts (Chart of Accounts & Vouchers) ─────────────────────────────────

from .models import Account, Voucher, VoucherEntry


class AccountForm(forms.ModelForm):
    """Form for creating and editing accounts in the Chart of Accounts."""

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        # Top-level accounts have no parent
        self.fields['parent'].empty_label = 'No Parent (Top Level)'

    class Meta:
        model   = Account
        fields  = ['code', 'name', 'account_type', 'parent', 'description', 'is_active']
        widgets = {'description': forms.Textarea(attrs={'rows': 2})}


class VoucherForm(forms.ModelForm):
    """Form for creating a voucher header (type, number, date, description)."""

    class Meta:
        model   = Voucher
        fields  = ['voucher_type', 'voucher_number', 'date', 'description']
        widgets = {
            'date':        forms.DateInput(attrs={'type': 'date'}),
            'description': forms.Textarea(attrs={'rows': 2}),
        }


class VoucherEntryForm(forms.ModelForm):
    """Form for adding a debit or credit line to a voucher."""

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields['account'].empty_label = 'Select Account'

    class Meta:
        model  = VoucherEntry
        fields = ['account', 'debit', 'credit', 'narration']

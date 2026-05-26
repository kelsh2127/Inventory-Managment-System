from django.shortcuts import render, get_object_or_404, redirect
from django.contrib.auth import login, logout
from django.contrib.auth.decorators import login_required, user_passes_test
from django.contrib.auth.forms import AuthenticationForm
from django.contrib.auth.models import User, Group
from django.contrib import messages
from django.db import transaction as db_transaction
from django.db.models import Q, F, Sum
from django.core.paginator import Paginator
from django.utils import timezone
from datetime import timedelta
from django.http import JsonResponse, HttpResponseForbidden
from django.core.mail import send_mail
from .email_utils import (
    notify_sale_pending_approval, notify_sale_approved,
    notify_sale_rejected, notify_new_message, notify_low_stock,
)
from django.conf import settings as django_settings
from functools import wraps

from .models import (
    Product, Category, Supplier, InventoryTransaction, SystemSettings,
    Store, Customer, PurchaseOrder, PurchaseOrderItem,
    Sale, SaleItem, Return, ReturnItem,
    Message, UserActivityLog, UserProfile,
)
from .forms import (
    RegisterForm, UserEditForm, GroupForm,
    ProductForm, CategoryForm, SupplierForm,
    InventoryTransactionForm, QuickAdjustForm, ProductSearchForm,
    SystemSettingsForm, StoreForm, CustomerForm,
    PurchaseOrderForm, PurchaseOrderItemForm,
    PurchaseOrderReceiveForm,
    SaleForm, SaleItemForm,
    ReturnForm, ReturnItemForm,
    LeaseInSaleForm, MessageForm,
)
from .mixins import (
    get_user_role, is_manager, is_sales_officer,
    manager_required, sales_or_manager_required, role_required,
    ROLE_MANAGER, ROLE_SALES,
)


def is_staff(user):
    return user.is_staff


def staff_required(view_func):
    """Decorator: user must be logged in AND staff. Shows message if not staff."""
    @wraps(view_func)
    @login_required
    def wrapper(request, *args, **kwargs):
        if not request.user.is_staff:
            messages.error(request, 'You do not have permission to access that page. Staff access required.')
            return redirect('dashboard')
        return view_func(request, *args, **kwargs)
    return wrapper


# â”€â”€â”€ Auth â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€

def register_view(request):
    if request.user.is_authenticated:
        return redirect('dashboard')
    form = RegisterForm(request.POST or None)
    if form.is_valid():
        user = form.save()
        login(request, user)
        messages.success(request, f'Welcome, {user.first_name}! Account created.')
        role = get_user_role(user)
        if role == ROLE_SALES:
            return redirect('sales_dashboard')
        return redirect('manager_dashboard')
    return render(request, 'inventory/auth/register.html', {'form': form})


def login_view(request):
    if request.user.is_authenticated:
        return redirect('dashboard')

    # ── Brute-force protection: max 5 attempts per 5 minutes ──
    from django.core.cache import cache
    ip = request.META.get('REMOTE_ADDR', '')
    cache_key = f'login_attempts_{ip}'
    attempts = cache.get(cache_key, 0)

    if request.method == 'POST':
        # Check rate limit
        if attempts >= 5:
            if request.headers.get('X-Requested-With') == 'XMLHttpRequest':
                return JsonResponse({
                    'success': False,
                    'errors': {'__all__': ['Too many login attempts. Please wait 5 minutes before trying again.']}
                }, status=429)
            messages.error(request, 'Too many login attempts. Please wait 5 minutes.')
            return render(request, 'inventory/auth/login.html', {'form': AuthenticationForm(), 'rate_limited': True})

        form = AuthenticationForm(request, data=request.POST)
        if form.is_valid():
            user = form.get_user()
            # Clear failed attempts on success
            cache.delete(cache_key)
            login(request, user)
            UserActivityLog.objects.create(user=user, action='Logged in', ip_address=ip)
            messages.success(request, f'Welcome back, {user.first_name or user.username}!')
            next_url = request.GET.get('next', '')
            if next_url and next_url != '/':
                return redirect(next_url)
            role = get_user_role(user)
            if request.headers.get('X-Requested-With') == 'XMLHttpRequest':
                if not role:
                    logout(request)
                    return JsonResponse({
                        'success': False,
                        'errors': {'__all__': [f'Account "{user.username}" has no role assigned. Contact your administrator.']}
                    }, status=403)
                return JsonResponse({
                    'success': True,
                    'redirect': '/sales/dashboard/' if role == ROLE_SALES else '/manager/dashboard/'
                })
            if role == ROLE_SALES:
                return redirect('sales_dashboard')
            if role == ROLE_MANAGER:
                return redirect('manager_dashboard')
            # No role assigned — log out and show message
            messages.error(request, f'Your account "{user.username}" has no role assigned. Please contact your administrator.')
            logout(request)
            return redirect('login')
        else:
            # Increment failed attempts
            cache.set(cache_key, attempts + 1, timeout=300)  # 5 min window
            remaining = 5 - (attempts + 1)
            if request.headers.get('X-Requested-With') == 'XMLHttpRequest':
                errors = {}
                for field, errs in form.errors.items():
                    errors[field] = [str(e) for e in errs]
                if remaining > 0:
                    errors['_attempts'] = f'{remaining} attempt{"s" if remaining != 1 else ""} remaining before lockout.'
                return JsonResponse({'success': False, 'errors': errors}, status=400)
    else:
        form = AuthenticationForm()

    return render(request, 'inventory/auth/login.html', {'form': form})


def logout_view(request):
    if request.user.is_authenticated:
        UserActivityLog.objects.create(user=request.user, action='Logged out',
                                       ip_address=request.META.get('REMOTE_ADDR'))
    logout(request)
    return redirect('login')


# â”€â”€â”€ Dashboard â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€

@login_required
def dashboard(request):
    """Smart redirect to role-specific dashboard."""
    role = get_user_role(request.user)
    if role == ROLE_SALES:
        return redirect('sales_dashboard')
    return redirect('manager_dashboard')


# ─── Access Denied ────────────────────────────────────────────────────────────

def access_denied(request):
    return render(request, 'inventory/access_denied.html', status=403)


# ─── Manager Dashboard ────────────────────────────────────────────────────────

@login_required
@manager_required
def manager_dashboard(request):
    from django.db.models import Count, Sum as DSum
    cfg = SystemSettings.get()
    today = timezone.now().date()
    month_start = today.replace(day=1)
    week_start = today - timedelta(days=today.weekday())
    last_week_start = week_start - timedelta(days=7)

    # ── Sales KPIs ────────────────────────────────────────────────
    today_sales_qs = Sale.objects.filter(sale_date=today, status='COMPLETED').prefetch_related('items')
    month_sales_qs = Sale.objects.filter(sale_date__gte=month_start, status='COMPLETED').prefetch_related('items')
    all_completed = Sale.objects.filter(status='COMPLETED').prefetch_related('items')

    today_revenue = sum(s.total for s in today_sales_qs)
    month_revenue = sum(s.total for s in month_sales_qs)
    total_revenue  = sum(s.total for s in all_completed)

    # Gross profit = revenue - cost
    def calc_profit(sales_qs):
        profit = 0
        for sale in sales_qs:
            for item in sale.items.all():
                profit += (item.unit_price - item.product.cost_price) * item.quantity
        return profit

    gross_profit = calc_profit(all_completed)

    cash_sales   = Sale.objects.filter(status='COMPLETED').count()
    credit_sales = Sale.objects.filter(status='PENDING').count()
    today_count  = today_sales_qs.count()
    month_count  = month_sales_qs.count()

    # ── Customer KPIs ─────────────────────────────────────────────
    total_customers = Customer.objects.count()
    outstanding_balances = sum(c.outstanding_balance for c in Customer.objects.prefetch_related('sales__items'))

    # ── Inventory KPIs ────────────────────────────────────────────
    all_products = Product.objects.all()
    inventory_value = sum(p.stock_value for p in all_products)
    low_stock_count = Product.objects.filter(stock_quantity__lte=F('low_stock_threshold')).count()
    out_of_stock    = Product.objects.filter(stock_quantity=0).count()
    low_stock_items = Product.objects.filter(stock_quantity__gt=0, stock_quantity__lte=F('low_stock_threshold')).count()
    in_stock        = Product.objects.filter(stock_quantity__gt=F('low_stock_threshold')).count()

    # ── Lease KPIs (leases are now Sale rows with sale_type='LEASE') ──
    active_leases  = Sale.objects.filter(sale_type='LEASE', lease_status='ACTIVE').count()
    overdue_leases = Sale.objects.filter(sale_type='LEASE', lease_status='OVERDUE').count()
    total_leases   = Sale.objects.filter(sale_type='LEASE').count()

    # ── Purchase Orders ───────────────────────────────────────────
    pending_pos = PurchaseOrder.objects.filter(status='ORDERED').count()

    # ── Users ─────────────────────────────────────────────────────
    total_users  = User.objects.count()
    active_users = User.objects.filter(is_active=True).count()
    total_stores = Store.objects.filter(is_active=True).count()

    # ── Recent data ───────────────────────────────────────────────
    recent_sales        = Sale.objects.select_related('customer').order_by('-created_at')[:8]
    recent_transactions = InventoryTransaction.objects.select_related('product', 'created_by').order_by('-created_at')[:8]
    low_stock_products  = Product.objects.filter(stock_quantity__lte=F('low_stock_threshold')).select_related('category')[:8]
    overdue_lease_list  = Sale.objects.filter(
        sale_type='LEASE', lease_status='ACTIVE', lease_end_date__lt=today
    ).select_related('customer').prefetch_related('items__product')[:5]
    pending_vouchers    = 0
    try:
        from .models import Voucher
        pending_vouchers = Voucher.objects.filter(status='PENDING').count()
    except Exception:
        pass

    # ── Pending sale approvals ────────────────────────────────────
    pending_sale_approvals = Sale.objects.filter(status='PENDING_APPROVAL').count()

    # ── Top customers ─────────────────────────────────────────────
    top_customers = Customer.objects.annotate(
        sale_count=Count('sales')
    ).filter(sale_count__gt=0).order_by('-sale_count')[:5]

    # ── Top selling products ──────────────────────────────────────
    from django.db.models import Sum as DSum2
    top_products = SaleItem.objects.values(
        'product__name', 'product__sku'
    ).annotate(
        total_qty=DSum2('quantity')
    ).order_by('-total_qty')[:5]

    # ── Sales trend — last 7 days ─────────────────────────────────
    sales_7d, labels_7d, revenue_7d = [], [], []
    for i in range(6, -1, -1):
        d = today - timedelta(days=i)
        day_sales = Sale.objects.filter(sale_date=d, status='COMPLETED').prefetch_related('items')
        sales_7d.append(day_sales.count())
        revenue_7d.append(float(sum(s.total for s in day_sales)))
        labels_7d.append(d.strftime('%a'))

    # ── Monthly trend — last 6 months ────────────────────────────
    monthly_labels, monthly_revenue = [], []
    for i in range(5, -1, -1):
        from datetime import date as dt_date
        import calendar
        yr = today.year
        mo = today.month - i
        while mo <= 0:
            mo += 12
            yr -= 1
        m_start = dt_date(yr, mo, 1)
        m_end   = dt_date(yr, mo, calendar.monthrange(yr, mo)[1])
        m_sales = Sale.objects.filter(sale_date__gte=m_start, sale_date__lte=m_end, status='COMPLETED').prefetch_related('items')
        monthly_revenue.append(float(sum(s.total for s in m_sales)))
        monthly_labels.append(m_start.strftime('%b'))

    # ── Stock movement chart ──────────────────────────────────────
    stock_in  = InventoryTransaction.objects.filter(transaction_type='RESTOCK', created_at__date__gte=week_start).count()
    stock_out = InventoryTransaction.objects.filter(transaction_type='SALE',    created_at__date__gte=week_start).count()

    # ── Employee activity ─────────────────────────────────────────
    employee_activity = UserActivityLog.objects.values('user__username').annotate(
        action_count=Count('id')
    ).order_by('-action_count')[:5]

    # ── Week comparison ───────────────────────────────────────────
    this_week_sales = Sale.objects.filter(sale_date__gte=week_start, status='COMPLETED').count()
    last_week_sales = Sale.objects.filter(sale_date__gte=last_week_start, sale_date__lt=week_start, status='COMPLETED').count()
    sales_trend = round(((this_week_sales - last_week_sales) / max(last_week_sales, 1)) * 100, 1)

    # ── Session-based alert dismiss flags ────────────────────────
    # An alert is hidden only when the live count exactly matches
    # the count that was stored when the user dismissed it.
    def _alert_visible(key, count):
        dismissed = request.session.get(f'alert_dismissed_{key}', -1)
        return count > 0 and count != dismissed

    context = {
        'cfg': cfg, 'today': today,
        # Sales KPIs
        'today_count': today_count, 'month_count': month_count,
        'today_revenue': today_revenue, 'month_revenue': month_revenue,
        'total_revenue': total_revenue, 'gross_profit': gross_profit,
        'cash_sales': cash_sales, 'credit_sales': credit_sales,
        # Customer
        'total_customers': total_customers, 'outstanding_balances': outstanding_balances,
        # Inventory
        'inventory_value': inventory_value, 'low_stock_count': low_stock_count,
        'in_stock': in_stock, 'low_stock_items': low_stock_items, 'out_of_stock': out_of_stock,
        # Lease
        'active_leases': active_leases, 'overdue_leases': overdue_leases, 'total_leases': total_leases,
        # PO
        'pending_pos': pending_pos, 'pending_vouchers': pending_vouchers,
        'pending_sale_approvals': pending_sale_approvals,
        # Users
        'total_users': total_users, 'active_users': active_users, 'total_stores': total_stores,
        # Lists
        'recent_sales': recent_sales, 'recent_transactions': recent_transactions,
        'low_stock_products': low_stock_products, 'overdue_lease_list': overdue_lease_list,
        'top_customers': top_customers, 'top_products': top_products,
        'employee_activity': employee_activity,
        # Charts
        'sales_7d': sales_7d, 'labels_7d': labels_7d, 'revenue_7d': revenue_7d,
        'monthly_labels': monthly_labels, 'monthly_revenue': monthly_revenue,
        'stock_in': stock_in, 'stock_out': stock_out,
        'sales_trend': sales_trend, 'this_week_sales': this_week_sales,
        # Alert visibility flags (False = user dismissed at this count)
        'show_alert_sales_approvals': _alert_visible('sales_approvals', pending_sale_approvals),
        'show_alert_low_stock':       _alert_visible('low_stock',       low_stock_count),
        'show_alert_pending_pos':     _alert_visible('pending_pos',     pending_pos),
        'show_alert_pending_vouchers':_alert_visible('pending_vouchers',pending_vouchers),
    }
    return render(request, 'inventory/manager_dashboard.html', context)


# ─── Sales Officer Dashboard ──────────────────────────────────────────────────

@login_required
@role_required(ROLE_SALES, ROLE_MANAGER)
def sales_dashboard(request):
    from django.db.models import Count
    cfg = SystemSettings.get()
    today = timezone.now().date()
    week_start  = today - timedelta(days=today.weekday())
    month_start = today.replace(day=1)

    # Scope: only this officer's sales
    my_sales = Sale.objects.filter(created_by=request.user)

    today_sales = my_sales.filter(sale_date=today, status='COMPLETED').prefetch_related('items')
    week_sales  = my_sales.filter(sale_date__gte=week_start, status='COMPLETED').prefetch_related('items')
    month_sales = my_sales.filter(sale_date__gte=month_start, status='COMPLETED').prefetch_related('items')

    today_revenue = sum(s.total for s in today_sales)
    week_revenue  = sum(s.total for s in week_sales)
    month_revenue = sum(s.total for s in month_sales)

    today_count = today_sales.count()
    week_count  = week_sales.count()
    month_count = month_sales.count()

    # Personal target (simple: 50 sales/month as default)
    monthly_target = 50
    achievement_pct = min(round((month_count / monthly_target) * 100, 1), 100)

    # Customers
    total_customers = Customer.objects.count()
    recent_customers = Customer.objects.order_by('-created_at')[:5]
    outstanding_payments = sum(
        c.outstanding_balance for c in Customer.objects.prefetch_related('sales__items')
    )

    # Top products sold by this officer
    top_products = SaleItem.objects.filter(
        sale__created_by=request.user
    ).values('product__name', 'product__sku').annotate(
        total_qty=Count('id')
    ).order_by('-total_qty')[:5]

    # Recent invoices
    recent_invoices = my_sales.select_related('customer').order_by('-created_at')[:8]

    # Sales trend — last 7 days (personal)
    sales_7d, labels_7d = [], []
    for i in range(6, -1, -1):
        d = today - timedelta(days=i)
        sales_7d.append(my_sales.filter(sale_date=d, status='COMPLETED').count())
        labels_7d.append(d.strftime('%a'))

    context = {
        'cfg': cfg, 'today': today,
        'today_count': today_count, 'week_count': week_count, 'month_count': month_count,
        'today_revenue': today_revenue, 'week_revenue': week_revenue, 'month_revenue': month_revenue,
        'monthly_target': monthly_target, 'achievement_pct': achievement_pct,
        'total_customers': total_customers, 'recent_customers': recent_customers,
        'outstanding_payments': outstanding_payments,
        'top_products': top_products, 'recent_invoices': recent_invoices,
        'sales_7d': sales_7d, 'labels_7d': labels_7d,
    }
    return render(request, 'inventory/sales_dashboard.html', context)


# â”€â”€â”€ Products â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€

@login_required
def product_list(request):
    settings = SystemSettings.get()
    form = ProductSearchForm(request.GET or None)
    products = Product.objects.select_related('category', 'supplier').all()

    if form.is_valid():
        query = form.cleaned_data.get('query')
        category = form.cleaned_data.get('category')
        supplier = form.cleaned_data.get('supplier')
        if query:
            products = products.filter(Q(name__icontains=query) | Q(sku__icontains=query))
        if category:
            products = products.filter(category=category)
        if supplier:
            products = products.filter(supplier=supplier)

    paginator = Paginator(products, 10)
    page_obj = paginator.get_page(request.GET.get('page'))
    return render(request, 'inventory/products/list.html', {
        'page_obj': page_obj, 'form': form,
        'adjust_form': QuickAdjustForm(), 'settings': settings,
    })


@login_required
def product_detail(request, pk):
    product = get_object_or_404(Product, pk=pk)
    transactions = product.transactions.select_related('created_by')[:30]
    settings = SystemSettings.get()
    return render(request, 'inventory/products/detail.html', {
        'product': product, 'transactions': transactions,
        'adjust_form': QuickAdjustForm(), 'settings': settings,
    })


@login_required
def product_price_api(request, pk):
    """Return product price and stock as JSON for the POS."""
    product = get_object_or_404(Product, pk=pk)
    return JsonResponse({
        'price': float(product.price),
        'stock': product.stock_quantity,
        'name': product.name,
        'sku': product.sku,
    })


@login_required
def product_create(request):
    form = ProductForm(request.POST or None, request.FILES or None)
    if form.is_valid():
        form.save()
        messages.success(request, 'Product created successfully.')
        return redirect('product_list')
    return render(request, 'inventory/products/form.html', {'form': form, 'title': 'Add Product'})


@login_required
def product_update(request, pk):
    product = get_object_or_404(Product, pk=pk)
    form = ProductForm(request.POST or None, request.FILES or None, instance=product)
    if form.is_valid():
        form.save()
        messages.success(request, 'Product updated.')
        return redirect('product_list')
    return render(request, 'inventory/products/form.html', {
        'form': form, 'title': 'Edit Product', 'product': product
    })


@login_required
def product_delete(request, pk):
    product = get_object_or_404(Product, pk=pk)
    if request.method == 'POST':
        product.delete()
        messages.success(request, 'Product deleted.')
        return redirect('product_list')
    return render(request, 'inventory/products/confirm_delete.html', {'object': product})


@login_required
def product_adjust(request, pk):
    """Quick +/- stock adjustment from product list or detail page."""
    product = get_object_or_404(Product, pk=pk)
    if request.method == 'POST':
        form = QuickAdjustForm(request.POST)
        if form.is_valid():
            qty = form.cleaned_data['quantity']
            reason = form.cleaned_data['reason']
            notes = form.cleaned_data.get('notes', '')
            # Prevent going below zero
            if product.stock_quantity + qty < 0:
                messages.error(request, f'Cannot reduce stock below 0. Current stock: {product.stock_quantity}')
            else:
                InventoryTransaction.objects.create(
                    product=product,
                    transaction_type=reason,
                    quantity=qty,
                    notes=notes,
                    created_by=request.user,
                )
                direction = f'+{qty}' if qty >= 0 else str(qty)
                messages.success(request, f'Stock adjusted ({direction}) for {product.name}.')
        else:
            messages.error(request, 'Invalid adjustment data.')
    return redirect(request.POST.get('next', 'product_list'))


# â”€â”€â”€ Categories â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€

@login_required
def category_list(request):
    categories = Category.objects.all()
    return render(request, 'inventory/categories/list.html', {'categories': categories})


@login_required
def category_create(request):
    form = CategoryForm(request.POST or None)
    if form.is_valid():
        form.save()
        messages.success(request, 'Category created.')
        return redirect('category_list')
    return render(request, 'inventory/categories/form.html', {'form': form, 'title': 'Add Category'})


@login_required
def category_update(request, pk):
    category = get_object_or_404(Category, pk=pk)
    form = CategoryForm(request.POST or None, instance=category)
    if form.is_valid():
        form.save()
        messages.success(request, 'Category updated.')
        return redirect('category_list')
    return render(request, 'inventory/categories/form.html', {'form': form, 'title': 'Edit Category'})


@login_required
def category_delete(request, pk):
    category = get_object_or_404(Category, pk=pk)
    if request.method == 'POST':
        category.delete()
        messages.success(request, 'Category deleted.')
        return redirect('category_list')
    return render(request, 'inventory/categories/confirm_delete.html', {'object': category})


# â”€â”€â”€ Suppliers â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€

@login_required
def supplier_list(request):
    suppliers = Supplier.objects.all()
    return render(request, 'inventory/suppliers/list.html', {'suppliers': suppliers})


@login_required
def supplier_create(request):
    form = SupplierForm(request.POST or None)
    if form.is_valid():
        form.save()
        messages.success(request, 'Supplier added.')
        return redirect('supplier_list')
    return render(request, 'inventory/suppliers/form.html', {'form': form, 'title': 'Add Supplier'})


@login_required
def supplier_update(request, pk):
    supplier = get_object_or_404(Supplier, pk=pk)
    form = SupplierForm(request.POST or None, instance=supplier)
    if form.is_valid():
        form.save()
        messages.success(request, 'Supplier updated.')
        return redirect('supplier_list')
    return render(request, 'inventory/suppliers/form.html', {'form': form, 'title': 'Edit Supplier'})


@login_required
def supplier_delete(request, pk):
    supplier = get_object_or_404(Supplier, pk=pk)
    if request.method == 'POST':
        supplier.delete()
        messages.success(request, 'Supplier deleted.')
        return redirect('supplier_list')
    return render(request, 'inventory/suppliers/confirm_delete.html', {'object': supplier})


# â”€â”€â”€ Transactions â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€

@login_required
def transaction_list(request):
    transactions = InventoryTransaction.objects.select_related('product', 'created_by').all()
    # filter by type
    t_type = request.GET.get('type')
    if t_type:
        transactions = transactions.filter(transaction_type=t_type)
    paginator = Paginator(transactions, 15)
    page_obj = paginator.get_page(request.GET.get('page'))
    return render(request, 'inventory/transactions/list.html', {
        'page_obj': page_obj,
        'type_choices': InventoryTransaction.TRANSACTION_TYPES,
        'selected_type': t_type,
    })


@login_required
def transaction_create(request):
    initial = {}
    if request.GET.get('product'):
        initial['product'] = request.GET.get('product')
    form = InventoryTransactionForm(request.POST or None, initial=initial)
    if form.is_valid():
        t = form.save(commit=False)
        t.created_by = request.user
        t.save()
        messages.success(request, 'Transaction recorded.')
        return redirect('transaction_list')
    return render(request, 'inventory/transactions/form.html', {'form': form})


# â”€â”€â”€ Reports â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€

@login_required
def report_inventory(request):
    settings = SystemSettings.get()
    products = Product.objects.select_related('category', 'supplier').all()
    total_value = sum(p.stock_value for p in products)
    low_count = sum(1 for p in products if p.is_low_stock)
    return render(request, 'inventory/reports/inventory.html', {
        'products': products, 'total_value': total_value,
        'low_count': low_count, 'settings': settings,
    })


@login_required
def report_stock_movement(request):
    days = int(request.GET.get('days', 30))
    since = timezone.now() - timedelta(days=days)
    transactions = InventoryTransaction.objects.filter(
        created_at__gte=since
    ).select_related('product', 'created_by')

    # Summary by type
    summary = {}
    for t in transactions:
        summary[t.transaction_type] = summary.get(t.transaction_type, 0) + abs(t.quantity)

    return render(request, 'inventory/reports/stock_movement.html', {
        'transactions': transactions, 'days': days, 'summary': summary,
    })


# â”€â”€â”€ Settings â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€

@manager_required
def system_settings(request):
    cfg = SystemSettings.get()
    form = SystemSettingsForm(request.POST or None, request.FILES or None, instance=cfg)
    users = User.objects.all().order_by('username')

    # Build timezone choices grouped by region
    import pytz
    tz_choices = [('UTC', 'UTC — Coordinated Universal Time')]
    regions = {}
    for tz in pytz.common_timezones:
        parts = tz.split('/', 1)
        region = parts[0] if len(parts) > 1 else 'Other'
        regions.setdefault(region, []).append((tz, tz.replace('_', ' ')))
    for region in sorted(regions):
        for val, label in sorted(regions[region], key=lambda x: x[1]):
            tz_choices.append((val, f'{region} — {label.split("/")[-1] if "/" in label else label}'))

    if form.is_valid():
        form.save()
        messages.success(request, 'Settings saved successfully.')
        return redirect('system_settings')
    return render(request, 'inventory/settings.html', {
        'form': form, 'users': users, 'cfg': cfg,
        'timezone_choices': tz_choices,
        'lang': cfg.language,
        'tz': cfg.timezone,
        'dfmt': cfg.date_format,
    })


@manager_required
def toggle_staff(request, pk):
    if request.method == 'POST':
        user = get_object_or_404(User, pk=pk)
        if user != request.user:
            user.is_staff = not user.is_staff
            user.save()
            messages.success(request, f"{'Granted' if user.is_staff else 'Revoked'} staff access for {user.username}.")
    return redirect('system_settings')


# â”€â”€â”€ Users â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€

@manager_required
def user_list(request):
    users = User.objects.all().order_by('username').prefetch_related('profile')
    return render(request, 'inventory/users/list.html', {'users': users})


@manager_required
def user_edit(request, pk):
    u = get_object_or_404(User, pk=pk)
    profile, _ = UserProfile.objects.get_or_create(user=u)
    form = UserEditForm(request.POST or None, instance=u)
    if form.is_valid():
        form.save()
        phone = request.POST.get('phone', '').strip()
        profile.phone = phone
        profile.save()
        messages.success(request, f'User {u.username} updated.')
        return redirect('user_list')
    return render(request, 'inventory/users/form.html', {
        'form': form, 'title': f'Edit {u.username}', 'profile': profile
    })


@manager_required
def user_delete(request, pk):
    u = get_object_or_404(User, pk=pk)
    if request.method == 'POST':
        u.delete()
        messages.success(request, 'User deleted.')
        return redirect('user_list')
    return render(request, 'inventory/users/confirm_delete.html', {'object': u})


@manager_required
def add_user(request):
    """Manager-only view to create a new user and assign their role."""
    form = RegisterForm(request.POST or None)
    if form.is_valid():
        user = form.save()
        # Assign role
        role_name = request.POST.get('role', '').strip()
        if role_name in ('Manager', 'Sales Officer'):
            group, _ = Group.objects.get_or_create(name=role_name)
            user.groups.set([group])
            # Managers get staff access
            if role_name == 'Manager':
                user.is_staff = True
                user.save()
        else:
            # Default to Sales Officer if nothing selected
            group, _ = Group.objects.get_or_create(name='Sales Officer')
            user.groups.set([group])
        # Save phone to profile
        phone = request.POST.get('phone', '').strip()
        if phone:
            profile, _ = UserProfile.objects.get_or_create(user=user)
            profile.phone = phone
            profile.save()
        messages.success(request, f'User "{user.username}" created as {role_name or "Sales Officer"}.')
        return redirect('user_list')
    return render(request, 'inventory/users/add_user.html', {'form': form, 'title': 'Add User'})


# â”€â”€â”€ Role / Permissions â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€

@manager_required
def role_list(request):
    groups = Group.objects.prefetch_related('permissions').all()
    return render(request, 'inventory/roles/list.html', {'groups': groups})


@manager_required
def role_create(request):
    form = GroupForm(request.POST or None)
    if form.is_valid():
        form.save()
        messages.success(request, 'Role created.')
        return redirect('role_list')
    return render(request, 'inventory/roles/form.html', {'form': form, 'title': 'Create Role'})


@manager_required
def role_edit(request, pk):
    group = get_object_or_404(Group, pk=pk)
    form = GroupForm(request.POST or None, instance=group)
    if form.is_valid():
        form.save()
        messages.success(request, 'Role updated.')
        return redirect('role_list')
    return render(request, 'inventory/roles/form.html', {'form': form, 'title': f'Edit {group.name}'})


@manager_required
def role_delete(request, pk):
    group = get_object_or_404(Group, pk=pk)
    if request.method == 'POST':
        group.delete()
        messages.success(request, 'Role deleted.')
        return redirect('role_list')
    return render(request, 'inventory/roles/confirm_delete.html', {'object': group})


# â”€â”€â”€ Store â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€

@login_required
def store_list(request):
    stores = Store.objects.all()
    return render(request, 'inventory/stores/list.html', {'stores': stores})


@manager_required
def store_create(request):
    form = StoreForm(request.POST or None)
    if form.is_valid():
        form.save()
        messages.success(request, 'Store created.')
        return redirect('store_list')
    return render(request, 'inventory/stores/form.html', {'form': form, 'title': 'Add Store'})


@manager_required
def store_edit(request, pk):
    store = get_object_or_404(Store, pk=pk)
    form = StoreForm(request.POST or None, instance=store)
    if form.is_valid():
        form.save()
        messages.success(request, 'Store updated.')
        return redirect('store_list')
    return render(request, 'inventory/stores/form.html', {'form': form, 'title': 'Edit Store'})


@manager_required
def store_delete(request, pk):
    store = get_object_or_404(Store, pk=pk)
    if request.method == 'POST':
        store.delete()
        messages.success(request, 'Store deleted.')
        return redirect('store_list')
    return render(request, 'inventory/stores/confirm_delete.html', {'object': store})


# â”€â”€â”€ Customer â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€

@login_required
def customer_list(request):
    customers = Customer.objects.all()
    return render(request, 'inventory/customers/list.html', {'customers': customers})


@login_required
def customer_detail(request, pk):
    customer = get_object_or_404(Customer, pk=pk)
    sales = customer.sales.prefetch_related('items__product').order_by('-created_at')
    total_spent = customer.total_spent
    outstanding = customer.outstanding_balance
    return render(request, 'inventory/customers/detail.html', {
        'customer': customer,
        'sales': sales,
        'total_spent': total_spent,
        'outstanding': outstanding,
        'cfg': SystemSettings.get(),
    })


@login_required
def customer_create(request):
    form = CustomerForm(request.POST or None)
    if form.is_valid():
        customer = form.save()
        UserActivityLog.objects.create(user=request.user, action=f'Created customer: {customer.name}', ip_address=request.META.get('REMOTE_ADDR'))
        messages.success(request, 'Customer added.')
        return redirect('customer_list')
    return render(request, 'inventory/customers/form.html', {'form': form, 'title': 'Add Customer'})


@login_required
def customer_edit(request, pk):
    customer = get_object_or_404(Customer, pk=pk)
    form = CustomerForm(request.POST or None, instance=customer)
    if form.is_valid():
        form.save()
        UserActivityLog.objects.create(user=request.user, action=f'Edited customer: {customer.name}', ip_address=request.META.get('REMOTE_ADDR'))
        messages.success(request, 'Customer updated.')
        return redirect('customer_list')
    return render(request, 'inventory/customers/form.html', {'form': form, 'title': 'Edit Customer'})


@manager_required
def customer_delete(request, pk):
    customer = get_object_or_404(Customer, pk=pk)
    if request.method == 'POST':
        customer.delete()
        messages.success(request, 'Customer deleted.')
        return redirect('customer_list')
    return render(request, 'inventory/customers/confirm_delete.html', {'object': customer})


# â”€â”€â”€ Purchase Order â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€

@login_required
def po_list(request):
    orders = PurchaseOrder.objects.select_related('supplier', 'store').all()
    return render(request, 'inventory/purchase_orders/list.html', {'orders': orders})


@login_required
def po_create(request):
    form = PurchaseOrderForm(request.POST or None)
    if form.is_valid():
        po = form.save(commit=False)
        po.created_by = request.user
        po.save()
        messages.success(request, f'Purchase Order {po} created.')
        return redirect('po_detail', pk=po.pk)
    return render(request, 'inventory/purchase_orders/form.html', {'form': form, 'title': 'New Purchase Order'})


@login_required
def po_detail(request, pk):
    po = get_object_or_404(PurchaseOrder, pk=pk)
    item_form = PurchaseOrderItemForm(request.POST or None)
    if request.method == 'POST' and item_form.is_valid():
        item = item_form.save(commit=False)
        item.order = po
        item.save()
        messages.success(request, 'Item added.')
        return redirect('po_detail', pk=pk)
    return render(request, 'inventory/purchase_orders/detail.html', {'po': po, 'item_form': item_form})


@login_required
def po_edit(request, pk):
    po = get_object_or_404(PurchaseOrder, pk=pk)
    form = PurchaseOrderForm(request.POST or None, instance=po)
    if form.is_valid():
        form.save()
        messages.success(request, 'Purchase Order updated.')
        return redirect('po_detail', pk=pk)
    return render(request, 'inventory/purchase_orders/form.html', {'form': form, 'title': 'Edit Purchase Order'})


@login_required
def po_delete(request, pk):
    po = get_object_or_404(PurchaseOrder, pk=pk)
    if request.method == 'POST':
        po.delete()
        messages.success(request, 'Purchase Order deleted.')
        return redirect('po_list')
    return render(request, 'inventory/purchase_orders/confirm_delete.html', {'object': po})


@login_required
def po_item_delete(request, pk):
    item = get_object_or_404(PurchaseOrderItem, pk=pk)
    po_pk = item.order.pk
    item.delete()
    messages.success(request, 'Item removed.')
    return redirect('po_detail', pk=po_pk)


# ─── PO Receiving (merged from Receiving model) ──────────────────────────────

@login_required
def po_receive(request, pk):
    """
    Mark a Purchase Order as received.
    Records received_date, received_by, and receiving_notes on the PO.
    Creates InventoryTransactions to restock each line item.
    """
    po   = get_object_or_404(PurchaseOrder, pk=pk)
    form = PurchaseOrderReceiveForm(request.POST or None, instance=po)

    if request.method == 'POST' and form.is_valid():
        with db_transaction.atomic():
            po = form.save(commit=False)
            po.is_received = True
            po.received_by = request.user
            po.status      = 'RECEIVED'
            po.save()

            for item in po.items.select_related('product').all():
                item.received_qty = item.quantity
                item.save(update_fields=['received_qty'])
                InventoryTransaction.objects.create(
                    product=item.product,
                    transaction_type='RESTOCK',
                    quantity=item.quantity,
                    notes=f'Received via PO-{po.pk:04d}',
                    created_by=request.user,
                )

            UserActivityLog.objects.create(
                user=request.user,
                action=f'Marked PO-{po.pk:04d} as received ({po.items.count()} items)',
                ip_address=request.META.get('REMOTE_ADDR'),
            )
            messages.success(request, f'PO-{po.pk:04d} marked as received. Stock updated.')
        return redirect('po_detail', pk=po.pk)

    return render(request, 'inventory/purchase_orders/receive.html', {
        'po': po, 'form': form,
    })


# â”€â”€â”€ Sales â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€

@login_required
def sale_list(request):
    role   = get_user_role(request.user)
    status = request.GET.get('status', '').upper()

    # Sales officers only see their own sales; managers see all
    if role == ROLE_SALES:
        sales = Sale.objects.filter(created_by=request.user).select_related('customer', 'store')
    else:
        sales = Sale.objects.select_related('customer', 'store').all()

    if status in ('PENDING', 'COMPLETED', 'CANCELLED', 'PENDING_APPROVAL'):
        sales = sales.filter(status=status)

    # Count pending approvals for manager badge
    pending_approval_count = Sale.objects.filter(status='PENDING_APPROVAL').count() if role == ROLE_MANAGER else 0

    return render(request, 'inventory/sales/list.html', {
        'sales': sales,
        'current_status': status,
        'pending_approval_count': pending_approval_count,
    })


@login_required
@role_required(ROLE_SALES, ROLE_MANAGER)
def sale_create(request):
    """Single-page POS: Sales Officers only. Managers cannot create sales."""
    from django.db import transaction as db_tx
    import json

    # Managers cannot create sales — they only approve
    if get_user_role(request.user) == ROLE_MANAGER:
        messages.error(request, 'Managers cannot create sales. Please use the Approvals section.')
        return redirect('sale_list')

    cfg = SystemSettings.get()
    APPROVAL_THRESHOLD = Sale.APPROVAL_THRESHOLD
    # Products grouped by category for the menu grid
    categories = Category.objects.prefetch_related(
        'products'
    ).filter(products__stock_quantity__gt=0).distinct().order_by('name')
    # Also collect uncategorised in-stock products
    uncategorised = Product.objects.filter(
        stock_quantity__gt=0, category__isnull=True
    ).order_by('name')
    customers = Customer.objects.order_by('name')
    stores    = Store.objects.filter(is_active=True).order_by('name')

    if request.method == 'POST':
        # ── Parse header fields ──
        customer_id = request.POST.get('customer') or None
        store_id    = request.POST.get('store') or None
        status      = request.POST.get('status', 'COMPLETED')
        sale_date   = request.POST.get('sale_date')
        notes       = request.POST.get('notes', '')

        # ── Parse line items from JSON ──
        items_json = request.POST.get('items_json', '[]')
        try:
            items_data = json.loads(items_json)
        except (ValueError, TypeError):
            items_data = []

        errors = []
        if not items_data:
            errors.append('Please add at least one product to the sale.')

        if not errors:
            try:
                with db_tx.atomic():
                    # Calculate total first to determine if approval needed
                    sale_total = sum(
                        float(item['unit_price']) * int(item['quantity']) * (1 - float(item.get('discount', 0)) / 100)
                        for item in items_data
                    )
                    needs_approval = sale_total > APPROVAL_THRESHOLD

                    # If needs approval, keep items in stock until approved
                    final_status = 'PENDING_APPROVAL' if needs_approval else status

                    sale = Sale(
                        customer_id=customer_id,
                        store_id=store_id,
                        status=final_status,
                        sale_date=sale_date,
                        notes=notes,
                        created_by=request.user,
                    )
                    sale.save()

                    for item in items_data:
                        product = Product.objects.select_for_update().get(pk=item['product_id'])
                        qty      = int(item['quantity'])
                        price    = float(item['unit_price'])
                        discount = float(item.get('discount', 0))

                        if product.stock_quantity < qty:
                            raise ValueError(f'Insufficient stock for "{product.name}". '
                                             f'Available: {product.stock_quantity}')

                        SaleItem.objects.create(
                            sale=sale,
                            product=product,
                            quantity=qty,
                            unit_price=price,
                            discount=discount,
                        )

                        # Only deduct stock if NOT pending approval
                        if not needs_approval:
                            InventoryTransaction.objects.create(
                                product=product,
                                transaction_type='SALE',
                                quantity=-qty,
                                notes=f'Sale {sale}',
                                created_by=request.user,
                            )
                            product.stock_quantity -= qty
                            product.save(update_fields=['stock_quantity'])

                    UserActivityLog.objects.create(
                        user=request.user,
                        action=f'Created sale {sale} with {len(items_data)} item(s)',
                        ip_address=request.META.get('REMOTE_ADDR'),
                    )

                if needs_approval:
                    messages.warning(request,
                        f'Sale {sale} totals {cfg.currency_symbol}{sale_total:,.2f} — '
                        f'above the {cfg.currency_symbol}{APPROVAL_THRESHOLD:,} threshold. '
                        f'Sent for manager approval.')
                    notify_sale_pending_approval(sale, cfg)
                else:
                    messages.success(request, f'Sale {sale} created successfully.')
                return redirect('sale_detail', pk=sale.pk)
            except ValueError as e:
                errors.append(str(e))
            except Exception as e:
                errors.append(f'Error saving sale: {e}')

        for err in errors:
            messages.error(request, err)

    return render(request, 'inventory/sales/form.html', {
        'title': 'New Sale / POS',
        'categories': categories,
        'uncategorised': uncategorised,
        'customers': customers,
        'stores': stores,
        'cfg': cfg,
    })


@login_required
def sale_detail(request, pk):
    sale = get_object_or_404(Sale, pk=pk)
    cfg  = SystemSettings.get()
    item_form = SaleItemForm(request.POST or None)
    if request.method == 'POST' and item_form.is_valid():
        with db_transaction.atomic():
            item = item_form.save(commit=False)
            item.sale     = sale
            # Accept discount as percentage from hidden field
            item.discount = float(request.POST.get('discount', 0) or 0)
            if item.product.stock_quantity < item.quantity:
                messages.error(request, f'Insufficient stock for {item.product.name}.')
            else:
                item.save()
                InventoryTransaction.objects.create(
                    product=item.product,
                    transaction_type='SALE',
                    quantity=-item.quantity,
                    notes=f'Sale {sale}',
                    created_by=request.user,
                )
                UserActivityLog.objects.create(
                    user=request.user,
                    action=f'Added item {item.product.name} to {sale}',
                    ip_address=request.META.get('REMOTE_ADDR'),
                )
                messages.success(request, 'Item added and stock updated.')
        return redirect('sale_detail', pk=pk)
    return render(request, 'inventory/sales/detail.html', {
        'sale': sale, 'item_form': item_form, 'cfg': cfg,
    })


@login_required
def sale_delete(request, pk):
    sale = get_object_or_404(Sale, pk=pk)
    if request.method == 'POST':
        sale.delete()
        messages.success(request, 'Sale deleted.')
        return redirect('sale_list')
    return render(request, 'inventory/sales/confirm_delete.html', {'object': sale})


# ─── Sale Approval (Manager only) ────────────────────────────────────────────

@login_required
def sale_approval_list(request):
    """Manager view: list all sales pending approval."""
    if get_user_role(request.user) != ROLE_MANAGER:
        return redirect('access_denied')
    pending = Sale.objects.filter(status='PENDING_APPROVAL').select_related(
        'customer', 'created_by'
    ).prefetch_related('items').order_by('-created_at')
    cfg = SystemSettings.get()
    return render(request, 'inventory/sales/approval_list.html', {
        'pending_sales': pending,
        'cfg': cfg,
        'threshold': Sale.APPROVAL_THRESHOLD,
    })


@login_required
@manager_required
def sale_approve(request, pk):
    """Manager approves a sale — deducts stock and marks COMPLETED."""
    sale = get_object_or_404(Sale, pk=pk, status='PENDING_APPROVAL')
    if request.method == 'POST':
        with db_transaction.atomic():
            # Deduct stock for each item now that it's approved
            for item in sale.items.select_related('product').all():
                product = Product.objects.select_for_update().get(pk=item.product_id)
                if product.stock_quantity < item.quantity:
                    messages.error(request,
                        f'Cannot approve: insufficient stock for "{product.name}" '
                        f'(need {item.quantity}, have {product.stock_quantity}).')
                    return redirect('sale_approval_list')
                InventoryTransaction.objects.create(
                    product=product,
                    transaction_type='SALE',
                    quantity=-item.quantity,
                    notes=f'Approved sale {sale}',
                    created_by=request.user,
                )
                product.stock_quantity -= item.quantity
                product.save(update_fields=['stock_quantity'])

            sale.status = 'COMPLETED'
            sale.approved_by = request.user
            sale.approved_at = timezone.now()
            sale.save(update_fields=['status', 'approved_by', 'approved_at'])

            UserActivityLog.objects.create(
                user=request.user,
                action=f'Approved sale {sale}',
                ip_address=request.META.get('REMOTE_ADDR'),
            )
        messages.success(request, f'Sale {sale} approved and completed.')
        notify_sale_approved(sale)
    return redirect('sale_approval_list')


@login_required
@manager_required
def sale_reject(request, pk):
    """Manager rejects a sale — marks it CANCELLED."""
    sale = get_object_or_404(Sale, pk=pk, status='PENDING_APPROVAL')
    if request.method == 'POST':
        reason = request.POST.get('reason', '')
        sale.status = 'CANCELLED'
        sale.notes = f'{sale.notes}\n[Rejected by {request.user.username}: {reason}]'.strip()
        sale.save(update_fields=['status', 'notes'])
        UserActivityLog.objects.create(
            user=request.user,
            action=f'Rejected sale {sale}',
            ip_address=request.META.get('REMOTE_ADDR'),
        )
        messages.warning(request, f'Sale {sale} rejected.')
        notify_sale_rejected(sale, reason)
    return redirect('sale_approval_list')


# â”€â”€â”€ Returns â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€

@login_required
def return_list(request):
    returns = Return.objects.select_related('customer', 'supplier').all()
    return render(request, 'inventory/returns/list.html', {'returns': returns})


@login_required
def return_create(request):
    form = ReturnForm(request.POST or None)
    if form.is_valid():
        ret = form.save(commit=False)
        ret.created_by = request.user
        ret.save()
        messages.success(request, f'Return {ret} created.')
        return redirect('return_detail', pk=ret.pk)
    return render(request, 'inventory/returns/form.html', {'form': form, 'title': 'New Return'})


@login_required
def return_detail(request, pk):
    ret = get_object_or_404(Return, pk=pk)
    item_form = ReturnItemForm(request.POST or None)
    if request.method == 'POST' and item_form.is_valid():
        item = item_form.save(commit=False)
        item.ret = ret
        item.save()
        InventoryTransaction.objects.create(
            product=item.product,
            transaction_type='RETURN',
            quantity=item.quantity,
            notes=f'Return {ret}',
            created_by=request.user,
        )
        messages.success(request, 'Item returned and stock updated.')
        return redirect('return_detail', pk=pk)
    return render(request, 'inventory/returns/detail.html', {'ret': ret, 'item_form': item_form})


@login_required
def return_delete(request, pk):
    ret = get_object_or_404(Return, pk=pk)
    if request.method == 'POST':
        ret.delete()
        messages.success(request, 'Return deleted.')
        return redirect('return_list')
    return render(request, 'inventory/returns/confirm_delete.html', {'object': ret})


# ─── Leases (merged into Sale with sale_type='LEASE') ────────────────────────

@login_required
def lease_list(request):
    """List all lease-type sales."""
    leases = Sale.objects.filter(sale_type='LEASE').select_related(
        'customer', 'store').prefetch_related('items__product')
    return render(request, 'inventory/leases/list.html', {'leases': leases})


@login_required
def lease_create(request):
    """Create a new lease agreement as a Sale with sale_type='LEASE'."""
    form = LeaseInSaleForm(request.POST or None)
    if request.method == 'POST' and form.is_valid():
        lease = form.save(commit=False)
        lease.sale_type  = 'LEASE'
        lease.status     = 'COMPLETED'
        lease.created_by = request.user
        lease.save()
        messages.success(request, f'Lease {lease} created.')
        return redirect('lease_list')
    return render(request, 'inventory/leases/form.html', {'form': form, 'title': 'New Lease'})


@login_required
def lease_edit(request, pk):
    """Edit an existing lease."""
    lease = get_object_or_404(Sale, pk=pk, sale_type='LEASE')
    form  = LeaseInSaleForm(request.POST or None, instance=lease)
    if form.is_valid():
        form.save()
        messages.success(request, 'Lease updated.')
        return redirect('lease_list')
    return render(request, 'inventory/leases/form.html', {'form': form, 'title': 'Edit Lease'})


@login_required
def lease_delete(request, pk):
    """Delete a lease."""
    lease = get_object_or_404(Sale, pk=pk, sale_type='LEASE')
    if request.method == 'POST':
        lease.delete()
        messages.success(request, 'Lease deleted.')
        return redirect('lease_list')
    return render(request, 'inventory/leases/confirm_delete.html', {'object': lease})


# â”€â”€â”€ Messages â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€

@login_required
def message_inbox(request):
    # Mark all unread messages as read when the inbox is opened
    Message.objects.filter(recipient=request.user, is_read=False).update(is_read=True)
    msgs = Message.objects.filter(recipient=request.user).select_related('sender')
    return render(request, 'inventory/messages/inbox.html', {'msgs': msgs})


@login_required
def unread_count_api(request):
    """JSON endpoint — returns current unread message count for the logged-in user."""
    from django.http import JsonResponse
    count = Message.objects.filter(recipient=request.user, is_read=False).count()
    return JsonResponse({'unread_count': count})


@login_required
def message_sent(request):
    msgs = Message.objects.filter(sender=request.user).select_related('recipient')
    return render(request, 'inventory/messages/sent.html', {'msgs': msgs})


@login_required
def message_compose(request):
    form = MessageForm(request.POST or None)
    if form.is_valid():
        msg = form.save(commit=False)
        msg.sender = request.user
        msg.save()
        notify_new_message(msg)
        messages.success(request, 'Message sent.')
        return redirect('message_inbox')
    return render(request, 'inventory/messages/compose.html', {'form': form})


@login_required
def message_read(request, pk):
    msg = get_object_or_404(Message, pk=pk)
    if msg.recipient == request.user and not msg.is_read:
        msg.is_read = True
        msg.save()
    return render(request, 'inventory/messages/read.html', {'msg': msg})


@login_required
def message_delete(request, pk):
    msg = get_object_or_404(Message, pk=pk)
    if request.method == 'POST' and (msg.sender == request.user or msg.recipient == request.user):
        msg.delete()
        messages.success(request, 'Message deleted.')
    return redirect('message_inbox')


# â”€â”€â”€ Reports (Sales & Purchase) â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€

@login_required
def report_sales(request):
    role = get_user_role(request.user)
    my_sales_only = request.GET.get('my_sales') == '1' or role == ROLE_SALES
    sales = Sale.objects.select_related('customer', 'store').prefetch_related('items__product')
    if my_sales_only:
        sales = sales.filter(created_by=request.user)
    sales = sales.all()
    total = sum(s.total for s in sales)
    return render(request, 'inventory/reports/sales.html', {
        'sales': sales,
        'total': total,
        'my_sales_only': my_sales_only,
    })


@login_required
def report_purchases(request):
    orders = PurchaseOrder.objects.select_related('supplier').prefetch_related('items__product').all()
    total = sum(o.total for o in orders)
    return render(request, 'inventory/reports/purchases.html', {'orders': orders, 'total': total})


# â”€â”€â”€ Backup â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€

@manager_required
def backup_view(request):
    import subprocess, os
    from django.conf import settings as conf
    db = conf.DATABASES['default']
    result = None
    if request.method == 'POST':
        backup_dir = os.path.join(conf.BASE_DIR, 'backups')
        os.makedirs(backup_dir, exist_ok=True)
        filename = f"backup_{timezone.now().strftime('%Y%m%d_%H%M%S')}.sql"
        filepath = os.path.join(backup_dir, filename)
        cmd = [
            'mysqldump',
            f"--user={db['USER']}",
            f"--password={db['PASSWORD']}",
            f"--host={db['HOST']}",
            f"--port={db['PORT']}",
            db['NAME'],
        ]
        try:
            with open(filepath, 'w') as f:
                subprocess.run(cmd, stdout=f, check=True)
            result = {'success': True, 'filename': filename}
            messages.success(request, f'Backup created: {filename}')
        except Exception as e:
            result = {'success': False, 'error': str(e)}
            messages.error(request, f'Backup failed: {e}')
    # List existing backups
    backup_dir = os.path.join(conf.BASE_DIR, 'backups')
    backups = []
    if os.path.exists(backup_dir):
        backups = sorted(os.listdir(backup_dir), reverse=True)
    return render(request, 'inventory/backup.html', {'backups': backups, 'result': result})


# â”€â”€â”€ Application Setting â€” per-tab views â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€

def _save_settings_fields(request, fields):
    """Save only specific fields of SystemSettings from POST."""
    cfg = SystemSettings.get()
    for field in fields:
        val = request.POST.get(field)
        file_val = request.FILES.get(field)
        if file_val:
            setattr(cfg, field, file_val)
        elif val is not None:
            # Handle booleans (checkboxes)
            model_field = SystemSettings._meta.get_field(field)
            if hasattr(model_field, 'get_internal_type') and model_field.get_internal_type() == 'BooleanField':
                setattr(cfg, field, field in request.POST)
            else:
                setattr(cfg, field, val)
    cfg.save()


@manager_required
def settings_company(request):
    cfg = SystemSettings.get()
    if request.method == 'POST':
        _save_settings_fields(request, ['app_title', 'company_name', 'company_address',
                                         'company_email', 'company_phone', 'favicon', 'company_logo',
                                         'language', 'timezone', 'date_format', 'low_stock_default_threshold'])
        messages.success(request, 'Company info saved.')
        return redirect('settings_company')
    return render(request, 'inventory/settings_tabs/company.html', {'cfg': cfg})


@manager_required
def settings_currency(request):
    cfg = SystemSettings.get()
    if request.method == 'POST':
        _save_settings_fields(request, ['currency_symbol', 'currency_code'])
        messages.success(request, 'Currency settings saved.')
        return redirect('settings_currency')
    return render(request, 'inventory/settings_tabs/currency.html', {'cfg': cfg})


@manager_required
def settings_tax(request):
    cfg = SystemSettings.get()
    if request.method == 'POST':
        _save_settings_fields(request, ['tax_rate'])
        messages.success(request, 'Tax settings saved.')
        return redirect('settings_tax')
    return render(request, 'inventory/settings_tabs/tax.html', {'cfg': cfg})


@manager_required
def settings_theme(request):
    cfg = SystemSettings.get()
    if request.method == 'POST':
        _save_settings_fields(request, ['theme_color', 'sidebar_dark'])
        messages.success(request, 'Theme settings saved.')
        return redirect('settings_theme')
    return render(request, 'inventory/settings_tabs/theme.html', {'cfg': cfg})


@manager_required
def settings_email(request):
    cfg = SystemSettings.get()
    if request.method == 'POST':
        _save_settings_fields(request, ['smtp_host', 'smtp_port', 'smtp_user',
                                         'smtp_password', 'smtp_use_tls', 'email_from', 'email_notifications'])
        messages.success(request, 'Email settings saved.')
        return redirect('settings_email')
    return render(request, 'inventory/settings_tabs/email.html', {'cfg': cfg})


# â”€â”€â”€ User Activity Log â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€

@manager_required
def user_activity_log(request):
    logs = UserActivityLog.objects.select_related('user').all()[:200]
    return render(request, 'inventory/users/activity_log.html', {'logs': logs})


@login_required
def user_profile(request):
    profile, _ = UserProfile.objects.get_or_create(user=request.user)
    if request.method == 'POST':
        action = request.POST.get('action', 'profile')

        if action == 'profile':
            # Update User fields
            new_username = request.POST.get('username', '').strip()
            if new_username and new_username != request.user.username:
                if User.objects.filter(username=new_username).exclude(pk=request.user.pk).exists():
                    messages.error(request, 'That username is already taken.')
                    return redirect('user_profile')
                request.user.username = new_username
            request.user.first_name = request.POST.get('first_name', request.user.first_name)
            request.user.last_name = request.POST.get('last_name', request.user.last_name)
            request.user.email = request.POST.get('email', request.user.email)
            request.user.save()
            # Update profile fields
            profile.phone = request.POST.get('phone', profile.phone)
            profile.bio = request.POST.get('bio', profile.bio)
            if request.FILES.get('avatar'):
                profile.avatar = request.FILES['avatar']
            profile.save()
            messages.success(request, 'Profile updated successfully.')

        elif action == 'password':
            current_pw = request.POST.get('current_password', '')
            new_pw = request.POST.get('new_password', '')
            confirm_pw = request.POST.get('confirm_password', '')
            if not request.user.check_password(current_pw):
                messages.error(request, 'Current password is incorrect.')
                return redirect('user_profile')
            if len(new_pw) < 8:
                messages.error(request, 'New password must be at least 8 characters.')
                return redirect('user_profile')
            if new_pw != confirm_pw:
                messages.error(request, 'New passwords do not match.')
                return redirect('user_profile')
            request.user.set_password(new_pw)
            request.user.save()
            # Keep the user logged in after password change
            from django.contrib.auth import update_session_auth_hash
            update_session_auth_hash(request, request.user)
            messages.success(request, 'Password changed successfully.')

        return redirect('user_profile')
    return render(request, 'inventory/users/profile.html', {'profile': profile})


# ─── Global Search ────────────────────────────────────────────────────────────

@login_required
def global_search(request):
    q = request.GET.get('q', '').strip()
    if not q:
        return JsonResponse({'results': [], 'query': q})

    results = []

    # Products
    for p in Product.objects.filter(
        Q(name__icontains=q) | Q(sku__icontains=q)
    ).select_related('category')[:5]:
        results.append({
            'type': 'Product', 'icon': 'bi-box',
            'title': p.name, 'subtitle': f'SKU: {p.sku} | Stock: {p.stock_quantity}',
            'url': f'/products/{p.pk}/',
            'badge': 'danger' if p.is_low_stock else 'success',
            'badge_text': 'Low Stock' if p.is_low_stock else 'In Stock',
        })

    # Customers
    for c in Customer.objects.filter(
        Q(name__icontains=q) | Q(email__icontains=q) | Q(phone__icontains=q)
    )[:5]:
        results.append({
            'type': 'Customer', 'icon': 'bi-person',
            'title': c.name, 'subtitle': c.email or c.phone or '',
            'url': f'/customers/{c.pk}/edit/',
            'badge': 'primary', 'badge_text': 'Customer',
        })

    # Suppliers
    for s in Supplier.objects.filter(
        Q(name__icontains=q) | Q(email__icontains=q) | Q(contact_person__icontains=q)
    )[:5]:
        results.append({
            'type': 'Supplier', 'icon': 'bi-truck',
            'title': s.name, 'subtitle': s.contact_person or s.email or '',
            'url': f'/suppliers/{s.pk}/edit/',
            'badge': 'secondary', 'badge_text': 'Supplier',
        })

    # Sales
    for sale in Sale.objects.filter(
        Q(customer__name__icontains=q)
    ).select_related('customer')[:5]:
        results.append({
            'type': 'Sale', 'icon': 'bi-cart3',
            'title': str(sale), 'subtitle': f'{sale.customer or "Walk-in"} | {sale.sale_date}',
            'url': f'/sales/{sale.pk}/',
            'badge': 'success' if sale.status == 'COMPLETED' else 'warning',
            'badge_text': sale.get_status_display(),
        })

    # Purchase Orders
    for po in PurchaseOrder.objects.filter(
        Q(supplier__name__icontains=q)
    ).select_related('supplier')[:3]:
        results.append({
            'type': 'Purchase Order', 'icon': 'bi-file-earmark-text',
            'title': str(po), 'subtitle': f'{po.supplier} | {po.order_date}',
            'url': f'/purchase-orders/{po.pk}/',
            'badge': 'info', 'badge_text': po.get_status_display(),
        })

    # Leases (now Sale rows with sale_type='LEASE')
    for lease in Sale.objects.filter(
        sale_type='LEASE'
    ).filter(
        Q(customer__name__icontains=q) | Q(items__product__name__icontains=q)
    ).select_related('customer').prefetch_related('items__product').distinct()[:3]:
        first_product = lease.items.first()
        results.append({
            'type': 'Lease', 'icon': 'bi-calendar-check',
            'title': str(lease),
            'subtitle': f'{lease.customer} | {first_product.product.name if first_product else "—"}',
            'url': f'/leases/{lease.pk}/edit/',
            'badge': 'danger' if lease.lease_status == 'OVERDUE' else 'success',
            'badge_text': lease.lease_status or 'ACTIVE',
        })

    # Users (staff only)
    if request.user.is_staff:
        for u in User.objects.filter(
            Q(username__icontains=q) | Q(first_name__icontains=q) |
            Q(last_name__icontains=q) | Q(email__icontains=q)
        )[:3]:
            results.append({
                'type': 'User', 'icon': 'bi-person-gear',
                'title': u.get_full_name() or u.username,
                'subtitle': u.email or u.username,
                'url': f'/users/{u.pk}/edit/',
                'badge': 'primary' if u.is_staff else 'secondary',
                'badge_text': 'Staff' if u.is_staff else 'User',
            })

    return JsonResponse({'results': results[:15], 'query': q})


# â”€â”€â”€ Accounts â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€

from .models import Account, Voucher, VoucherEntry
from .forms import AccountForm, VoucherForm, VoucherEntryForm


@login_required
def account_list(request):
    accounts = Account.objects.select_related('parent').all()
    return render(request, 'inventory/accounts/chart.html', {'accounts': accounts})


@login_required
def account_create(request):
    form = AccountForm(request.POST or None)
    if form.is_valid():
        form.save()
        messages.success(request, 'Account created.')
        return redirect('account_list')
    return render(request, 'inventory/accounts/form.html', {'form': form, 'title': 'Add Account'})


@login_required
def account_edit(request, pk):
    account = get_object_or_404(Account, pk=pk)
    form = AccountForm(request.POST or None, instance=account)
    if form.is_valid():
        form.save()
        messages.success(request, 'Account updated.')
        return redirect('account_list')
    return render(request, 'inventory/accounts/form.html', {'form': form, 'title': 'Edit Account'})


@login_required
def account_delete(request, pk):
    account = get_object_or_404(Account, pk=pk)
    if request.method == 'POST':
        account.delete()
        messages.success(request, 'Account deleted.')
        return redirect('account_list')
    return render(request, 'inventory/accounts/confirm_delete.html', {'object': account})


def _voucher_list(request, voucher_type, template, list_url):
    vouchers = Voucher.objects.filter(voucher_type=voucher_type).select_related('created_by')
    return render(request, template, {'vouchers': vouchers, 'list_url': list_url})


def _voucher_create(request, voucher_type, template, list_url):
    form = VoucherForm(request.POST or None, initial={'voucher_type': voucher_type})
    if form.is_valid():
        v = form.save(commit=False)
        v.voucher_type = voucher_type
        v.created_by = request.user
        v.save()
        messages.success(request, f'{v.get_voucher_type_display()} created.')
        return redirect('voucher_detail', pk=v.pk)
    return render(request, template, {'form': form, 'title': f'New {dict(Voucher.TYPE_CHOICES)[voucher_type]}'})


@login_required
def debit_voucher_list(request):
    return _voucher_list(request, 'DEBIT', 'inventory/accounts/voucher_list.html', 'debit_voucher_list')


@login_required
def debit_voucher_create(request):
    return _voucher_create(request, 'DEBIT', 'inventory/accounts/voucher_form.html', 'debit_voucher_list')


@login_required
def credit_voucher_list(request):
    return _voucher_list(request, 'CREDIT', 'inventory/accounts/voucher_list.html', 'credit_voucher_list')


@login_required
def credit_voucher_create(request):
    return _voucher_create(request, 'CREDIT', 'inventory/accounts/voucher_form.html', 'credit_voucher_list')


@login_required
def contra_voucher_list(request):
    return _voucher_list(request, 'CONTRA', 'inventory/accounts/voucher_list.html', 'contra_voucher_list')


@login_required
def contra_voucher_create(request):
    return _voucher_create(request, 'CONTRA', 'inventory/accounts/voucher_form.html', 'contra_voucher_list')


@login_required
def journal_voucher_list(request):
    return _voucher_list(request, 'JOURNAL', 'inventory/accounts/voucher_list.html', 'journal_voucher_list')


@login_required
def journal_voucher_create(request):
    return _voucher_create(request, 'JOURNAL', 'inventory/accounts/voucher_form.html', 'journal_voucher_list')


@login_required
def voucher_detail(request, pk):
    voucher = get_object_or_404(Voucher, pk=pk)
    entry_form = VoucherEntryForm(request.POST or None)
    if request.method == 'POST' and entry_form.is_valid():
        entry = entry_form.save(commit=False)
        entry.voucher = voucher
        entry.save()
        messages.success(request, 'Entry added.')
        return redirect('voucher_detail', pk=pk)
    return render(request, 'inventory/accounts/voucher_detail.html', {
        'voucher': voucher, 'entry_form': entry_form,
    })


@login_required
def voucher_delete(request, pk):
    voucher = get_object_or_404(Voucher, pk=pk)
    vtype = voucher.voucher_type
    if request.method == 'POST':
        voucher.delete()
        messages.success(request, 'Voucher deleted.')
        url_map = {'DEBIT': 'debit_voucher_list', 'CREDIT': 'credit_voucher_list',
                   'CONTRA': 'contra_voucher_list', 'JOURNAL': 'journal_voucher_list'}
        return redirect(url_map.get(vtype, 'account_list'))
    return render(request, 'inventory/accounts/confirm_delete_voucher.html', {'object': voucher})


@login_required
def voucher_entry_delete(request, pk):
    entry = get_object_or_404(VoucherEntry, pk=pk)
    voucher_pk = entry.voucher.pk
    entry.delete()
    messages.success(request, 'Entry removed.')
    return redirect('voucher_detail', pk=voucher_pk)


# â”€â”€â”€ Voucher Approval â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€

@manager_required
def voucher_approval_list(request):
    vouchers = Voucher.objects.filter(status='PENDING').select_related('created_by')
    return render(request, 'inventory/accounts/approval_list.html', {'vouchers': vouchers})


@manager_required
def voucher_approve(request, pk):
    voucher = get_object_or_404(Voucher, pk=pk)
    if request.method == 'POST':
        action = request.POST.get('action')
        if action == 'approve':
            voucher.status = 'APPROVED'
            voucher.approved_by = request.user
            voucher.approved_at = timezone.now()
            voucher.save()
            UserActivityLog.objects.create(user=request.user, action=f'Approved voucher {voucher.voucher_number}', ip_address=request.META.get('REMOTE_ADDR'))
            messages.success(request, f'{voucher} approved.')
        elif action == 'reject':
            voucher.status = 'REJECTED'
            voucher.save()
            UserActivityLog.objects.create(user=request.user, action=f'Rejected voucher {voucher.voucher_number}', ip_address=request.META.get('REMOTE_ADDR'))
            messages.warning(request, f'{voucher} rejected.')
    return redirect('voucher_approval_list')


@login_required
def voucher_submit(request, pk):
    """Submit a draft voucher for approval."""
    voucher = get_object_or_404(Voucher, pk=pk, created_by=request.user)
    if request.method == 'POST':
        voucher.status = 'PENDING'
        voucher.save()
        messages.success(request, 'Voucher submitted for approval.')
    return redirect('voucher_detail', pk=pk)


# â”€â”€â”€ Account Reports â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€

@login_required
def account_report(request):
    accounts = Account.objects.prefetch_related('voucher_entries').all()
    return render(request, 'inventory/accounts/report.html', {'accounts': accounts})


# ─── Forgot Password ──────────────────────────────────────────────────────────

import secrets
from django.core.cache import cache


def forgot_password(request):
    """Step 1: user enters their email address."""
    if request.method == 'POST':
        email = request.POST.get('email', '').strip().lower()
        # Always show the same success message to prevent email enumeration
        success_msg = 'If that email is registered, a reset link has been sent.'
        try:
            user = User.objects.get(email__iexact=email, is_active=True)
        except User.DoesNotExist:
            messages.success(request, success_msg)
            return redirect('forgot_password')

        # Generate a secure token and cache it for 30 minutes
        token = secrets.token_urlsafe(32)
        cache.set(f'pwd_reset_{token}', user.pk, timeout=1800)

        # Build reset link
        reset_url = request.build_absolute_uri(f'/reset-password/{token}/')

        # Send email via the app's SMTP settings
        from .email_utils import send_notification
        from .models import SystemSettings
        cfg = SystemSettings.get()
        body = (
            f'Hi {user.get_full_name() or user.username},\n\n'
            f'You requested a password reset for your account.\n\n'
            f'Click the link below to set a new password (valid for 30 minutes):\n\n'
            f'{reset_url}\n\n'
            f'If you did not request this, you can safely ignore this email.\n\n'
            f'— {cfg.app_title} Team'
        )
        send_notification('Password Reset Request', body, [user.email], cfg)
        messages.success(request, success_msg)
        return redirect('forgot_password')

    return render(request, 'inventory/auth/forgot_password.html')


def reset_password(request, token):
    """Step 2: user sets a new password using the token from the email."""
    user_pk = cache.get(f'pwd_reset_{token}')
    if not user_pk:
        messages.error(request, 'This reset link is invalid or has expired. Please request a new one.')
        return redirect('forgot_password')

    try:
        user = User.objects.get(pk=user_pk, is_active=True)
    except User.DoesNotExist:
        messages.error(request, 'User not found.')
        return redirect('forgot_password')

    if request.method == 'POST':
        new_pw = request.POST.get('new_password', '')
        confirm_pw = request.POST.get('confirm_password', '')
        if len(new_pw) < 8:
            messages.error(request, 'Password must be at least 8 characters.')
            return render(request, 'inventory/auth/reset_password.html', {'token': token})
        if new_pw != confirm_pw:
            messages.error(request, 'Passwords do not match.')
            return render(request, 'inventory/auth/reset_password.html', {'token': token})
        user.set_password(new_pw)
        user.save()
        # Invalidate the token immediately after use
        cache.delete(f'pwd_reset_{token}')
        messages.success(request, 'Password reset successfully. You can now log in.')
        return redirect('login')

    return render(request, 'inventory/auth/reset_password.html', {'token': token})


# ─── Export Views ─────────────────────────────────────────────────────────────

from .export_utils import (
    export_sales_pdf, export_sales_excel,
    export_customers_pdf, export_customers_excel,
    export_returns_pdf, export_returns_excel,
    export_products_pdf, export_products_excel,
    export_inventory_pdf, export_inventory_excel,
    export_purchases_pdf, export_purchases_excel,
    export_stock_movement_pdf, export_stock_movement_excel,
)


def _export_meta(request):
    """Return (cfg, prepared_by_str, approved_by_str) for the current user."""
    cfg = SystemSettings.get()
    user = request.user
    prepared_by = user.get_full_name() or user.username
    # Approved by = any manager in the system (first active manager)
    from django.contrib.auth.models import Group
    mgr_group = Group.objects.filter(name=ROLE_MANAGER).first()
    approved_by = '—'
    if mgr_group:
        mgr = mgr_group.user_set.filter(is_active=True).first()
        if mgr:
            approved_by = mgr.get_full_name() or mgr.username
    return cfg, prepared_by, approved_by


@login_required
def export_sales(request, fmt):
    role = get_user_role(request.user)
    if role == ROLE_SALES:
        sales = Sale.objects.filter(created_by=request.user).select_related(
            'customer', 'store', 'created_by', 'approved_by').prefetch_related('items')
    else:
        sales = Sale.objects.select_related(
            'customer', 'store', 'created_by', 'approved_by').prefetch_related('items').all()
    status = request.GET.get('status', '').upper()
    if status in ('PENDING', 'COMPLETED', 'CANCELLED', 'PENDING_APPROVAL'):
        sales = sales.filter(status=status)
    cfg, prepared_by, approved_by = _export_meta(request)
    if fmt == 'pdf':
        return export_sales_pdf(sales, cfg, prepared_by, approved_by)
    return export_sales_excel(sales, cfg, prepared_by, approved_by)


@login_required
def export_customers(request, fmt):
    customers = Customer.objects.all()
    cfg, prepared_by, approved_by = _export_meta(request)
    if fmt == 'pdf':
        return export_customers_pdf(customers, cfg, prepared_by, approved_by)
    return export_customers_excel(customers, cfg, prepared_by, approved_by)


@login_required
def export_returns(request, fmt):
    returns = Return.objects.select_related('customer', 'supplier', 'sale', 'created_by').all()
    cfg, prepared_by, approved_by = _export_meta(request)
    if fmt == 'pdf':
        return export_returns_pdf(returns, cfg, prepared_by, approved_by)
    return export_returns_excel(returns, cfg, prepared_by, approved_by)


@login_required
def export_products(request, fmt):
    products = Product.objects.select_related('category', 'supplier').all()
    cfg, prepared_by, approved_by = _export_meta(request)
    if fmt == 'pdf':
        return export_products_pdf(products, cfg, prepared_by, approved_by)
    return export_products_excel(products, cfg, prepared_by, approved_by)


@login_required
def export_report_sales(request, fmt):
    role = get_user_role(request.user)
    my_sales_only = request.GET.get('my_sales') == '1' or role == ROLE_SALES
    sales = Sale.objects.select_related(
        'customer', 'store', 'created_by', 'approved_by').prefetch_related('items')
    if my_sales_only:
        sales = sales.filter(created_by=request.user)
    sales = sales.all()
    cfg, prepared_by, approved_by = _export_meta(request)
    if fmt == 'pdf':
        return export_sales_pdf(sales, cfg, prepared_by, approved_by)
    return export_sales_excel(sales, cfg, prepared_by, approved_by)


@login_required
def export_inventory_report(request, fmt):
    products = Product.objects.select_related('category', 'supplier').all()
    cfg, prepared_by, approved_by = _export_meta(request)
    if fmt == 'pdf':
        return export_inventory_pdf(products, cfg, prepared_by, approved_by)
    return export_inventory_excel(products, cfg, prepared_by, approved_by)


@login_required
def export_purchases_report(request, fmt):
    orders = PurchaseOrder.objects.select_related(
        'supplier', 'store').prefetch_related('items').all()
    cfg, prepared_by, approved_by = _export_meta(request)
    if fmt == 'pdf':
        return export_purchases_pdf(orders, cfg, prepared_by, approved_by)
    return export_purchases_excel(orders, cfg, prepared_by, approved_by)


@login_required
def export_stock_movement_report(request, fmt):
    days = int(request.GET.get('days', 30))
    since = timezone.now() - timedelta(days=days)
    transactions = InventoryTransaction.objects.filter(
        created_at__gte=since
    ).select_related('product', 'created_by')
    cfg, prepared_by, approved_by = _export_meta(request)
    if fmt == 'pdf':
        return export_stock_movement_pdf(transactions, days, cfg, prepared_by, approved_by)
    return export_stock_movement_excel(transactions, days, cfg, prepared_by, approved_by)


# ─── Alert Dismiss (session-based) ───────────────────────────────────────────

# Valid alert keys and the count field they track.
# The banner is suppressed as long as the live count == the dismissed count.
ALERT_KEYS = {
    'sales_approvals': 'pending_sale_approvals',
    'low_stock':       'low_stock_count',
    'pending_pos':     'pending_pos',
    'pending_vouchers':'pending_vouchers',
}

@login_required
def dismiss_alert(request, key):
    """
    POST  /alerts/dismiss/<key>/
    Stores the current count for <key> in the session so the banner is hidden
    until the count changes (e.g. a new pending sale arrives).
    Returns JSON so the template can hide the element without a page reload.
    """
    if request.method != 'POST':
        return JsonResponse({'ok': False}, status=405)
    if key not in ALERT_KEYS:
        return JsonResponse({'ok': False, 'error': 'unknown key'}, status=400)

    count = int(request.POST.get('count', 0))
    request.session[f'alert_dismissed_{key}'] = count
    return JsonResponse({'ok': True})

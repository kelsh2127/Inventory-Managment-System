from django.urls import path
from . import views

urlpatterns = [
    # Auth
    path('', views.dashboard, name='dashboard'),
    path('register/', views.register_view, name='register'),
    path('login/', views.login_view, name='login'),
    path('logout/', views.logout_view, name='logout'),
    path('forgot-password/', views.forgot_password, name='forgot_password'),
    path('reset-password/<str:token>/', views.reset_password, name='reset_password'),

    # Role dashboards
    path('manager/dashboard/', views.manager_dashboard, name='manager_dashboard'),
    path('sales/dashboard/', views.sales_dashboard, name='sales_dashboard'),
    path('access-denied/', views.access_denied, name='access_denied'),

    # Products
    path('products/', views.product_list, name='product_list'),
    path('products/add/', views.product_create, name='product_create'),
    path('products/<int:pk>/', views.product_detail, name='product_detail'),
    path('products/<int:pk>/price/', views.product_price_api, name='product_price_api'),
    path('products/<int:pk>/edit/', views.product_update, name='product_update'),
    path('products/<int:pk>/delete/', views.product_delete, name='product_delete'),
    path('products/<int:pk>/adjust/', views.product_adjust, name='product_adjust'),

    # Categories
    path('categories/', views.category_list, name='category_list'),
    path('categories/add/', views.category_create, name='category_create'),
    path('categories/<int:pk>/edit/', views.category_update, name='category_update'),
    path('categories/<int:pk>/delete/', views.category_delete, name='category_delete'),

    # Suppliers
    path('suppliers/', views.supplier_list, name='supplier_list'),
    path('suppliers/add/', views.supplier_create, name='supplier_create'),
    path('suppliers/<int:pk>/edit/', views.supplier_update, name='supplier_update'),
    path('suppliers/<int:pk>/delete/', views.supplier_delete, name='supplier_delete'),

    # Transactions
    path('transactions/', views.transaction_list, name='transaction_list'),
    path('transactions/add/', views.transaction_create, name='transaction_create'),

    # Stores
    path('stores/', views.store_list, name='store_list'),
    path('stores/add/', views.store_create, name='store_create'),
    path('stores/<int:pk>/edit/', views.store_edit, name='store_edit'),
    path('stores/<int:pk>/delete/', views.store_delete, name='store_delete'),

    # Customers
    path('customers/', views.customer_list, name='customer_list'),
    path('customers/add/', views.customer_create, name='customer_create'),
    path('customers/<int:pk>/', views.customer_detail, name='customer_detail'),
    path('customers/<int:pk>/edit/', views.customer_edit, name='customer_edit'),
    path('customers/<int:pk>/delete/', views.customer_delete, name='customer_delete'),

    # Purchase Orders
    path('purchase-orders/', views.po_list, name='po_list'),
    path('purchase-orders/add/', views.po_create, name='po_create'),
    path('purchase-orders/<int:pk>/', views.po_detail, name='po_detail'),
    path('purchase-orders/<int:pk>/edit/', views.po_edit, name='po_edit'),
    path('purchase-orders/<int:pk>/delete/', views.po_delete, name='po_delete'),
    path('purchase-orders/item/<int:pk>/delete/', views.po_item_delete, name='po_item_delete'),

    # Receiving — now handled directly on the PO detail page
    path('purchase-orders/<int:pk>/receive/', views.po_receive, name='po_receive'),

    # Sales
    path('sales/', views.sale_list, name='sale_list'),
    path('sales/add/', views.sale_create, name='sale_create'),
    path('sales/approvals/', views.sale_approval_list, name='sale_approval_list'),
    path('sales/<int:pk>/', views.sale_detail, name='sale_detail'),
    path('sales/<int:pk>/delete/', views.sale_delete, name='sale_delete'),
    path('sales/<int:pk>/approve/', views.sale_approve, name='sale_approve'),
    path('sales/<int:pk>/reject/', views.sale_reject, name='sale_reject'),

    # Returns
    path('returns/', views.return_list, name='return_list'),
    path('returns/add/', views.return_create, name='return_create'),
    path('returns/<int:pk>/', views.return_detail, name='return_detail'),
    path('returns/<int:pk>/delete/', views.return_delete, name='return_delete'),

    # Leases
    path('leases/', views.lease_list, name='lease_list'),
    path('leases/add/', views.lease_create, name='lease_create'),
    path('leases/<int:pk>/edit/', views.lease_edit, name='lease_edit'),
    path('leases/<int:pk>/delete/', views.lease_delete, name='lease_delete'),

    # Messages
    path('messages/', views.message_inbox, name='message_inbox'),
    path('messages/unread-count/', views.unread_count_api, name='unread_count_api'),
    path('messages/sent/', views.message_sent, name='message_sent'),
    path('messages/compose/', views.message_compose, name='message_compose'),
    path('messages/<int:pk>/', views.message_read, name='message_read'),
    path('messages/<int:pk>/delete/', views.message_delete, name='message_delete'),

    # Reports
    path('reports/inventory/', views.report_inventory, name='report_inventory'),
    path('reports/stock-movement/', views.report_stock_movement, name='report_stock_movement'),
    path('reports/sales/', views.report_sales, name='report_sales'),
    path('reports/purchases/', views.report_purchases, name='report_purchases'),

    # Exports
    path('sales/export/<str:fmt>/', views.export_sales, name='export_sales'),
    path('customers/export/<str:fmt>/', views.export_customers, name='export_customers'),
    path('returns/export/<str:fmt>/', views.export_returns, name='export_returns'),
    path('products/export/<str:fmt>/', views.export_products, name='export_products'),
    path('reports/sales/export/<str:fmt>/', views.export_report_sales, name='export_report_sales'),
    path('reports/inventory/export/<str:fmt>/', views.export_inventory_report, name='export_inventory_report'),
    path('reports/purchases/export/<str:fmt>/', views.export_purchases_report, name='export_purchases_report'),
    path('reports/stock-movement/export/<str:fmt>/', views.export_stock_movement_report, name='export_stock_movement_report'),

    # Users
    path('users/', views.user_list, name='user_list'),
    path('users/add/', views.add_user, name='add_user'),
    path('users/<int:pk>/edit/', views.user_edit, name='user_edit'),
    path('users/<int:pk>/delete/', views.user_delete, name='user_delete'),

    # Roles / Permissions
    path('roles/', views.role_list, name='role_list'),
    path('roles/add/', views.role_create, name='role_create'),
    path('roles/<int:pk>/edit/', views.role_edit, name='role_edit'),
    path('roles/<int:pk>/delete/', views.role_delete, name='role_delete'),

    # Settings & Backup
    path('settings/', views.system_settings, name='system_settings'),
    path('settings/company/', views.settings_company, name='settings_company'),
    path('settings/currency/', views.settings_currency, name='settings_currency'),
    path('settings/tax/', views.settings_tax, name='settings_tax'),
    path('settings/theme/', views.settings_theme, name='settings_theme'),
    path('settings/email/', views.settings_email, name='settings_email'),
    path('settings/toggle-staff/<int:pk>/', views.toggle_staff, name='toggle_staff'),
    path('backup/', views.backup_view, name='backup'),

    # User activity log
    path('users/activity/', views.user_activity_log, name='user_activity_log'),
    path('users/profile/', views.user_profile, name='user_profile'),
    path('search/', views.global_search, name='global_search'),
    path('alerts/dismiss/<str:key>/', views.dismiss_alert, name='dismiss_alert'),

    # Accounts — Chart of Accounts
    path('accounts/', views.account_list, name='account_list'),
    path('accounts/add/', views.account_create, name='account_create'),
    path('accounts/<int:pk>/edit/', views.account_edit, name='account_edit'),
    path('accounts/<int:pk>/delete/', views.account_delete, name='account_delete'),

    # Vouchers
    path('accounts/debit/', views.debit_voucher_list, name='debit_voucher_list'),
    path('accounts/debit/add/', views.debit_voucher_create, name='debit_voucher_create'),
    path('accounts/credit/', views.credit_voucher_list, name='credit_voucher_list'),
    path('accounts/credit/add/', views.credit_voucher_create, name='credit_voucher_create'),
    path('accounts/contra/', views.contra_voucher_list, name='contra_voucher_list'),
    path('accounts/contra/add/', views.contra_voucher_create, name='contra_voucher_create'),
    path('accounts/journal/', views.journal_voucher_list, name='journal_voucher_list'),
    path('accounts/journal/add/', views.journal_voucher_create, name='journal_voucher_create'),
    path('accounts/voucher/<int:pk>/', views.voucher_detail, name='voucher_detail'),
    path('accounts/voucher/<int:pk>/delete/', views.voucher_delete, name='voucher_delete'),
    path('accounts/voucher/<int:pk>/submit/', views.voucher_submit, name='voucher_submit'),
    path('accounts/voucher/entry/<int:pk>/delete/', views.voucher_entry_delete, name='voucher_entry_delete'),

    # Voucher Approval
    path('accounts/approval/', views.voucher_approval_list, name='voucher_approval_list'),
    path('accounts/approval/<int:pk>/', views.voucher_approve, name='voucher_approve'),

    # Account Reports
    path('accounts/reports/', views.account_report, name='account_report'),
]

"""
email_utils.py — Outgoing email notifications for the Inventory Management System.

All emails are sent using the SMTP credentials stored in SystemSettings,
not the static Django settings.py values. This allows the admin to update
email configuration from the UI without restarting the server.

The middleware (middleware.py) also syncs these settings to Django's email
backend on every request, so Django's built-in send_mail() works too.

Available notification functions:
  send_notification()           — Generic: send any subject/body to any address
  notify_low_stock()            — Alert manager when products fall below threshold
  notify_sale_pending_approval()— Alert manager that a large sale needs sign-off
  notify_sale_approved()        — Tell sales officer their sale was approved
  notify_sale_rejected()        — Tell sales officer their sale was rejected
  notify_new_message()          — Tell a user they have a new internal message
"""

from django.core.mail import get_connection, EmailMessage
import logging

logger = logging.getLogger(__name__)


def get_email_connection(cfg):
    """
    Build a live SMTP connection using credentials from SystemSettings.
    Returns a Django email backend connection object.
    """
    return get_connection(
        backend='django.core.mail.backends.smtp.EmailBackend',
        host=cfg.smtp_host,
        port=cfg.smtp_port,
        username=cfg.smtp_user,
        password=cfg.smtp_password,
        use_tls=cfg.smtp_use_tls,
        fail_silently=False,
    )


def send_notification(subject, body, recipient_emails, cfg=None):
    """
    Send a plain-text email notification.

    Returns True on success, False if:
      - email_notifications is disabled in settings
      - SMTP host or user is not configured
      - recipient_emails list is empty
      - An SMTP error occurs (logged, not raised)

    The subject is automatically prefixed with [app_title] so recipients
    can filter emails by application name.
    """
    # Load settings if not provided
    if cfg is None:
        from .models import SystemSettings
        cfg = SystemSettings.get()

    # Respect the master email on/off switch
    if not cfg.email_notifications:
        return False

    # Require at minimum a host and username to attempt sending
    if not cfg.smtp_host or not cfg.smtp_user:
        logger.warning('Email not configured — SMTP host/user missing.')
        return False

    if not recipient_emails:
        return False

    # Use email_from if set, otherwise fall back to the SMTP username
    from_email = cfg.email_from or cfg.smtp_user

    try:
        connection = get_email_connection(cfg)
        email = EmailMessage(
            subject=f'[{cfg.app_title}] {subject}',
            body=body,
            from_email=from_email,
            to=recipient_emails if isinstance(recipient_emails, list) else [recipient_emails],
            connection=connection,
        )
        email.send()
        return True
    except Exception as e:
        # Log the error but never crash the calling view
        logger.error(f'Email send failed: {e}')
        return False


# ─── Domain-specific notification helpers ────────────────────────────────────

def notify_low_stock(products, cfg=None):
    """
    Send a low-stock alert to the company email address.
    Lists each product with its current quantity and minimum threshold.
    Only fires if email_notifications is enabled and company_email is set.
    """
    if cfg is None:
        from .models import SystemSettings
        cfg = SystemSettings.get()

    if not cfg.email_notifications or not cfg.company_email:
        return False

    # Build a bullet-point list of affected products
    lines = [f'- {p.name} (SKU: {p.sku}): {p.stock_quantity} left (min: {p.low_stock_threshold})' for p in products]
    body = (
        f'Low Stock Alert — {len(products)} product(s) need restocking:\n\n'
        + '\n'.join(lines)
        + f'\n\nLog in to review: http://127.0.0.1:8000/products/?low_stock=1'
    )
    return send_notification('Low Stock Alert', body, [cfg.company_email], cfg)


def notify_sale_pending_approval(sale, cfg=None):
    """
    Notify the manager (via company_email) that a high-value sale
    has been submitted and is waiting for their approval.
    """
    if cfg is None:
        from .models import SystemSettings
        cfg = SystemSettings.get()

    if not cfg.email_notifications or not cfg.company_email:
        return False

    body = (
        f'A sale requires your approval:\n\n'
        f'Sale: {sale}\n'
        f'Created by: {sale.created_by}\n'
        f'Total: {cfg.currency_symbol}{sale.total:,.2f}\n'
        f'Date: {sale.sale_date}\n\n'
        f'Review it here: http://127.0.0.1:8000/sales/approvals/'
    )
    return send_notification(f'Sale Approval Required — {sale}', body, [cfg.company_email], cfg)


def notify_sale_approved(sale, cfg=None):
    """
    Notify the sales officer who created the sale that it has been approved
    and stock has been deducted.
    """
    if cfg is None:
        from .models import SystemSettings
        cfg = SystemSettings.get()

    if not cfg.email_notifications:
        return False

    # Only send if the officer has an email address on their account
    officer_email = sale.created_by.email if sale.created_by else None
    if not officer_email:
        return False

    body = (
        f'Your sale has been approved:\n\n'
        f'Sale: {sale}\n'
        f'Total: {cfg.currency_symbol}{sale.total:,.2f}\n'
        f'Approved by: {sale.approved_by}\n\n'
        f'View it here: http://127.0.0.1:8000/sales/{sale.pk}/'
    )
    return send_notification(f'Sale Approved — {sale}', body, [officer_email], cfg)


def notify_sale_rejected(sale, reason, cfg=None):
    """
    Notify the sales officer that their sale was rejected by the manager,
    including the reason provided.
    """
    if cfg is None:
        from .models import SystemSettings
        cfg = SystemSettings.get()

    if not cfg.email_notifications:
        return False

    officer_email = sale.created_by.email if sale.created_by else None
    if not officer_email:
        return False

    body = (
        f'Your sale has been rejected:\n\n'
        f'Sale: {sale}\n'
        f'Total: {cfg.currency_symbol}{sale.total:,.2f}\n'
        f'Reason: {reason or "No reason provided"}\n\n'
        f'Contact your manager for more information.'
    )
    return send_notification(f'Sale Rejected — {sale}', body, [officer_email], cfg)


def notify_new_message(msg, cfg=None):
    """
    Notify a user by email that they have received a new internal message.
    The email includes the subject and body so they can read it without logging in.
    """
    if cfg is None:
        from .models import SystemSettings
        cfg = SystemSettings.get()

    if not cfg.email_notifications:
        return False

    # Only send if the recipient has an email address
    recipient_email = msg.recipient.email if msg.recipient else None
    if not recipient_email:
        return False

    body = (
        f'You have a new message from {msg.sender}:\n\n'
        f'Subject: {msg.subject}\n\n'
        f'{msg.body}\n\n'
        f'Log in to reply: http://127.0.0.1:8000/messages/{msg.pk}/'
    )
    return send_notification(f'New Message: {msg.subject}', body, [recipient_email], cfg)

"""
context_processors.py — Injects shared data into every template context.

Django calls each registered context processor on every request and merges
the returned dict into the template context. This means every template
automatically has access to:

  cfg          : SystemSettings singleton (currency, company name, etc.)
  u            : Current URL name (used for active sidebar highlighting)
  app_language : Language code from settings (e.g. 'en', 'ar')
  is_rtl       : True if the active language is right-to-left (Arabic)
  user_profile : UserProfile for the logged-in user (avatar, phone, bio)
  unread_count : Number of unread messages (drives the topbar badge)
  user_role    : 'Manager' or 'Sales Officer' (drives sidebar and permissions)

Registered in settings.py under TEMPLATES → OPTIONS → context_processors.
"""

from .models import SystemSettings, UserProfile
from .mixins import get_user_role


def app_settings(request):
    """
    Build and return the shared template context for every page.
    Safe to call even for unauthenticated requests (login page, etc.).
    """
    # Always inject system settings so templates can use cfg.currency_symbol etc.
    ctx = {'cfg': SystemSettings.get()}

    # Resolve the current URL name so sidebar links can highlight themselves.
    # e.g. {% if u == 'sale_list' %}active{% endif %}
    try:
        ctx['u'] = request.resolver_match.url_name or ''
    except Exception:
        ctx['u'] = ''  # Fallback for requests with no URL match (e.g. 404)

    # Language and RTL flag — used by base.html to set <html dir="rtl">
    cfg_obj = ctx['cfg']
    ctx['app_language'] = cfg_obj.language
    ctx['is_rtl']      = cfg_obj.language == 'ar'
    ctx['is_amharic']  = cfg_obj.language == 'am'

    # Authenticated-only context — skip for anonymous users
    if request.user.is_authenticated:
        # Ensure a UserProfile exists for this user (created on first login)
        profile, _ = UserProfile.objects.get_or_create(user=request.user)
        ctx['user_profile'] = profile

        # Count unread messages — shown as a badge on the envelope icon
        from .models import Message as Msg
        ctx['unread_count'] = Msg.objects.filter(recipient=request.user, is_read=False).count()

        # Role string used in templates to show/hide role-specific UI
        ctx['user_role'] = get_user_role(request.user)

    return ctx

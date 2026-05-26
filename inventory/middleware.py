"""
middleware.py — AppLanguageMiddleware

Runs on every HTTP request to apply per-request configuration from SystemSettings:

  1. Language activation
     Reads cfg.language (e.g. 'en', 'ar') and activates the matching Django
     locale so translated strings render in the correct language.

  2. Timezone activation
     Reads cfg.timezone (e.g. 'Africa/Addis_Ababa') and activates it so all
     datetime values display in the configured local time.
     Tries zoneinfo (Python 3.9+) first, falls back to pytz if available.
     Deactivated in process_response() to avoid leaking between requests.

  3. SMTP settings sync
     Reads SMTP credentials from SystemSettings and writes them into Django's
     live settings so send_mail() and the email backend use the database values
     without requiring a server restart.
     Falls back to the console backend when no SMTP host is configured
     (useful during development — emails print to the terminal instead).

Registered in settings.py under MIDDLEWARE.
"""

from django.utils import translation, timezone as dj_timezone
from django.utils.deprecation import MiddlewareMixin

# Map our simplified language codes to Django's full locale identifiers
LANG_MAP = {
    'en': 'en-us',
    'ar': 'ar',
    'am': 'en-us',  # Amharic — no Django locale; use English layout with Ethiopic font
}

# Languages that require right-to-left text direction
RTL_LANGS = {'ar'}


class AppLanguageMiddleware(MiddlewareMixin):
    """
    Applies language, timezone, and SMTP settings from the database
    on every incoming request.

    Inherits from MiddlewareMixin for compatibility with both old-style
    and new-style Django middleware.
    """

    def process_request(self, request):
        """
        Called before the view processes the request.
        Activates language, timezone, and email backend settings.
        All errors are silently caught — middleware must never crash a request.
        """
        try:
            from .models import SystemSettings
            from django.conf import settings as django_settings
            cfg = SystemSettings.get()

            # ── 1. Activate language ──────────────────────────────────────────
            # Convert our short code (e.g. 'en') to Django's locale code (e.g. 'en-us')
            lang_code = LANG_MAP.get(cfg.language, 'en-us')
            translation.activate(lang_code)
            request.LANGUAGE_CODE = lang_code  # Make it available to views/templates

            # ── 2. Activate timezone ──────────────────────────────────────────
            if cfg.timezone:
                try:
                    # zoneinfo is built into Python 3.9+ (preferred)
                    import zoneinfo
                    tz = zoneinfo.ZoneInfo(cfg.timezone)
                    dj_timezone.activate(tz)
                except Exception:
                    try:
                        # Fall back to pytz for older Python versions
                        import pytz
                        tz = pytz.timezone(cfg.timezone)
                        dj_timezone.activate(tz)
                    except Exception:
                        # If timezone is invalid, deactivate (use UTC)
                        dj_timezone.deactivate()

            # ── 3. Sync SMTP settings to Django's live email backend ──────────
            if cfg.smtp_host:
                # Use the real SMTP backend when a host is configured
                django_settings.EMAIL_BACKEND      = 'django.core.mail.backends.smtp.EmailBackend'
                django_settings.EMAIL_HOST         = cfg.smtp_host
                django_settings.EMAIL_PORT         = cfg.smtp_port
                django_settings.EMAIL_HOST_USER    = cfg.smtp_user
                django_settings.EMAIL_HOST_PASSWORD = cfg.smtp_password
                django_settings.EMAIL_USE_TLS      = cfg.smtp_use_tls
                # Use email_from if set, otherwise fall back to the SMTP username
                django_settings.DEFAULT_FROM_EMAIL = cfg.email_from or cfg.smtp_user
            else:
                # No SMTP host → print emails to the console (development mode)
                django_settings.EMAIL_BACKEND = 'django.core.mail.backends.console.EmailBackend'

        except Exception:
            pass  # Never let middleware errors break a page load

    def process_response(self, request, response):
        """
        Called after the view returns a response.
        Deactivates the timezone so it doesn't leak into the next request
        on the same thread (important in multi-threaded servers).
        """
        dj_timezone.deactivate()
        return response

"""
mixins.py — Role-Based Access Control (RBAC) for the Inventory Management System.

The system has exactly two roles:
  - Manager      : Full access — approvals, reports, settings, user management
  - Sales Officer: Restricted access — sales, customers, returns, products (read-only)

Role is determined by Django Group membership:
  - Superusers and staff without a group default to Manager
  - Users in the 'Manager' group → Manager
  - Users in the 'Sales Officer' group → Sales Officer

Usage:
  Function-based views  : @manager_required  or  @role_required('Manager', 'Sales Officer')
  Class-based views     : inherit ManagerRequiredMixin  or  RoleRequiredMixin
"""

from django.contrib.auth.mixins import LoginRequiredMixin
from django.shortcuts import redirect
from django.contrib import messages
from functools import wraps

# Role name constants — use these everywhere instead of raw strings
ROLE_MANAGER = 'Manager'
ROLE_SALES   = 'Sales Officer'


# ─── Role Detection ───────────────────────────────────────────────────────────

def get_user_role(user):
    """
    Return the primary role name for a user, or None if unauthenticated.

    Priority order:
      1. Unauthenticated → None
      2. Superuser       → Manager (always)
      3. In 'Manager' group → Manager
      4. In 'Sales Officer' group → Sales Officer
      5. is_staff (no group) → Manager (fallback for admin-created staff)
      6. Otherwise → None
    """
    if not user or not user.is_authenticated:
        return None
    if user.is_superuser:
        return ROLE_MANAGER
    groups = list(user.groups.values_list('name', flat=True))
    if ROLE_MANAGER in groups:
        return ROLE_MANAGER
    if ROLE_SALES in groups:
        return ROLE_SALES
    # Staff without an explicit group defaults to Manager
    if user.is_staff:
        return ROLE_MANAGER
    return None


def is_manager(user):
    """Convenience check — True if the user is a Manager."""
    return get_user_role(user) == ROLE_MANAGER


def is_sales_officer(user):
    """Convenience check — True if the user is a Sales Officer."""
    return get_user_role(user) == ROLE_SALES


# ─── Class-Based View Mixins ──────────────────────────────────────────────────

class RoleRequiredMixin(LoginRequiredMixin):
    """
    Base CBV mixin for role-based access control.
    Subclass and set allowed_roles to restrict access.

    Example:
        class MyView(ManagerRequiredMixin, View):
            ...
    """
    allowed_roles = []  # Override in subclass

    def dispatch(self, request, *args, **kwargs):
        # Redirect unauthenticated users to the login page
        if not request.user.is_authenticated:
            return self.handle_no_permission()
        # Redirect users whose role is not in the allowed list
        role = get_user_role(request.user)
        if role not in self.allowed_roles:
            return redirect('access_denied')
        return super().dispatch(request, *args, **kwargs)


class ManagerRequiredMixin(RoleRequiredMixin):
    """Restricts a CBV to Manager role only."""
    allowed_roles = [ROLE_MANAGER]


class SalesRequiredMixin(RoleRequiredMixin):
    """Restricts a CBV to Sales Officer role only."""
    allowed_roles = [ROLE_SALES]


class AnyRoleMixin(RoleRequiredMixin):
    """Allows any authenticated user who has been assigned a role."""
    allowed_roles = [ROLE_MANAGER, ROLE_SALES]


# ─── Function-Based View Decorators ──────────────────────────────────────────

def role_required(*roles):
    """
    Decorator for function-based views. Accepts one or more role names.

    Usage:
        @role_required('Manager')
        @role_required('Manager', 'Sales Officer')
    """
    def decorator(view_func):
        @wraps(view_func)
        def wrapper(request, *args, **kwargs):
            if not request.user.is_authenticated:
                return redirect('login')
            role = get_user_role(request.user)
            if role not in roles:
                return redirect('access_denied')
            return view_func(request, *args, **kwargs)
        return wrapper
    return decorator


def manager_required(view_func):
    """
    Shortcut decorator — restricts a view to Manager role only.

    Usage:
        @manager_required
        def my_view(request): ...
    """
    @wraps(view_func)
    def wrapper(request, *args, **kwargs):
        if not request.user.is_authenticated:
            return redirect('login')
        if not is_manager(request.user):
            return redirect('access_denied')
        return view_func(request, *args, **kwargs)
    return wrapper


def sales_or_manager_required(view_func):
    """
    Shortcut decorator — allows both Sales Officers and Managers.
    Used for views that both roles need but unauthenticated users must not access.
    """
    @wraps(view_func)
    def wrapper(request, *args, **kwargs):
        if not request.user.is_authenticated:
            return redirect('login')
        role = get_user_role(request.user)
        if role not in (ROLE_MANAGER, ROLE_SALES):
            return redirect('access_denied')
        return view_func(request, *args, **kwargs)
    return wrapper

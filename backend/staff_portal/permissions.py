import hashlib
from functools import wraps

from django.core.cache import cache
from django.http import HttpResponseForbidden
from django.shortcuts import redirect, render
from rest_framework.authentication import SessionAuthentication, TokenAuthentication
from rest_framework.permissions import BasePermission, IsAuthenticated

from .models import StaffProfile

from accounts.services.auth_security import (
    check_login_security_state,
    clear_login_security_state,
    record_login_failure,
)

STAFF_LOGIN_MAX_FAILS = 5
STAFF_LOGIN_WINDOW_SEC = 900


def is_staff_login_locked(request, identifier: str = "") -> bool:
    return bool(check_login_security_state("staff", request, identifier)["locked"])


def record_staff_login_failure(request, identifier: str = "") -> int:
    return int(record_login_failure("staff", request, identifier)["failure_count"])


def clear_staff_login_failures(request, identifier: str = "") -> None:
    clear_login_security_state("staff", request, identifier)


def get_active_staff_profile(user) -> StaffProfile | None:
    if not user or not getattr(user, "is_authenticated", False) or not getattr(user, "is_active", False):
        return None
    if getattr(user, "is_superuser", False) or getattr(user, "is_staff", False):
        return None
    try:
        profile = user.staff_profile
    except StaffProfile.DoesNotExist:
        return None
    if not profile.is_active:
        return None
    return profile


def staff_required(*required_perms: str):
    """
    Server-side gate for Staff Portal session views.
    Enforces authenticated active StaffProfile + optional module permission flags.
    """
    def decorator(view_func):
        @wraps(view_func)
        def _wrapped(request, *args, **kwargs):
            if not request.user.is_authenticated:
                return redirect(f"/staff/login/?next={request.path}")

            profile = get_active_staff_profile(request.user)
            if profile is None:
                return HttpResponseForbidden(
                    render(
                        request,
                        "staff_portal/forbidden.html",
                        {"message": "Staff account required or account has been deactivated."},
                    ).content
                )

            if required_perms and not profile.has_any_perm(*required_perms):
                return HttpResponseForbidden(
                    render(
                        request,
                        "staff_portal/forbidden.html",
                        {"message": "You do not have permission to access this module."},
                    ).content
                )

            request.staff_profile = profile
            return view_func(request, *args, **kwargs)

        return _wrapped
    return decorator


class IsActiveStaffMember(BasePermission):
    message = "Active staff account credentials are required."

    def has_permission(self, request, view):
        profile = get_active_staff_profile(request.user)
        if profile is None:
            return False
        request.staff_profile = profile
        return True


def staff_api_permissions(*required_perms: str):
    """Build DRF permission class list checking active StaffProfile and required permission flags."""
    class StaffModulePermission(BasePermission):
        message = "You do not have permission for this staff action."

        def has_permission(self, request, view):
            profile = get_active_staff_profile(request.user)
            if profile is None:
                return False
            request.staff_profile = profile
            if not required_perms:
                return True
            return profile.has_any_perm(*required_perms)

    return [IsAuthenticated, IsActiveStaffMember, StaffModulePermission]


STAFF_API_AUTH_CLASSES = [TokenAuthentication, SessionAuthentication]

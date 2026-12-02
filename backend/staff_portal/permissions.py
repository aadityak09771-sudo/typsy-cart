import hashlib
from functools import wraps

from django.core.cache import cache
from django.http import HttpResponseForbidden
from django.shortcuts import redirect, render
from rest_framework.authentication import SessionAuthentication, TokenAuthentication
from rest_framework.permissions import BasePermission, IsAuthenticated

from .models import StaffProfile

STAFF_LOGIN_MAX_FAILS = 5
STAFF_LOGIN_WINDOW_SEC = 900


def get_client_ip(request) -> str:
    xff = request.META.get("HTTP_X_FORWARDED_FOR", "")
    if xff:
        return xff.split(",")[0].strip()
    return (request.META.get("REMOTE_ADDR") or "unknown").strip()


def _ip_hash(request) -> str:
    return hashlib.sha256(get_client_ip(request).encode("utf-8")).hexdigest()[:12]


def is_staff_login_locked(request) -> bool:
    return bool(cache.get(f"tc_staff_lock_{_ip_hash(request)}"))


def record_staff_login_failure(request) -> int:
    key = f"tc_staff_fail_{_ip_hash(request)}"
    cache.add(key, 0, STAFF_LOGIN_WINDOW_SEC)
    try:
        fails = cache.incr(key)
    except ValueError:
        cache.set(key, 1, STAFF_LOGIN_WINDOW_SEC)
        fails = 1
    if fails >= STAFF_LOGIN_MAX_FAILS:
        cache.set(f"tc_staff_lock_{_ip_hash(request)}", True, STAFF_LOGIN_WINDOW_SEC)
    return fails


def clear_staff_login_failures(request) -> None:
    tag = _ip_hash(request)
    cache.delete(f"tc_staff_fail_{tag}")
    cache.delete(f"tc_staff_lock_{tag}")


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

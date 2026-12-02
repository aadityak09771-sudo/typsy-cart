import hashlib
from functools import wraps

from django.core.cache import cache
from django.http import HttpResponseForbidden
from django.shortcuts import redirect, render
from rest_framework.authentication import SessionAuthentication, TokenAuthentication
from rest_framework.permissions import BasePermission, IsAuthenticated

from .models import VendorProfile

VENDOR_LOGIN_MAX_FAILS = 5
VENDOR_LOGIN_WINDOW_SEC = 900


def get_client_ip(request) -> str:
    xff = request.META.get("HTTP_X_FORWARDED_FOR", "")
    if xff:
        return xff.split(",")[0].strip()
    return (request.META.get("REMOTE_ADDR") or "unknown").strip()


def _ip_hash(request) -> str:
    return hashlib.sha256(get_client_ip(request).encode("utf-8")).hexdigest()[:12]


def is_vendor_login_locked(request) -> bool:
    return bool(cache.get(f"tc_vendor_lock_{_ip_hash(request)}"))


def record_vendor_login_failure(request) -> int:
    key = f"tc_vendor_fail_{_ip_hash(request)}"
    cache.add(key, 0, VENDOR_LOGIN_WINDOW_SEC)
    try:
        fails = cache.incr(key)
    except ValueError:
        cache.set(key, 1, VENDOR_LOGIN_WINDOW_SEC)
        fails = 1
    if fails >= VENDOR_LOGIN_MAX_FAILS:
        cache.set(f"tc_vendor_lock_{_ip_hash(request)}", True, VENDOR_LOGIN_WINDOW_SEC)
    return fails


def clear_vendor_login_failures(request) -> None:
    tag = _ip_hash(request)
    cache.delete(f"tc_vendor_fail_{tag}")
    cache.delete(f"tc_vendor_lock_{tag}")


def get_active_vendor_profile(user) -> VendorProfile | None:
    if not user or not getattr(user, "is_authenticated", False) or not getattr(user, "is_active", False):
        return None
    if getattr(user, "is_superuser", False) or getattr(user, "is_staff", False):
        return None
    try:
        profile = user.vendor_profile
    except VendorProfile.DoesNotExist:
        return None
    if not profile.is_account_active:
        return None
    return profile


def vendor_required(view_func):
    """
    Server-side gate for Vendor Portal session views.
    Enforces authenticated active VendorProfile linked to an active Shop.
    """
    @wraps(view_func)
    def _wrapped(request, *args, **kwargs):
        if not request.user.is_authenticated:
            return redirect(f"/vendor/login/?next={request.path}")

        vendor = get_active_vendor_profile(request.user)
        if vendor is None:
            return HttpResponseForbidden(
                render(
                    request,
                    "vendors/forbidden.html",
                    {"message": "Active Vendor account is required. Your vendor or shop account may be suspended or deactivated."},
                ).content
            )

        request.vendor_profile = vendor
        return view_func(request, *args, **kwargs)

    return _wrapped


class IsActiveVendorMember(BasePermission):
    message = "Active vendor account credentials are required."

    def has_permission(self, request, view):
        vendor = get_active_vendor_profile(request.user)
        if vendor is None:
            return False
        request.vendor_profile = vendor
        return True


VENDOR_API_AUTH_CLASSES = [TokenAuthentication, SessionAuthentication]
VENDOR_API_PERMISSIONS = [IsAuthenticated, IsActiveVendorMember]

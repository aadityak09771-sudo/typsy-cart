import hashlib
from functools import wraps

from django.core.cache import cache
from django.http import HttpResponseForbidden
from django.shortcuts import redirect, render
from rest_framework.authentication import SessionAuthentication, TokenAuthentication
from rest_framework.permissions import BasePermission, IsAuthenticated

from .models import VendorProfile

from accounts.services.auth_security import (
    check_login_security_state,
    clear_login_security_state,
    record_login_failure,
)

VENDOR_LOGIN_MAX_FAILS = 5
VENDOR_LOGIN_WINDOW_SEC = 900


def is_vendor_login_locked(request, identifier: str = "") -> bool:
    return bool(check_login_security_state("vendor", request, identifier)["locked"])


def record_vendor_login_failure(request, identifier: str = "") -> int:
    return int(record_login_failure("vendor", request, identifier)["failure_count"])


def clear_vendor_login_failures(request, identifier: str = "") -> None:
    clear_login_security_state("vendor", request, identifier)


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

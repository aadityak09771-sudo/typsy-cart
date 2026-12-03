from django.conf import settings
from django.shortcuts import redirect
from django.utils.http import urlencode


class AdminMFAMiddleware:
    """
    Enforce MFA on /admin/ for Admin accounts with AdminMFASettings enabled
    (or globally when ADMIN_MFA_REQUIRED_BY_DEFAULT=True).
    Preserves backward compatibility for un-enrolled legacy superusers while
    allowing immediate self-enrollment & recovery at /admin/mfa/setup/.
    """

    EXEMPT_PREFIXES = (
        "/admin/login/",
        "/admin/logout/",
        "/admin/mfa/",
        "/admin/jsi18n/",
        "/admin/password_reset/",
    )

    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        path = request.path or "/"
        if path.startswith("/admin/") and not any(path.startswith(p) for p in self.EXEMPT_PREFIXES):
            user = getattr(request, "user", None)
            if user and user.is_authenticated and user.is_staff:
                from accounts.models import AdminMFASettings

                mfa_cfg = AdminMFASettings.objects.filter(user=user).first()
                mfa_required = bool(
                    (mfa_cfg and mfa_cfg.is_enabled)
                    or getattr(settings, "ADMIN_MFA_REQUIRED_BY_DEFAULT", False)
                )
                if mfa_required:
                    verified_uid = request.session.get("admin_mfa_verified_uid")
                    if verified_uid != user.pk:
                        if not mfa_cfg or not mfa_cfg.totp_secret:
                            return redirect(f"/admin/mfa/setup/?{urlencode({'next': path})}")
                        return redirect(f"/admin/mfa/verify/?{urlencode({'next': path})}")

        return self.get_response(request)

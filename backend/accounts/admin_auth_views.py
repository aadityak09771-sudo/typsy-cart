from django.conf import settings
from django.contrib import admin, messages
from django.contrib.auth import authenticate, login, logout
from django.contrib.auth.forms import AuthenticationForm
from django.shortcuts import redirect, render
from django.utils import timezone
from django.utils.http import url_has_allowed_host_and_scheme
from django.views.decorators.cache import never_cache
from django.views.decorators.csrf import csrf_protect

from accounts.models import AdminMFASettings
from accounts.services.auth_security import (
    check_login_security_state,
    clear_login_security_state,
    issue_login_captcha,
    record_login_failure,
    verify_login_captcha,
)
from accounts.services.mfa_service import (
    build_otpauth_uri,
    generate_backup_codes,
    generate_base32_secret,
    verify_and_consume_backup_code,
    verify_totp_code,
)
from accounts.services.otp_service import request_otp, verify_otp_submission


@never_cache
@csrf_protect
def admin_login_gateway_view(request):
    """
    Backward-compatible Django Admin login supporting Username OR Email + Password + MFA.
    Adds account+IP rate limiting (5 fails -> 15m escalating cooldown) and CAPTCHA
    after suspicious repeated failures while preserving standard ModelBackend / AutoAdminBackend.
    """
    redirect_to = request.POST.get("next") or request.GET.get("next") or "/admin/"
    if not url_has_allowed_host_and_scheme(
        url=redirect_to,
        allowed_hosts={request.get_host()},
        require_https=request.is_secure(),
    ):
        redirect_to = "/admin/"

    if request.user.is_authenticated and request.user.is_staff:
        mfa_cfg = AdminMFASettings.objects.filter(user=request.user).first()
        if (mfa_cfg and mfa_cfg.is_enabled) or getattr(settings, "ADMIN_MFA_REQUIRED_BY_DEFAULT", False):
            if request.session.get("admin_mfa_verified_uid") != request.user.pk:
                return redirect(f"/admin/mfa/verify/?next={redirect_to}")
        return redirect(redirect_to)

    submitted_identifier = str(request.POST.get("username") or "").strip()
    sec = check_login_security_state("admin", request, submitted_identifier)
    captcha_challenge = None
    extra_errors = []
    status_code = 200

    if request.method == "POST":
        if sec["locked"]:
            minutes = max(1, (sec["cooldown_seconds"] + 59) // 60)
            extra_errors.append(
                f"Too many failed administrator login attempts. Please wait {minutes} minute(s) before trying again."
            )
            form = AuthenticationForm(request)
            return render(
                request,
                "admin/login.html",
                {
                    **admin.site.each_context(request),
                    "form": form,
                    "title": "Log in",
                    "app_path": request.get_full_path(),
                    "next": redirect_to,
                    "username": request.user.get_username(),
                    "captcha_challenge": issue_login_captcha("admin", request),
                    "security_errors": extra_errors,
                },
                status=429,
            )

        if sec["requires_captcha"]:
            ok_cap, cap_err = verify_login_captcha(
                "admin",
                request,
                request.POST.get("captcha_token", ""),
                request.POST.get("captcha_answer", ""),
            )
            if not ok_cap:
                fail_state = record_login_failure("admin", request, submitted_identifier)
                extra_errors.append(cap_err)
                form = AuthenticationForm(request, data=request.POST)
                return render(
                    request,
                    "admin/login.html",
                    {
                        **admin.site.each_context(request),
                        "form": form,
                        "title": "Log in",
                        "app_path": request.get_full_path(),
                        "next": redirect_to,
                        "username": request.user.get_username(),
                        "captcha_challenge": issue_login_captcha("admin", request),
                        "security_errors": extra_errors,
                    },
                    status=429 if fail_state["locked"] else 400,
                )

        password = request.POST.get("password") or ""
        user = authenticate(request=request, username=submitted_identifier, password=password)
        if user is not None and user.is_active and user.is_staff:
            clear_login_security_state("admin", request, submitted_identifier)
            login(request, user, backend=getattr(user, "backend", "accounts.backends.AutoAdminBackend"))
            request.session.pop("admin_mfa_verified_uid", None)

            mfa_cfg = AdminMFASettings.objects.filter(user=user).first()
            require_mfa = bool(
                (mfa_cfg and mfa_cfg.is_enabled)
                or getattr(settings, "ADMIN_MFA_REQUIRED_BY_DEFAULT", False)
            )
            if require_mfa:
                if not mfa_cfg or not mfa_cfg.totp_secret:
                    return redirect(f"/admin/mfa/setup/?next={redirect_to}")
                return redirect(f"/admin/mfa/verify/?next={redirect_to}")
            return redirect(redirect_to)

        fail_state = record_login_failure("admin", request, submitted_identifier)
        if fail_state["locked"]:
            minutes = max(1, (fail_state["cooldown_seconds"] + 59) // 60)
            extra_errors.append(
                f"Too many failed administrator login attempts. Cooldown active for {minutes} minute(s)."
            )
            status_code = 429
        else:
            extra_errors.append(
                "Please enter the correct username or email address and password for a staff account."
            )
        if fail_state["requires_captcha"]:
            captcha_challenge = issue_login_captcha("admin", request)
        form = AuthenticationForm(request, data=request.POST)
    else:
        form = AuthenticationForm(request)
        if sec["requires_captcha"]:
            captcha_challenge = issue_login_captcha("admin", request)

    return render(
        request,
        "admin/login.html",
        {
            **admin.site.each_context(request),
            "form": form,
            "title": "Log in",
            "app_path": request.get_full_path(),
            "next": redirect_to,
            "username": request.user.get_username(),
            "captcha_challenge": captcha_challenge,
            "security_errors": extra_errors,
        },
        status=status_code,
    )


@never_cache
@csrf_protect
def admin_mfa_verify_view(request):
    """
    Second-factor verification for Admin sessions with MFA enabled.
    Supports 6-digit TOTP authenticator code, Resend Email OTP, or single-use recovery backup code.
    """
    if not request.user.is_authenticated or not request.user.is_staff:
        return redirect("admin:login")

    next_url = request.POST.get("next") or request.GET.get("next") or "/admin/"
    if not url_has_allowed_host_and_scheme(
        url=next_url,
        allowed_hosts={request.get_host()},
        require_https=request.is_secure(),
    ):
        next_url = "/admin/"

    mfa_cfg, _ = AdminMFASettings.objects.get_or_create(user=request.user)
    if not mfa_cfg.is_enabled and not getattr(settings, "ADMIN_MFA_REQUIRED_BY_DEFAULT", False):
        request.session["admin_mfa_verified_uid"] = request.user.pk
        return redirect(next_url)

    if not mfa_cfg.totp_secret:
        return redirect(f"/admin/mfa/setup/?next={next_url}")

    sec = check_login_security_state("admin_mfa", request, request.user.username)
    error_message = ""
    info_message = ""

    if request.method == "POST":
        action = str(request.POST.get("action") or "verify_code").strip()
        if sec["locked"]:
            minutes = max(1, (sec["cooldown_seconds"] + 59) // 60)
            error_message = f"Too many invalid MFA attempts. Please wait {minutes} minute(s)."
            return render(
                request,
                "admin/mfa_verify.html",
                {
                    **admin.site.each_context(request),
                    "next": next_url,
                    "error_message": error_message,
                    "has_email": bool(request.user.email),
                },
                status=429,
            )

        if action == "send_email_otp":
            if not request.user.email:
                error_message = "No email address is configured on this administrator account."
            else:
                ok, msg, _ = request_otp(request.user.email, "admin_mfa", request=request)
                if ok:
                    info_message = f"A 6-digit verification code was sent to {request.user.email}."
                else:
                    error_message = msg
        else:
            code = str(request.POST.get("mfa_code") or "").strip()
            verified = False

            if verify_totp_code(mfa_cfg.totp_secret, code):
                verified = True
            elif verify_and_consume_backup_code(mfa_cfg, code):
                verified = True
                info_message = "Verified with single-use recovery code."
            elif request.user.email and code.isdigit() and len(code) == 6:
                ok_otp, _, _ = verify_otp_submission(request.user.email, code, "admin_mfa")
                if ok_otp:
                    verified = True

            if verified:
                clear_login_security_state("admin_mfa", request, request.user.username)
                mfa_cfg.last_verified_at = timezone.now()
                mfa_cfg.save(update_fields=["last_verified_at", "updated_at"])
                request.session.cycle_key()
                request.session["admin_mfa_verified_uid"] = request.user.pk
                messages.success(request, "Admin MFA verified successfully.")
                return redirect(next_url)

            fail_state = record_login_failure("admin_mfa", request, request.user.username)
            if fail_state["locked"]:
                minutes = max(1, (fail_state["cooldown_seconds"] + 59) // 60)
                error_message = f"Too many failed MFA attempts. Please wait {minutes} minute(s)."
            else:
                error_message = "Invalid MFA code, Email OTP, or recovery code."

    return render(
        request,
        "admin/mfa_verify.html",
        {
            **admin.site.each_context(request),
            "next": next_url,
            "error_message": error_message,
            "info_message": info_message,
            "has_email": bool(request.user.email),
            "remaining_backup_codes": len(mfa_cfg.backup_codes_hashes or []),
        },
        status=400 if error_message and request.method == "POST" else 200,
    )


@never_cache
@csrf_protect
def admin_mfa_setup_view(request):
    """
    Self-service Admin MFA enrollment & recovery code management.
    Allows existing superusers to enroll TOTP + generate 8 hashed single-use recovery codes.
    """
    if not request.user.is_authenticated or not request.user.is_staff:
        return redirect("admin:login")

    next_url = request.POST.get("next") or request.GET.get("next") or "/admin/"
    if not url_has_allowed_host_and_scheme(
        url=next_url,
        allowed_hosts={request.get_host()},
        require_https=request.is_secure(),
    ):
        next_url = "/admin/"

    mfa_cfg, _ = AdminMFASettings.objects.get_or_create(user=request.user)
    if mfa_cfg.is_enabled and mfa_cfg.totp_secret and request.session.get("admin_mfa_verified_uid") != request.user.pk:
        return redirect(f"/admin/mfa/verify/?next=/admin/mfa/setup/")

    if not mfa_cfg.totp_secret:
        mfa_cfg.totp_secret = generate_base32_secret()
        mfa_cfg.save(update_fields=["totp_secret", "updated_at"])

    generated_codes = []
    error_message = ""
    success_message = ""

    if request.method == "POST":
        action = str(request.POST.get("action") or "enable").strip()
        if action == "enable":
            totp_code = str(request.POST.get("totp_code") or "").strip()
            if not verify_totp_code(mfa_cfg.totp_secret, totp_code):
                error_message = "Please enter the valid 6-digit code from your Authenticator app to confirm setup."
            else:
                raw_codes, hashed_codes = generate_backup_codes(8)
                generated_codes = raw_codes
                mfa_cfg.is_enabled = True
                mfa_cfg.backup_codes_hashes = hashed_codes
                mfa_cfg.enrolled_at = mfa_cfg.enrolled_at or timezone.now()
                mfa_cfg.last_verified_at = timezone.now()
                mfa_cfg.save(
                    update_fields=[
                        "is_enabled",
                        "backup_codes_hashes",
                        "enrolled_at",
                        "last_verified_at",
                        "updated_at",
                    ]
                )
                request.session["admin_mfa_verified_uid"] = request.user.pk
                success_message = "Admin MFA enabled. Save the single-use recovery codes below in a safe place."
        elif action == "regenerate_codes":
            raw_codes, hashed_codes = generate_backup_codes(8)
            generated_codes = raw_codes
            mfa_cfg.backup_codes_hashes = hashed_codes
            mfa_cfg.save(update_fields=["backup_codes_hashes", "updated_at"])
            success_message = "Generated 8 fresh single-use recovery backup codes."
        elif action == "disable":
            password = request.POST.get("current_password") or ""
            if not request.user.check_password(password):
                error_message = "Current administrator password is required to disable MFA."
            else:
                mfa_cfg.is_enabled = False
                mfa_cfg.backup_codes_hashes = []
                mfa_cfg.save(update_fields=["is_enabled", "backup_codes_hashes", "updated_at"])
                request.session.pop("admin_mfa_verified_uid", None)
                success_message = "Admin MFA disabled."

    otpauth_uri = build_otpauth_uri(request.user, mfa_cfg.totp_secret)
    return render(
        request,
        "admin/mfa_setup.html",
        {
            **admin.site.each_context(request),
            "next": next_url,
            "mfa_cfg": mfa_cfg,
            "otpauth_uri": otpauth_uri,
            "generated_codes": generated_codes,
            "error_message": error_message,
            "success_message": success_message,
        },
        status=400 if error_message and request.method == "POST" else 200,
    )

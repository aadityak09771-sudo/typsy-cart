import hashlib
import logging
import re
import secrets
from django.contrib.auth import get_user_model, logout as auth_logout
from django.core import signing
from django.core.cache import cache
from django.core.exceptions import ValidationError
from django.core.files.storage import default_storage
from django.core.validators import validate_email
from django.db import transaction
from django.utils import timezone

from accounts.models import (
    AccountDeletionRequest,
    CustomerAddress,
    EmailOTP,
    PushDevice,
    WishlistItem,
)
from accounts.services.email_service import send_account_deletion_confirmation_email
from accounts.services.otp_service import (
    get_client_ip,
    is_play_reviewer_email,
    normalize_email,
    request_otp,
    verify_otp_submission,
)
from accounts.services.portal_auth import revoke_user_sessions_and_tokens
from orders.models import (
    Cart,
    Order,
    OrderBuildingPhotoUpload,
    PortalNotification,
    RazorpayPaymentIntent,
)

logger = logging.getLogger(__name__)
User = get_user_model()

DELETION_TOKEN_SALT = "tipsycart.account_deletion.v1"
DELETION_TOKEN_MAX_AGE = 900  # 15 minutes
TERMINAL_ORDER_STATUSES = ("Delivered", "Cancelled", "Delivery Failed")
ACTIVE_DELIVERY_STATUSES = ("Assigned", "Accepted", "Picked Up", "Out for Delivery")


def normalize_mobile_number(raw_phone: str) -> tuple[bool, str, str]:
    """Normalize a 10-digit Indian mobile number (stripping optional +91 / leading 0)."""
    digits = re.sub(r"\D", "", str(raw_phone or ""))
    if len(digits) == 12 and digits.startswith("91"):
        digits = digits[2:]
    elif len(digits) == 11 and digits.startswith("0"):
        digits = digits[1:]

    if len(digits) != 10 or not digits.isdigit():
        return False, "", "Please enter a valid 10-digit registered mobile number."
    return True, digits, ""


def hash_email_identifier(email: str) -> str:
    return hashlib.sha256(normalize_email(email).encode("utf-8")).hexdigest()


def _user_stored_phones(user) -> set[str]:
    phones: set[str] = set()
    for raw in CustomerAddress.objects.filter(user=user).values_list("phone", flat=True):
        ok, norm, _ = normalize_mobile_number(raw)
        if ok:
            phones.add(norm)
    for raw in Order.objects.filter(user=user).values_list("phone", flat=True):
        ok, norm, _ = normalize_mobile_number(raw)
        if ok:
            phones.add(norm)
    return phones


def _find_eligible_customer(email: str, phone_10: str) -> tuple[User | None, str, int]:
    """
    Validate customer eligibility, registered phone ownership (when phones exist on file),
    and ensure no privileged/operational or mid-delivery order prevents deletion.
    """
    user = User.objects.filter(email__iexact=email).order_by("is_staff", "id").first()
    if not user or not user.is_active:
        return (
            None,
            "No active customer account matches this email and mobile number. Check your details or email support@tipsycart.in.",
            400,
        )

    if (
        user.is_staff
        or user.is_superuser
        or hasattr(user, "delivery_profile")
        or hasattr(user, "staff_profile")
        or hasattr(user, "vendor_profile")
    ):
        return (
            None,
            "Staff, partner, vendor, and administrator accounts cannot be self-deleted here. Please contact support@tipsycart.in.",
            403,
        )

    if is_play_reviewer_email(email):
        return (
            None,
            "This dedicated demo review account cannot be self-deleted while review access is active. Contact support@tipsycart.in.",
            403,
        )

    known_phones = _user_stored_phones(user)
    if known_phones and phone_10 not in known_phones:
        return (
            None,
            "The email address and mobile number do not match our account records. Contact support@tipsycart.in if you need assistance.",
            400,
        )

    has_in_flight = Order.objects.filter(user=user).exclude(
        status__in=TERMINAL_ORDER_STATUSES
    ).exists() or Order.objects.filter(
        user=user,
        delivery_assignment__status__in=ACTIVE_DELIVERY_STATUSES,
    ).exists()
    if has_in_flight:
        return (
            None,
            "Your account currently has an active order in progress. Please cancel eligible orders or wait until delivery completes before deleting your account, or contact support@tipsycart.in.",
            409,
        )

    return user, "", 200


def _delete_storage_path_safely(path_name: str):
    if not path_name:
        return
    try:
        if default_storage.exists(path_name):
            default_storage.delete(path_name)
    except Exception as exc:
        logger.warning("Could not delete customer media file %s: %s", path_name, exc)


def initiate_account_deletion_request(
    email_input: str,
    phone_input: str,
    *,
    reason: str = "",
    acknowledged: bool = False,
    request=None,
) -> tuple[bool, str, dict, int]:
    """
    Validate email + mobile number + acknowledgement, check customer eligibility,
    send verification OTP via Resend, and record a pending deletion request.
    """
    email = normalize_email(email_input)
    if not email:
        return False, "Please enter your registered email address.", {}, 400
    try:
        validate_email(email)
    except ValidationError:
        return False, "Please enter a valid email address.", {}, 400

    ok_phone, phone_10, phone_err = normalize_mobile_number(phone_input)
    if not ok_phone:
        return False, phone_err, {}, 400

    if not acknowledged:
        return False, "Please confirm that you understand account deletion is permanent.", {}, 400

    ip_addr = get_client_ip(request)
    if ip_addr:
        rl_key = f"del_req_ip:{ip_addr}"
        hits = int(cache.get(rl_key, 0) or 0)
        if hits >= 15:
            return False, "Too many deletion requests from your network. Please wait before trying again.", {}, 429
        cache.set(rl_key, hits + 1, 3600)

    user, err_msg, err_code = _find_eligible_customer(email, phone_10)
    if user is None:
        return False, err_msg, {}, err_code

    otp_ok, otp_msg, otp_extra = request_otp(email, "account_deletion", request=request)
    if not otp_ok:
        err_status = 429 if ("cooldown_remaining" in otp_extra or "Too many" in otp_msg) else 400
        return False, otp_msg, otp_extra, err_status

    clean_reason = " ".join(str(reason or "").split())[:120]
    ref_code = f"DEL-{secrets.token_hex(5).upper()}"
    del_req = AccountDeletionRequest.objects.create(
        reference_code=ref_code,
        email_sha256=hash_email_identifier(email),
        phone_last4=phone_10[-4:],
        reason=clean_reason,
        status="pending_verification",
        ip_address=ip_addr,
    )
    deletion_token = signing.dumps(
        {
            "ref": del_req.reference_code,
            "email_sha256": del_req.email_sha256,
            "phone_last4": del_req.phone_last4,
        },
        salt=DELETION_TOKEN_SALT,
    )
    return (
        True,
        f"Verification OTP sent to {email}. Enter the 6-digit code to permanently delete your account.",
        {
            "reference_code": del_req.reference_code,
            "status": del_req.status,
            "deletion_token": deletion_token,
            "email": email,
            "cooldown": otp_extra.get("cooldown", 60),
            "expires_in": otp_extra.get("expires_in", 300),
        },
        200,
    )


def verify_and_execute_account_deletion(
    email_input: str,
    phone_input: str,
    otp_input: str,
    deletion_token: str = "",
    *,
    request=None,
) -> tuple[bool, str, dict, int]:
    """
    Verify OTP ownership and transactionally delete personal customer data while
    preserving and anonymizing legally required financial/order records.
    """
    email = normalize_email(email_input)
    if not email:
        return False, "Registered email address is required.", {}, 400

    ok_phone, phone_10, phone_err = normalize_mobile_number(phone_input)
    if not ok_phone:
        return False, phone_err, {}, 400

    if not deletion_token:
        return False, "Missing deletion verification session. Please submit your deletion request first.", {}, 400

    email_hash = hash_email_identifier(email)
    ref_code = ""
    try:
        tok_data = signing.loads(
            deletion_token,
            salt=DELETION_TOKEN_SALT,
            max_age=DELETION_TOKEN_MAX_AGE,
        )
        if tok_data.get("email_sha256") != email_hash or tok_data.get("phone_last4") != phone_10[-4:]:
            return False, "Deletion session does not match the entered email or mobile number. Please start again.", {}, 400
        ref_code = str(tok_data.get("ref") or "")
    except signing.SignatureExpired:
        return False, "Your account deletion session has expired. Please submit a new request.", {}, 400
    except signing.BadSignature:
        return False, "Invalid account deletion verification token.", {}, 400

    user, err_msg, err_code = _find_eligible_customer(email, phone_10)
    if user is None:
        return False, err_msg, {}, err_code

    verified, otp_msg, otp_extra = verify_otp_submission(email, otp_input, "account_deletion", request=request)
    if not verified:
        err_status = 429 if "retry_after" in otp_extra else 400
        return False, otp_msg, otp_extra, err_status

    now = timezone.now()
    request_user_id = getattr(getattr(request, "user", None), "id", None)

    with transaction.atomic():
        locked_user = User.objects.select_for_update().get(pk=user.pk)
        user_email_snapshot = locked_user.email or email

        # 1. Delete personal uploaded staging/building photos safely
        staged_qs = OrderBuildingPhotoUpload.objects.filter(user=locked_user)
        staged_paths = list(staged_qs.values_list("file_path", flat=True))
        for path_name in staged_paths:
            _delete_storage_path_safely(path_name)
        staged_deleted, _ = staged_qs.delete()

        # 2. Anonymize retained Order financial/tax records while stripping PII
        user_orders = list(Order.objects.select_for_update().filter(user=locked_user))
        orders_anonymized = 0
        for order in user_orders:
            if order.building_photo:
                _delete_storage_path_safely(order.building_photo.name)
            order.user = None
            order.delivery_address_ref = None
            order.full_name = "Deleted Customer"
            order.phone = "0000000000"
            order.address_label = ""
            order.house_flat_number = ""
            order.floor_number = ""
            order.building_street = ""
            order.area_locality = ""
            order.delivery_instructions = ""
            order.address = "[Deleted / Anonymized]"
            order.delivery_latitude = None
            order.delivery_longitude = None
            order.building_photo = None
            order.building_photo_deleted_at = now
            order.save(
                update_fields=[
                    "user",
                    "delivery_address_ref",
                    "full_name",
                    "phone",
                    "address_label",
                    "house_flat_number",
                    "floor_number",
                    "building_street",
                    "area_locality",
                    "delivery_instructions",
                    "address",
                    "delivery_latitude",
                    "delivery_longitude",
                    "building_photo",
                    "building_photo_deleted_at",
                ]
            )
            orders_anonymized += 1

        # 3. Anonymize Razorpay payment intents while preserving gateway financial records
        rp_qs = RazorpayPaymentIntent.objects.select_for_update().filter(user=locked_user)
        intents_anonymized = 0
        for intent in rp_qs:
            intent.user = None
            intent.delivery_payload = {"anonymized": True, "full_name": "Deleted Customer"}
            intent.save(update_fields=["user", "delivery_payload", "updated_at"])
            intents_anonymized += 1

        # 4. Delete personal customer data immediately
        addresses_deleted, _ = CustomerAddress.objects.filter(user=locked_user).delete()
        wishlist_deleted, _ = WishlistItem.objects.filter(user=locked_user).delete()
        devices_deleted, _ = PushDevice.objects.filter(user=locked_user).delete()
        carts_deleted, _ = Cart.objects.filter(user=locked_user).delete()
        notifs_deleted, _ = PortalNotification.objects.filter(recipient=locked_user).delete()
        EmailOTP.objects.filter(email__iexact=user_email_snapshot).delete()

        revoke_user_sessions_and_tokens(locked_user)

        summary = {
            "addresses_deleted": addresses_deleted,
            "wishlist_items_deleted": wishlist_deleted,
            "push_devices_deleted": devices_deleted,
            "carts_deleted": carts_deleted,
            "notifications_deleted": notifs_deleted,
            "staged_photos_deleted": staged_deleted,
            "orders_anonymized": orders_anonymized,
            "payment_intents_anonymized": intents_anonymized,
        }

        locked_user.delete()

        del_req = (
            AccountDeletionRequest.objects.filter(
                reference_code=ref_code,
                email_sha256=email_hash,
            ).first()
            if ref_code
            else AccountDeletionRequest.objects.filter(
                email_sha256=email_hash,
                status="pending_verification",
            ).order_by("-requested_at").first()
        )
        if del_req is None:
            del_req = AccountDeletionRequest.objects.create(
                reference_code=ref_code or f"DEL-{secrets.token_hex(5).upper()}",
                email_sha256=email_hash,
                phone_last4=phone_10[-4:],
                status="completed",
                summary=summary,
                ip_address=get_client_ip(request),
                verified_at=now,
                completed_at=now,
            )
        else:
            del_req.status = "completed"
            del_req.verified_at = now
            del_req.completed_at = now
            del_req.summary = summary
            del_req.save(update_fields=["status", "verified_at", "completed_at", "summary"])

    if request and request_user_id == user.pk:
        try:
            auth_logout(request)
        except Exception:
            pass

    send_account_deletion_confirmation_email(user_email_snapshot, del_req.reference_code)

    logger.info("Account deletion completed cleanly for ref=%s", del_req.reference_code)
    return (
        True,
        "Your TipsyCart account and personal data have been permanently deleted.",
        {
            "reference_code": del_req.reference_code,
            "status": del_req.status,
            "completed_at": del_req.completed_at.isoformat() if del_req.completed_at else now.isoformat(),
            "summary": summary,
        },
        200,
    )

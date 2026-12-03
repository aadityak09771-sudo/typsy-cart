import json
import uuid

from django.contrib.auth.password_validation import validate_password
from django.contrib.sessions.models import Session
from django.core import signing
from django.core.exceptions import ValidationError
from django.db import transaction
from django.utils import timezone
from rest_framework.authtoken.models import Token

INVITATION_SIGNER_SALT = "tipsycart.portal.invite.v1"
INVITATION_MAX_AGE_SECONDS = 48 * 3600  # 48 hours


def revoke_user_sessions_and_tokens(user) -> int:
    """
    Immediately revoke all DRF tokens and active Django browser sessions for `user`.
    Returns the number of terminated browser sessions.
    """
    if user is None or not getattr(user, "pk", None):
        return 0

    Token.objects.filter(user=user).delete()

    target_uid = str(user.pk)
    revoked_sessions = 0
    for sess in Session.objects.filter(expire_date__gte=timezone.now()):
        try:
            data = sess.get_decoded()
            if str(data.get("_auth_user_id", "")) == target_uid:
                sess.delete()
                revoked_sessions += 1
        except Exception:
            continue
    return revoked_sessions


def create_portal_invitation_token(portal_type: str, profile) -> str:
    """
    Create a single-use, time-limited signed token for Staff or Vendor password setup.
    Stores only the random JTI on the profile (never the raw token).
    """
    if portal_type not in ("staff", "vendor"):
        raise ValueError("Unsupported portal type for invitation.")

    jti = uuid.uuid4().hex
    profile.invite_token_jti = jti
    profile.invited_at = timezone.now()
    profile.save(update_fields=["invite_token_jti", "invited_at", "updated_at"])

    payload = json.dumps({
        "type": portal_type,
        "pid": profile.pk,
        "uid": profile.user_id,
        "jti": jti,
    }, separators=(",", ":"))
    signer = signing.TimestampSigner(salt=INVITATION_SIGNER_SALT)
    return signer.sign(payload)


def _load_profile(portal_type: str, profile_id: int):
    if portal_type == "staff":
        from staff_portal.models import StaffProfile
        return StaffProfile.objects.select_related("user").filter(pk=profile_id).first()
    if portal_type == "vendor":
        from vendors.models import VendorProfile
        return VendorProfile.objects.select_related("user", "shop").filter(pk=profile_id).first()
    return None


def _is_profile_eligible_for_setup(portal_type: str, profile) -> bool:
    if profile is None or not getattr(profile, "user_id", None):
        return False
    if profile.user.is_staff or profile.user.is_superuser:
        return False
    if portal_type == "staff":
        return bool(profile.is_active)
    if portal_type == "vendor":
        return bool(profile.status == "active" and profile.shop and profile.shop.is_active)
    return False


def verify_portal_invitation_token(portal_type: str, token: str, max_age: int = INVITATION_MAX_AGE_SECONDS):
    """
    Validate a Staff/Vendor invitation token without exposing account existence or secrets.
    Returns `(profile, error_message)`.
    """
    if not token:
        return None, "Invalid or missing invitation link."

    signer = signing.TimestampSigner(salt=INVITATION_SIGNER_SALT)
    try:
        unsigned = signer.unsign(token, max_age=max_age)
        data = json.loads(unsigned)
    except signing.SignatureExpired:
        return None, "This invitation link has expired. Please ask an Admin to send a new invitation."
    except Exception:
        return None, "Invalid or tampered invitation link."

    if data.get("type") != portal_type:
        return None, "This invitation link is not valid for this portal."

    try:
        profile_id = int(data.get("pid"))
        user_id = int(data.get("uid"))
    except (TypeError, ValueError):
        return None, "Invalid invitation payload."

    jti = str(data.get("jti") or "")
    profile = _load_profile(portal_type, profile_id)
    if profile is None or profile.user_id != user_id:
        return None, "This invitation link is no longer valid."

    if not jti or profile.invite_token_jti != jti:
        return None, "This invitation link has already been used or invalidated."

    if not _is_profile_eligible_for_setup(portal_type, profile):
        return None, "This account has been deactivated or suspended. Contact an Admin."

    return profile, ""


def complete_portal_password_setup(portal_type: str, token: str, raw_password: str, confirm_password: str):
    """
    Consume a single-use invitation token, validate password complexity,
    update credentials safely, and invalidate prior tokens/sessions.
    """
    profile, err = verify_portal_invitation_token(portal_type, token)
    if err or profile is None:
        return None, err

    pwd = (raw_password or "").strip()
    pwd2 = (confirm_password or "").strip()
    if not pwd or pwd != pwd2:
        return None, "Passwords do not match or cannot be blank."

    try:
        validate_password(pwd, user=profile.user)
    except ValidationError as exc:
        return None, " ".join(exc.messages)

    with transaction.atomic():
        user = profile.user
        user.set_password(pwd)
        user.is_staff = False
        user.is_superuser = False
        user.is_active = True
        user.save(update_fields=["password", "is_staff", "is_superuser", "is_active"])

        profile.invite_token_jti = ""
        profile.invite_accepted_at = timezone.now()
        profile.save(update_fields=["invite_token_jti", "invite_accepted_at", "updated_at"])

        revoke_user_sessions_and_tokens(user)

    return profile, ""

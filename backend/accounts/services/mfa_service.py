import base64
import hashlib
import hmac
import secrets
import struct
import time
from urllib.parse import quote

from django.contrib.auth.hashers import check_password, make_password
from django.db import transaction
from django.utils import timezone


def generate_base32_secret(num_bytes: int = 20) -> str:
    """Generate a cryptographically random base32 secret compatible with Authenticator apps."""
    raw = secrets.token_bytes(num_bytes)
    return base64.b32encode(raw).decode("ascii").rstrip("=")


def _decode_base32_secret(secret: str) -> bytes:
    clean = str(secret or "").strip().replace(" ", "").upper()
    if not clean:
        return b""
    pad_len = (-len(clean)) % 8
    return base64.b32decode(clean + ("=" * pad_len), casefold=True)


def compute_totp(secret: str, for_time: int | None = None, step_seconds: int = 30, digits: int = 6) -> str:
    """RFC 6238 TOTP using Python standard library (zero external dependencies)."""
    key = _decode_base32_secret(secret)
    if not key:
        return ""
    ts = int(time.time() if for_time is None else for_time)
    counter = ts // step_seconds
    msg = struct.pack(">Q", counter)
    digest = hmac.new(key, msg, hashlib.sha1).digest()
    offset = digest[-1] & 0x0F
    binary = struct.unpack(">I", digest[offset : offset + 4])[0] & 0x7FFFFFFF
    otp = binary % (10 ** digits)
    return f"{otp:0{digits}d}"


def verify_totp_code(secret: str, submitted_code: str, valid_window: int = 1, for_time: int | None = None) -> bool:
    """Verify a 6-digit TOTP code with +/- 1 step (30s) clock-skew tolerance."""
    clean_code = "".join(ch for ch in str(submitted_code or "") if ch.isdigit())
    if len(clean_code) != 6:
        return False
    ts = int(time.time() if for_time is None else for_time)
    for offset in range(-valid_window, valid_window + 1):
        expected = compute_totp(secret, for_time=ts + (offset * 30))
        if expected and hmac.compare_digest(expected, clean_code):
            return True
    return False


def build_otpauth_uri(user, secret: str, issuer: str = "TipsyCart Admin") -> str:
    label_id = (getattr(user, "email", "") or getattr(user, "username", "admin")).strip()
    label = f"{issuer}:{label_id}"
    return (
        f"otpauth://totp/{quote(label)}"
        f"?secret={quote(secret)}&issuer={quote(issuer)}&algorithm=SHA1&digits=6&period=30"
    )


def generate_backup_codes(count: int = 8) -> tuple[list[str], list[str]]:
    """
    Generate human-readable single-use Admin MFA recovery codes and their PBKDF2 hashes.
    Raw codes are returned once for Admin safekeeping and never persisted in plaintext.
    """
    raw_codes = []
    hashed_codes = []
    for _ in range(count):
        part1 = secrets.token_hex(2).upper()
        part2 = secrets.token_hex(2).upper()
        code = f"{part1}-{part2}"
        raw_codes.append(code)
        hashed_codes.append(make_password(code, hasher="pbkdf2_sha256"))
    return raw_codes, hashed_codes


def verify_and_consume_backup_code(mfa_settings, submitted_code: str) -> bool:
    """Verify and consume a single-use recovery backup code atomically."""
    clean = str(submitted_code or "").strip().upper()
    if not clean or not getattr(mfa_settings, "pk", None):
        return False

    from accounts.models import AdminMFASettings

    with transaction.atomic():
        locked = AdminMFASettings.objects.select_for_update().get(pk=mfa_settings.pk)
        hashes = list(locked.backup_codes_hashes or [])
        for idx, h in enumerate(hashes):
            if check_password(clean, h):
                hashes.pop(idx)
                locked.backup_codes_hashes = hashes
                locked.last_verified_at = timezone.now()
                locked.save(update_fields=["backup_codes_hashes", "last_verified_at", "updated_at"])
                return True
    return False

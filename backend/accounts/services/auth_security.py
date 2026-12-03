import hashlib
import json
import secrets
import uuid

from django.core import signing
from django.core.cache import cache

LOGIN_FAIL_THRESHOLD = 5
CAPTCHA_TRIGGER_FAILS = 3
BASE_COOLDOWN_SECONDS = 900      # 15 minutes initial cooldown
MAX_COOLDOWN_SECONDS = 3600      # 60 minutes max escalating cooldown (never permanent lock)
CAPTCHA_SALT = "tipsycart.login.captcha.v1"
CAPTCHA_TTL_SECONDS = 300


def get_client_ip(request) -> str:
    if not request:
        return "unknown"
    xff = request.META.get("HTTP_X_FORWARDED_FOR", "")
    if xff:
        return xff.split(",")[0].strip() or "unknown"
    return (request.META.get("REMOTE_ADDR") or "unknown").strip()


def _hash_tag(raw: str) -> str:
    return hashlib.sha256(str(raw or "").encode("utf-8")).hexdigest()[:16]


def _cache_keys(portal: str, request, identifier: str = "") -> dict:
    ip_tag = _hash_tag(get_client_ip(request))
    norm_id = str(identifier or "").strip().lower()
    id_tag = _hash_tag(norm_id) if norm_id else ""
    keys = {
        "ip_fail": f"tc_auth_fail_{portal}_ip_{ip_tag}",
        "ip_lock": f"tc_auth_lock_{portal}_ip_{ip_tag}",
        "ip_streak": f"tc_auth_streak_{portal}_ip_{ip_tag}",
    }
    if id_tag:
        # Pair account identifier with IP so remote attackers cannot permanently DoS legitimate users elsewhere
        keys["pair_fail"] = f"tc_auth_fail_{portal}_pair_{ip_tag}_{id_tag}"
        keys["pair_lock"] = f"tc_auth_lock_{portal}_pair_{ip_tag}_{id_tag}"
        # Soft account+IP cooldown; short bounded account bucket (never permanent)
        keys["acct_fail"] = f"tc_auth_fail_{portal}_acct_{id_tag}"
        keys["acct_lock"] = f"tc_auth_lock_{portal}_acct_{id_tag}"
    return keys


def _incr_key(key: str, timeout: int) -> int:
    cache.add(key, 0, timeout)
    try:
        return cache.incr(key)
    except ValueError:
        cache.set(key, 1, timeout)
        return 1


def check_login_security_state(portal: str, request, identifier: str = "") -> dict:
    """
    Evaluate temporary cooldown and CAPTCHA challenge requirements for a portal attempt.
    Returns {locked, cooldown_seconds, failure_count, requires_captcha}.
    """
    keys = _cache_keys(portal, request, identifier)
    lock_ttl = cache.get(keys["ip_lock"]) or 0
    if not lock_ttl and "pair_lock" in keys:
        lock_ttl = cache.get(keys["pair_lock"]) or 0
    if not lock_ttl and "acct_lock" in keys:
        lock_ttl = cache.get(keys["acct_lock"]) or 0

    if lock_ttl:
        return {
            "locked": True,
            "cooldown_seconds": int(lock_ttl),
            "failure_count": LOGIN_FAIL_THRESHOLD,
            "requires_captcha": True,
        }

    ip_fails = int(cache.get(keys["ip_fail"]) or 0)
    pair_fails = int(cache.get(keys.get("pair_fail", ""), 0) or 0)
    fails = max(ip_fails, pair_fails)
    return {
        "locked": False,
        "cooldown_seconds": 0,
        "failure_count": fails,
        "requires_captcha": fails >= CAPTCHA_TRIGGER_FAILS,
    }


def record_login_failure(portal: str, request, identifier: str = "") -> dict:
    """
    Record a failed authentication attempt under IP + account+IP temporary cooldowns
    with escalating windows on repeated abuse (15m -> 30m -> 60m max).
    """
    keys = _cache_keys(portal, request, identifier)
    ip_streak = int(cache.get(keys["ip_streak"]) or 0)
    window = min(MAX_COOLDOWN_SECONDS, BASE_COOLDOWN_SECONDS * (2 ** min(ip_streak, 2)))

    ip_fails = _incr_key(keys["ip_fail"], window)
    pair_fails = _incr_key(keys["pair_fail"], window) if "pair_fail" in keys else 0
    acct_fails = _incr_key(keys["acct_fail"], BASE_COOLDOWN_SECONDS) if "acct_fail" in keys else 0
    fails = max(ip_fails, pair_fails)

    locked = False
    if ip_fails >= LOGIN_FAIL_THRESHOLD or pair_fails >= LOGIN_FAIL_THRESHOLD:
        locked = True
        cache.set(keys["ip_lock"], window, window)
        cache.set(keys["ip_streak"], min(ip_streak + 1, 3), 86400)
        if "pair_lock" in keys:
            cache.set(keys["pair_lock"], window, window)

    # Bounded temporary account protection at higher threshold to block distributed spray without DoS
    if acct_fails >= LOGIN_FAIL_THRESHOLD * 2 and "acct_lock" in keys:
        locked = True
        cache.set(keys["acct_lock"], BASE_COOLDOWN_SECONDS, BASE_COOLDOWN_SECONDS)

    return {
        "locked": locked,
        "cooldown_seconds": window if locked else 0,
        "failure_count": fails,
        "requires_captcha": fails >= CAPTCHA_TRIGGER_FAILS,
    }


def clear_login_security_state(portal: str, request, identifier: str = "") -> None:
    """Clear temporary counters on verified authentication."""
    keys = _cache_keys(portal, request, identifier)
    for k in keys.values():
        cache.delete(k)


def issue_login_captcha(portal: str, request) -> dict:
    """Create a cryptographic single-use arithmetic CAPTCHA challenge for suspicious login retries."""
    a = secrets.randbelow(8) + 2   # 2..9
    b = secrets.randbelow(8) + 2   # 2..9
    nonce = uuid.uuid4().hex
    ip_tag = _hash_tag(get_client_ip(request))
    expected = str(a + b)

    cache.set(f"tc_captcha_{nonce}", {"ans": expected, "portal": portal, "ip": ip_tag}, CAPTCHA_TTL_SECONDS)
    signer = signing.TimestampSigner(salt=CAPTCHA_SALT)
    token = signer.sign(json.dumps({"n": nonce, "p": portal}, separators=(",", ":")))

    return {
        "token": token,
        "question": f"Security Check: What is {a} + {b}?",
    }


def verify_login_captcha(portal: str, request, token: str, answer: str) -> tuple[bool, str]:
    """Validate single-use CAPTCHA token and answer."""
    clean_token = str(token or "").strip()
    clean_answer = str(answer or "").strip()
    if not clean_token or not clean_answer:
        return False, "Please complete the security challenge."

    signer = signing.TimestampSigner(salt=CAPTCHA_SALT)
    try:
        raw = signer.unsign(clean_token, max_age=CAPTCHA_TTL_SECONDS)
        data = json.loads(raw)
    except signing.SignatureExpired:
        return False, "Security challenge expired. Please solve the new challenge."
    except Exception:
        return False, "Invalid security challenge. Please try again."

    if data.get("p") != portal:
        return False, "Security challenge mismatch. Please try again."

    nonce = str(data.get("n") or "")
    cache_key = f"tc_captcha_{nonce}"
    record = cache.get(cache_key)
    cache.delete(cache_key)  # single-use consumption

    if not record or record.get("portal") != portal:
        return False, "Security challenge was already used or expired. Please try again."

    ip_tag = _hash_tag(get_client_ip(request))
    if record.get("ip") != ip_tag:
        return False, "Security challenge is invalid for this session. Please retry."

    if clean_answer != str(record.get("ans")):
        return False, "Incorrect security challenge answer. Please try again."

    return True, ""

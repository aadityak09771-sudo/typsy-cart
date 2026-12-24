from contextlib import contextmanager
import hashlib
import logging
import threading
from decimal import Decimal, InvalidOperation

from django.contrib.auth import get_user_model
from django.core.cache import cache
from django.db import IntegrityError, connection
from django.db.models import F, Value
from django.db.models.functions import Greatest
from django.utils import timezone

from delivery.models import OrderStatusHistory
from .models import Coupon, CouponRedemption, Order

logger = logging.getLogger(__name__)

_SQLITE_CHECKOUT_LOCK = threading.RLock()


@contextmanager
def sqlite_checkout_lock():
    """
    Serialize atomic checkout transactions on SQLite, where select_for_update()
    is ignored and concurrent write upgrades raise table lock errors.
    No-op on PostgreSQL and other backends with row-level locking.
    """
    if connection.vendor == "sqlite":
        with _SQLITE_CHECKOUT_LOCK:
            yield
    else:
        yield

QUALIFYING_ORDER_EXCLUDE_STATUSES = ("Cancelled", "Delivery Failed")
COUPON_RATE_LIMIT_MAX_IP = 25
COUPON_RATE_LIMIT_MAX_USER = 15
COUPON_CHECKOUT_RATE_LIMIT_MAX_IP = 20
COUPON_CHECKOUT_RATE_LIMIT_MAX_USER = 12
COUPON_RATE_LIMIT_WINDOW_SEC = 60
COUPON_ABUSE_LOG_THRESHOLD = 3
COUPON_ABUSE_LOCK_THRESHOLD = 8
COUPON_ABUSE_WINDOW_SEC = 900


class CouponValidationError(Exception):
    """Structured error raised when a coupon cannot be applied or redeemed."""

    def __init__(self, message: str, status: int = 400, abuse_reason: str = ""):
        super().__init__(message)
        self.message = message
        self.status = status
        self.abuse_reason = abuse_reason


def get_client_ip(request) -> str:
    """Return client IP respecting X-Forwarded-For without raising on missing headers."""
    x_forwarded_for = request.META.get("HTTP_X_FORWARDED_FOR", "")
    if x_forwarded_for:
        return x_forwarded_for.split(",")[0].strip()
    return (request.META.get("REMOTE_ADDR") or "unknown").strip()


def _anonymize_ip_tag(ip: str) -> str:
    if not ip or ip == "unknown":
        return "unknown"
    return hashlib.sha256(ip.encode("utf-8")).hexdigest()[:10]


def _increment_cache_counter(key: str, window_sec: int) -> int:
    """Atomically increment a cache counter within a TTL window."""
    cache.add(key, 0, window_sec)
    try:
        return cache.incr(key)
    except ValueError:
        cache.set(key, 1, window_sec)
        return 1


def has_non_empty_coupon_input(raw_code) -> bool:
    """Return True if a checkout request supplied any coupon code input."""
    if raw_code is None:
        return False
    if isinstance(raw_code, (list, tuple)):
        return any(str(x).strip() for x in raw_code)
    return bool(str(raw_code).strip())


def check_coupon_rate_limit(request, user=None, scope: str = "apply") -> tuple[bool, str]:
    """
    Fixed-window & abuse-lockout rate limiter on coupon validation and coupon-bearing
    checkout attempts using Django's cache. Non-coupon checkouts never call this.
    Returns (allowed, error_message).
    """
    ip = get_client_ip(request)
    ip_tag = _anonymize_ip_tag(ip)
    is_auth = user is not None and getattr(user, "is_authenticated", False)
    actor = f"user:{user.pk}" if is_auth else f"anon:{ip_tag}"

    # Block repeated abusive coupon failures across apply/checkout endpoints
    abuse_total = cache.get(f"tc_coupon_fail_actor_{actor}", 0)
    if abuse_total >= COUPON_ABUSE_LOCK_THRESHOLD:
        logger.warning("Coupon abuse cooldown active for actor=%s scope=%s", actor, scope)
        return False, "Too many rejected coupon attempts. Please wait a few minutes before trying another coupon."

    max_ip = COUPON_CHECKOUT_RATE_LIMIT_MAX_IP if scope == "checkout" else COUPON_RATE_LIMIT_MAX_IP
    max_user = COUPON_CHECKOUT_RATE_LIMIT_MAX_USER if scope == "checkout" else COUPON_RATE_LIMIT_MAX_USER

    ip_key = f"tc_coupon_rl_{scope}_ip_{ip_tag}"
    ip_count = _increment_cache_counter(ip_key, COUPON_RATE_LIMIT_WINDOW_SEC)
    if ip_count > max_ip:
        logger.warning("Coupon rate limit exceeded from ip_hash=%s scope=%s", ip_tag, scope)
        return False, "Too many coupon validation requests. Please wait a minute and try again."

    if is_auth:
        user_key = f"tc_coupon_rl_{scope}_user_{user.pk}"
        user_count = _increment_cache_counter(user_key, COUPON_RATE_LIMIT_WINDOW_SEC)
        if user_count > max_user:
            logger.warning("Coupon rate limit exceeded for user_id=%s scope=%s", user.pk, scope)
            return False, "Too many coupon attempts on your account. Please wait a minute and try again."

    return True, ""


def record_coupon_abuse_attempt(request, code: str, reason: str, user=None) -> None:
    """Log suspicious repeated invalid/ineligible coupon attempts without exposing PII or secrets."""
    ip_tag = _anonymize_ip_tag(get_client_ip(request))
    actor = f"user:{user.pk}" if (user is not None and getattr(user, "is_authenticated", False)) else f"anon:{ip_tag}"
    safe_code = (code or "")[:32]
    key = f"tc_coupon_abuse_{actor}_{safe_code}"
    attempts = _increment_cache_counter(key, COUPON_ABUSE_WINDOW_SEC)
    _increment_cache_counter(f"tc_coupon_fail_actor_{actor}", COUPON_ABUSE_WINDOW_SEC)
    if attempts >= COUPON_ABUSE_LOG_THRESHOLD:
        logger.warning(
            "Repeated rejected coupon attempt: actor=%s code=%s reason=%s attempts=%s",
            actor,
            safe_code,
            reason or "rejected",
            attempts,
        )


def is_item_already_discounted(product, variant=None) -> bool:
    """
    True when the item is already discounted via Today's Deals or product/variant discounts.
    """
    if getattr(product, "is_deal_of_the_day", False):
        return True
    if getattr(product, "discount_enabled", False) and (getattr(product, "discount_value", None) or Decimal("0.00")) > Decimal("0.00"):
        return True
    if (
        getattr(product, "original_price", None) is not None
        and getattr(product, "price", None) is not None
        and product.original_price > product.price
    ):
        return True

    if variant is not None:
        if getattr(variant, "discount_enabled", False) and (getattr(variant, "discount_value", None) or Decimal("0.00")) > Decimal("0.00"):
            return True
        if (
            getattr(variant, "original_price", None) is not None
            and getattr(variant, "price", None) is not None
            and variant.original_price > variant.price
        ):
            return True

    return False


def user_has_qualifying_order(user) -> bool:
    """
    Returns True if the authenticated customer has any active or completed order
    (everything except Cancelled or Delivery Failed).
    """
    if user is None or not getattr(user, "is_authenticated", False):
        return False
    return (
        Order.objects.filter(user=user)
        .exclude(status__in=QUALIFYING_ORDER_EXCLUDE_STATUSES)
        .exists()
    )


def parse_single_coupon_code(raw_code) -> str:
    """Parse and validate that at most one coupon code string was supplied."""
    if raw_code is None:
        return ""
    if isinstance(raw_code, (list, tuple)):
        if len(raw_code) == 0:
            return ""
        if len(raw_code) > 1:
            raise CouponValidationError("Only one coupon can be applied per order.", status=400, abuse_reason="stacking_attempt")
        raw_code = raw_code[0]
    if not isinstance(raw_code, str):
        raise CouponValidationError("Invalid coupon code format.", status=400)

    cleaned = raw_code.strip().upper()
    if not cleaned:
        return ""
    if any(sep in cleaned for sep in (",", ";", " ", "\t", "\n")):
        raise CouponValidationError("Only one coupon code can be applied per order.", status=400, abuse_reason="stacking_attempt")
    return cleaned


def validate_and_calculate_coupon(
    items_with_prices,
    raw_coupon_code,
    user=None,
    lock_for_update: bool = False,
):
    """
    Single trusted server-side subtotal, coupon validation, and final total calculator.

    Args:
        items_with_prices: iterable of (product, variant, unit_price, quantity) using DB prices.
        raw_coupon_code: coupon code string or list from request.
        user: authenticated User or None/AnonymousUser.
        lock_for_update: True inside checkout transaction.atomic() to acquire row locks.

    Returns:
        dict with keys:
          coupon, discount_amount, raw_subtotal, eligible_subtotal,
          excluded_subtotal, discounted_subtotal, final_total
    """
    raw_subtotal = Decimal("0.00")
    eligible_non_discounted = Decimal("0.00")
    excluded_subtotal = Decimal("0.00")

    for product, variant, unit_price, quantity in items_with_prices:
        line_total = (Decimal(str(unit_price)) * Decimal(int(quantity))).quantize(Decimal("0.01"))
        raw_subtotal += line_total
        if is_item_already_discounted(product, variant):
            excluded_subtotal += line_total
        else:
            eligible_non_discounted += line_total

    code = parse_single_coupon_code(raw_coupon_code)
    if not code:
        return {
            "coupon": None,
            "discount_amount": Decimal("0.00"),
            "raw_subtotal": raw_subtotal,
            "eligible_subtotal": raw_subtotal,
            "excluded_subtotal": excluded_subtotal,
            "discounted_subtotal": raw_subtotal,
            "final_total": raw_subtotal,
        }

    qs = Coupon.objects.all()
    if lock_for_update:
        qs = qs.select_for_update()

    coupon = qs.filter(code__iexact=code).first()
    if not coupon:
        raise CouponValidationError(f"Coupon '{code}' does not exist.", status=404, abuse_reason="not_found")

    available, reason = coupon.is_currently_available()
    if not available:
        raise CouponValidationError(reason, status=400, abuse_reason="unavailable_or_expired")

    is_authenticated = user is not None and getattr(user, "is_authenticated", False)
    if coupon.first_order_only or coupon.per_user_limit is not None:
        if not is_authenticated:
            raise CouponValidationError(
                f"Please log in with your customer account to redeem {coupon.code}.",
                status=401,
                abuse_reason="anonymous_ineligible",
            )

        if lock_for_update:
            UserModel = get_user_model()
            UserModel.objects.select_for_update().filter(pk=user.pk).exists()

        if coupon.first_order_only and user_has_qualifying_order(user):
            raise CouponValidationError(
                f"Coupon {coupon.code} is valid only on your first order.",
                status=400,
                abuse_reason="returning_customer",
            )

        effective_user_limit = coupon.per_user_limit
        if coupon.first_order_only and (effective_user_limit is None or effective_user_limit > 1):
            effective_user_limit = 1

        if effective_user_limit is not None:
            active_redemptions = CouponRedemption.objects.filter(
                coupon=coupon,
                user=user,
                is_active=True,
            ).count()
            if active_redemptions >= effective_user_limit:
                raise CouponValidationError(
                    f"You have already redeemed coupon {coupon.code}.",
                    status=400,
                    abuse_reason="already_redeemed",
                )

    if coupon.exclude_discounted_items:
        eligible_subtotal = eligible_non_discounted
        if eligible_subtotal <= Decimal("0.00"):
            raise CouponValidationError(
                f"Coupon {coupon.code} does not apply to Today's Deals or already-discounted items.",
                status=400,
                abuse_reason="discounted_items_excluded",
            )
    else:
        eligible_subtotal = raw_subtotal

    if eligible_subtotal < coupon.min_order_amount:
        if coupon.exclude_discounted_items and raw_subtotal >= coupon.min_order_amount:
            raise CouponValidationError(
                f"Minimum ₹{coupon.min_order_amount} of non-discounted products is required for {coupon.code} "
                f"(Today's Deals and already-discounted items are excluded).",
                status=400,
                abuse_reason="below_eligible_minimum",
            )
        raise CouponValidationError(
            f"Minimum order amount of ₹{coupon.min_order_amount} required to use {coupon.code}.",
            status=400,
            abuse_reason="below_minimum",
        )

    discount_amount = coupon.calculate_discount(eligible_subtotal)
    discounted_subtotal = max(Decimal("0.00"), raw_subtotal - discount_amount).quantize(Decimal("0.01"))

    return {
        "coupon": coupon,
        "discount_amount": discount_amount,
        "raw_subtotal": raw_subtotal.quantize(Decimal("0.01")),
        "eligible_subtotal": eligible_subtotal.quantize(Decimal("0.01")),
        "excluded_subtotal": excluded_subtotal.quantize(Decimal("0.01")),
        "discounted_subtotal": discounted_subtotal,
        "final_total": discounted_subtotal,
    }


def record_coupon_redemption(order: Order, coupon: Coupon, user, discount_amount: Decimal) -> None:
    """
    Create active redemption lock row and increment coupon usage counter atomically.
    Raises CouponValidationError on duplicate unique constraint violations.
    """
    if coupon is None:
        return

    if user is not None and getattr(user, "is_authenticated", False):
        enforce_single = bool(coupon.first_order_only or coupon.per_user_limit == 1)
        try:
            CouponRedemption.objects.create(
                coupon=coupon,
                user=user,
                order=order,
                status="reserved",
                is_active=True,
                enforce_single_per_user=enforce_single,
                discount_amount=discount_amount,
            )
        except IntegrityError as exc:
            raise CouponValidationError(
                f"You have already redeemed coupon {coupon.code}.",
                status=400,
                abuse_reason="concurrent_duplicate",
            ) from exc

    Coupon.objects.filter(pk=coupon.pk).update(times_used=F("times_used") + 1)


def sync_coupon_redemption_for_order_status(
    order: Order,
    new_status: str | None = None,
    previous_status: str | None = None,
) -> None:
    """
    Update redemption lifecycle when an order is delivered, cancelled, or fails delivery.
    Must be invoked inside transaction.atomic().
    """
    target_status = new_status or order.status
    if target_status == "Delivered":
        CouponRedemption.objects.filter(order=order, is_active=True).update(status="redeemed")
        return

    if target_status in QUALIFYING_ORDER_EXCLUDE_STATUSES:
        redemption = (
            CouponRedemption.objects.select_for_update()
            .filter(order=order, is_active=True)
            .first()
        )
        if redemption:
            redemption.is_active = False
            redemption.status = "released"
            redemption.save(update_fields=["is_active", "status", "updated_at"])
            Coupon.objects.filter(pk=redemption.coupon_id).update(
                times_used=Greatest(F("times_used") - 1, Value(0))
            )
            return

        # Fallback for unauthenticated guest / legacy orders without CouponRedemption:
        # strictly prevent duplicate decrements across repeated excluded transitions.
        if previous_status in QUALIFYING_ORDER_EXCLUDE_STATUSES:
            return
        if order.coupon_id and not CouponRedemption.objects.filter(order=order).exists():
            Coupon.objects.filter(pk=order.coupon_id).update(
                times_used=Greatest(F("times_used") - 1, Value(0))
            )


MAX_RIDER_TIP = Decimal("500.00")


def validate_rider_tip(raw_tip) -> Decimal:
    """Validate optional rider tip amount within [0, MAX_RIDER_TIP] INR."""
    if raw_tip in (None, "", 0, "0"):
        return Decimal("0.00")
    try:
        tip = Decimal(str(raw_tip).strip()).quantize(Decimal("0.01"))
    except (InvalidOperation, ValueError, TypeError):
        raise ValueError("Rider tip must be a valid amount in INR.")
    if tip < Decimal("0.00"):
        raise ValueError("Rider tip cannot be negative.")
    if tip > MAX_RIDER_TIP:
        raise ValueError(f"Rider tip cannot exceed ₹{MAX_RIDER_TIP}.")
    return tip


def attribute_order_tip_to_partner(order, partner) -> None:
    """Bind the order's active tip recipient to the assigned rider until delivery."""
    if not order or not partner or order.tip_released:
        return
    if order.tip_recipient_id != getattr(partner, "id", None):
        order.tip_recipient = partner
        order.save(update_fields=["tip_recipient"])


def release_order_tip_on_delivery(order, partner=None, actor_user=None) -> bool:
    """Release rider_tip once on final delivery when not already released or cancelled."""
    if not order or order.status in ("Cancelled", "Failed") or order.tip_released:
        return False
    tip_amount = getattr(order, "rider_tip", Decimal("0.00")) or Decimal("0.00")
    recipient = partner or order.tip_recipient
    if recipient and order.tip_recipient_id != recipient.id:
        order.tip_recipient = recipient
    order.tip_released = True
    order.tip_released_at = timezone.now()
    order.save(update_fields=["tip_recipient", "tip_released", "tip_released_at"])
    return tip_amount > Decimal("0.00")

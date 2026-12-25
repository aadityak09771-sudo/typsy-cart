import hashlib
import hmac
import logging
from datetime import datetime, timedelta
from decimal import Decimal
from urllib.parse import quote_plus

from django.conf import settings
from django.core.exceptions import ValidationError
from django.db import transaction
from django.utils import timezone

from accounts.models import validate_lat_lng_pair
from delivery.models import DeliveryAssignment, DeliveryPartner, OrderStatusHistory
from delivery.tracking_service import (
    ACTIVE_DELIVERY_STATUSES,
    LOCATION_STALE_SECONDS,
    TERMINAL_DELIVERY_STATUSES,
    get_partner_standby_location,
    haversine_km,
)
from orders.models import Order, PortalNotification
from orders.notifications import (
    _active_admin_users,
    _order_item_count,
    create_notification,
    notify_order_status_change,
)

logger = logging.getLogger(__name__)


def get_configured_store_location() -> tuple[Decimal, Decimal] | None:
    """Return validated (lat, lng) from Django settings, or None if unconfigured."""
    raw_lat = getattr(settings, "STORE_LATITUDE", None)
    raw_lng = getattr(settings, "STORE_LONGITUDE", None)
    if raw_lat in (None, "") or raw_lng in (None, ""):
        return None
    try:
        lat, lng = validate_lat_lng_pair(raw_lat, raw_lng)
        if lat is None or lng is None:
            return None
        return lat, lng
    except ValidationError:
        logger.warning("Invalid STORE_LATITUDE/STORE_LONGITUDE configured in settings.")
        return None


def _partner_has_active_assignment(partner: DeliveryPartner) -> bool:
    return (
        DeliveryAssignment.objects.filter(
            partner=partner,
            status__in=ACTIVE_DELIVERY_STATUSES,
        )
        .exclude(order__status__in=TERMINAL_DELIVERY_STATUSES)
        .exists()
    )


def get_order_handover_pin(order: Order) -> str:
    """Return a deterministic 4-digit store-to-driver pickup verification code for an order."""
    if not order or not order.pk:
        return ""
    seed = f"pickup:{order.pk}:{order.created_at.isoformat() if order.created_at else ''}".encode("utf-8")
    digest = hmac.new(settings.SECRET_KEY.encode("utf-8"), seed, hashlib.sha256).hexdigest()
    code = (int(digest[:8], 16) % 9000) + 1000
    return str(code)


def get_order_delivery_otp(order: Order) -> str:
    """Return a deterministic 4-digit customer handover OTP for an order."""
    if not order or not order.pk:
        return ""
    seed = f"deliver:{order.pk}:{order.created_at.isoformat() if order.created_at else ''}".encode("utf-8")
    digest = hmac.new(settings.SECRET_KEY.encode("utf-8"), seed, hashlib.sha256).hexdigest()
    code = (int(digest[:8], 16) % 9000) + 1000
    return str(code)


def get_eligible_nearby_partners(
    order: Order,
    *,
    max_radius_km: float | None = None,
    exclude_partner_ids: set[int] | None = None,
) -> list[tuple[DeliveryPartner, float]]:
    """
    Find active, available ('available'), non-stale-GPS (live OR standby check-in) drivers
    within radius_km of the configured Store location. Sorted nearest-first.
    """
    store_loc = get_configured_store_location()
    if not store_loc:
        return []

    store_lat, store_lng = store_loc
    radius_km = float(
        max_radius_km if max_radius_km is not None else getattr(settings, "DRIVER_DISPATCH_RADIUS_KM", 5.0)
    )
    stale_cutoff = timezone.now() - timedelta(seconds=LOCATION_STALE_SECONDS)
    excluded = exclude_partner_ids or set()

    candidates = (
        DeliveryPartner.objects.filter(
            is_active=True,
            availability_status="available",
            user__is_active=True,
        )
        .select_related("user")
        .order_by("id")
    )

    eligible: list[tuple[DeliveryPartner, float]] = []
    for partner in candidates:
        if partner.pk in excluded or _partner_has_active_assignment(partner):
            continue

        lat = None
        lng = None
        if (
            partner.current_latitude is not None
            and partner.current_longitude is not None
            and partner.location_updated_at is not None
            and partner.location_updated_at >= stale_cutoff
        ):
            lat = partner.current_latitude
            lng = partner.current_longitude
        else:
            standby = get_partner_standby_location(partner)
            if standby:
                lat = standby["lat"]
                lng = standby["lng"]

        if lat is None or lng is None:
            continue

        dist_km = haversine_km(store_lat, store_lng, lat, lng)
        if dist_km <= radius_km:
            eligible.append((partner, dist_km))

    eligible.sort(key=lambda item: item[1])
    return eligible


def _notify_admin_dispatch_fallback(order: Order, event_type: str, title: str, message: str) -> None:
    for admin_user in _active_admin_users():
        create_notification(
            recipient=admin_user,
            role="admin",
            event_type=event_type,
            event_key=f"admin:u{admin_user.pk}:order:{order.pk}:{event_type}",
            order=order,
            title=title,
            message=message,
            action_url=f"/admin/orders/order/{order.pk}/assign-delivery/",
            metadata={"order_id": order.pk},
        )


def dispatch_nearby_drivers(
    order: Order,
    *,
    radius_km: float | None = None,
    round_stage: int = 1,
    exclude_partner_ids: set[int] | None = None,
) -> dict:
    """
    Start automatic nearby driver discovery ONLY when order.status == 'Packed'
    and no active assignment or active offer already exists.
    """
    if not order or order.status != "Packed":
        return {"status": "ineligible", "offered_count": 0}

    existing_active = (
        DeliveryAssignment.objects.filter(order=order, status__in=ACTIVE_DELIVERY_STATUSES).exists()
    )
    if existing_active:
        return {"status": "already_assigned", "offered_count": 0}

    if round_stage == 1:
        check_and_handle_expired_offers(order)

    already_pending = PortalNotification.objects.filter(
        order=order,
        role="driver",
        event_type="delivery_offer",
        metadata__offer_status="pending",
    ).exists()
    if already_pending:
        return {"status": "already_offered", "offered_count": 0}

    store_loc = get_configured_store_location()
    if not store_loc:
        _notify_admin_dispatch_fallback(
            order,
            "dispatch_store_unconfigured",
            "Store Location Not Configured — Manual Assignment Needed",
            f"Order #{order.pk} is Packed, but STORE_LATITUDE/STORE_LONGITUDE are not configured. Please assign a driver manually.",
        )
        return {"status": "store_unconfigured", "offered_count": 0}

    eligible = get_eligible_nearby_partners(
        order,
        max_radius_km=radius_km,
        exclude_partner_ids=exclude_partner_ids,
    )
    if not eligible:
        if round_stage == 1:
            OrderStatusHistory.objects.create(
                order=order,
                previous_status=order.status,
                new_status=order.status,
                remarks="[DISPATCH_NO_DRIVER] No eligible nearby online drivers with fresh GPS found.",
            )
            _notify_admin_dispatch_fallback(
                order,
                "dispatch_no_driver",
                "No Nearby Drivers Available — Manual Assignment Needed",
                f"Order #{order.pk} is Packed, but no online nearby drivers with fresh GPS were found. Please assign manually.",
            )
        return {"status": "no_nearby_drivers", "offered_count": 0}

    now = timezone.now()
    timeout_sec = int(getattr(settings, "DRIVER_DISPATCH_TIMEOUT_SECONDS", 120))
    expires_at = now + timedelta(seconds=timeout_sec)
    item_count = _order_item_count(order)
    area = f"{order.city} ({order.pincode})".strip()
    dispatch_round = int(now.timestamp() * 1000)

    offered_names = []
    for partner, dist_km in eligible:
        dist_str = f"{dist_km:.2f}"
        create_notification(
            recipient=partner.user,
            role="driver",
            event_type="delivery_offer",
            event_key=f"driver:u{partner.user_id}:order:{order.pk}:offer:{dispatch_round}",
            order=order,
            title="New Nearby Order Offer!" if round_stage == 1 else "Expanded Radius Order Offer!",
            message=f"Order #{order.pk} • {area} • ~{dist_str} km from store • {item_count} item(s)",
            action_url="/delivery/dashboard/",
            metadata={
                "order_id": order.pk,
                "partner_id": partner.pk,
                "partner_name": partner.get_display_name(),
                "area": area,
                "distance_km": dist_str,
                "item_count": item_count,
                "offer_status": "pending",
                "expires_at": expires_at.isoformat(),
                "dispatch_round": dispatch_round,
                "round_stage": round_stage,
            },
        )
        offered_names.append(f"{partner.get_display_name()} ({dist_str} km)")

    OrderStatusHistory.objects.create(
        order=order,
        previous_status=order.status,
        new_status=order.status,
        remarks=f"[DISPATCH_OFFERED] Round {round_stage}: sent offer to {len(offered_names)} nearby driver(s): {', '.join(offered_names)}.",
    )
    return {
        "status": "offered",
        "round_stage": round_stage,
        "offered_count": len(offered_names),
        "expires_at": expires_at.isoformat(),
    }


def _parse_iso_dt(raw: str | None):
    if not raw:
        return None
    try:
        dt = datetime.fromisoformat(str(raw))
        if timezone.is_naive(dt):
            dt = timezone.make_aware(dt, timezone.get_current_timezone())
        return dt
    except ValueError:
        return None


def check_and_handle_expired_offers(order: Order | None = None) -> int:
    """Mark expired pending offers as 'expired' and notify Admin if all offers timed out."""
    qs = PortalNotification.objects.filter(
        role="driver",
        event_type="delivery_offer",
        metadata__offer_status="pending",
    )
    if order is not None:
        qs = qs.filter(order=order)

    now = timezone.now()
    expired_count = 0
    touched_order_ids = set()

    for notif in qs.select_related("order"):
        exp_dt = _parse_iso_dt((notif.metadata or {}).get("expires_at"))
        if exp_dt and exp_dt <= now:
            with transaction.atomic():
                locked = (
                    PortalNotification.objects.select_for_update()
                    .filter(pk=notif.pk)
                    .first()
                )
                if not locked:
                    continue
                meta = dict(locked.metadata or {})
                if meta.get("offer_status") != "pending":
                    continue
                meta["offer_status"] = "expired"
                locked.metadata = meta
                locked.is_read = True
                locked.read_at = now
                locked.save(update_fields=["metadata", "is_read", "read_at"])
                expired_count += 1
                if locked.order_id:
                    touched_order_ids.add(locked.order_id)

    for oid in touched_order_ids:
        target_order = Order.objects.filter(pk=oid).first()
        if not target_order or target_order.status != "Packed":
            continue
        if DeliveryAssignment.objects.filter(order=target_order, status__in=ACTIVE_DELIVERY_STATUSES).exists():
            continue
        still_pending = PortalNotification.objects.filter(
            order=target_order,
            role="driver",
            event_type="delivery_offer",
            metadata__offer_status="pending",
        ).exists()
        if not still_pending:
            prior_offers = list(
                PortalNotification.objects.filter(
                    order=target_order,
                    role="driver",
                    event_type="delivery_offer",
                ).values_list("metadata", flat=True)
            )
            max_stage = max(
                [int((m or {}).get("round_stage") or 1) for m in prior_offers],
                default=1,
            )
            seen_partner_ids = {
                int((m or {}).get("partner_id"))
                for m in prior_offers
                if (m or {}).get("partner_id") is not None
            }
            base_radius = float(getattr(settings, "DRIVER_DISPATCH_RADIUS_KM", 5.0))
            expanded_radius = float(getattr(settings, "DRIVER_DISPATCH_EXPANDED_RADIUS_KM", max(base_radius * 2.0, 10.0)))
            if max_stage < 2 and expanded_radius > base_radius:
                round2 = dispatch_nearby_drivers(
                    target_order,
                    radius_km=expanded_radius,
                    round_stage=2,
                    exclude_partner_ids=seen_partner_ids,
                )
                if round2.get("offered_count", 0) > 0:
                    continue

            _notify_admin_dispatch_fallback(
                target_order,
                "dispatch_timeout",
                "Driver Offer Timed Out — Manual Assignment Needed",
                f"No nearby driver accepted Order #{target_order.pk} within the dispatch window. Please assign manually.",
            )

    return expired_count


def respond_to_delivery_offer(
    partner: DeliveryPartner,
    order_id: int,
    action: str,
    reason: str = "",
) -> tuple[bool, dict, int]:
    """
    Atomically process a driver's Accept or Reject response to an Order Offer.
    Uses row locking on Order, DeliveryAssignment, and PortalNotification so
    concurrent acceptances can assign at most ONE driver.
    """
    clean_action = (action or "").strip().lower()
    clean_reason = (reason or "").strip()

    if not partner or not partner.is_active:
        return False, {"error": "Active delivery partner account required."}, 403
    if clean_action not in ("accept", "reject"):
        return False, {"error": "Action must be 'accept' or 'reject'."}, 400
    if clean_action == "accept" and partner.availability_status == "offline":
        return False, {"error": "Switch your status to Online/Available before accepting an order."}, 409

    now = timezone.now()

    with transaction.atomic():
        order = Order.objects.select_for_update().filter(pk=order_id).first()
        if not order:
            return False, {"error": "Order not found."}, 404

        offer = (
            PortalNotification.objects.select_for_update()
            .filter(
                recipient=partner.user,
                role="driver",
                order=order,
                event_type="delivery_offer",
            )
            .order_by("-id")
            .first()
        )
        if not offer:
            return False, {"error": "No delivery offer found for your account."}, 404

        meta = dict(offer.metadata or {})
        offer_status = meta.get("offer_status", "")
        if offer_status != "pending":
            return False, {"error": f"This offer is no longer active ({offer_status})."}, 409

        exp_dt = _parse_iso_dt(meta.get("expires_at"))
        if exp_dt and exp_dt <= now:
            meta["offer_status"] = "expired"
            offer.metadata = meta
            offer.is_read = True
            offer.read_at = now
            offer.save(update_fields=["metadata", "is_read", "read_at"])
            return False, {"error": "This delivery offer has expired."}, 409

        if clean_action == "reject":
            meta["offer_status"] = "rejected"
            if clean_reason:
                meta["rejection_reason"] = clean_reason
            offer.metadata = meta
            offer.is_read = True
            offer.read_at = now
            offer.save(update_fields=["metadata", "is_read", "read_at"])

            OrderStatusHistory.objects.create(
                order=order,
                previous_status=order.status,
                new_status=order.status,
                changed_by=partner.user,
                remarks=f"[DISPATCH_REJECTED] {partner.get_display_name()} rejected offer. {clean_reason}".strip(),
            )
            remaining_pending = PortalNotification.objects.filter(
                order=order,
                role="driver",
                event_type="delivery_offer",
                metadata__offer_status="pending",
            ).exists()
            should_notify_admin_fallback = not remaining_pending and order.status == "Packed"
        else:
            existing_assignment = (
                DeliveryAssignment.objects.select_for_update()
                .filter(order=order)
                .first()
            )
            if order.status != "Packed" or (
                existing_assignment
                and existing_assignment.status not in ("Rejected", "Cancelled")
            ):
                meta["offer_status"] = "claimed"
                offer.metadata = meta
                offer.is_read = True
                offer.read_at = now
                offer.save(update_fields=["metadata", "is_read", "read_at"])
                return False, {
                    "error": "This order has already been accepted by another driver or is no longer available."
                }, 409

            if existing_assignment is None:
                assignment = DeliveryAssignment.objects.create(
                    order=order,
                    partner=partner,
                    status="Accepted",
                    accepted_at=now,
                    notes="Accepted via automatic nearby dispatch.",
                )
            else:
                assignment = existing_assignment
                assignment.partner = partner
                assignment.status = "Accepted"
                assignment.accepted_at = now
                assignment.rejection_reason = ""
                assignment.failure_reason = ""
                assignment.notes = "Accepted via automatic nearby dispatch."
                assignment.save()

            order.status = "Accepted"
            order.save(update_fields=["status"])
            from orders.services import attribute_order_tip_to_partner

            attribute_order_tip_to_partner(order, partner)

            OrderStatusHistory.objects.create(
                order=order,
                previous_status="Packed",
                new_status="Accepted",
                changed_by=partner.user,
                remarks=f"Accepted via nearby dispatch offer by {partner.get_display_name()}.",
            )

            meta["offer_status"] = "accepted"
            offer.metadata = meta
            offer.is_read = True
            offer.read_at = now
            offer.save(update_fields=["metadata", "is_read", "read_at"])

            # Mark all competing pending offers as claimed
            competing = PortalNotification.objects.select_for_update().filter(
                order=order,
                role="driver",
                event_type="delivery_offer",
                metadata__offer_status="pending",
            ).exclude(pk=offer.pk)
            for other in competing:
                o_meta = dict(other.metadata or {})
                o_meta["offer_status"] = "claimed"
                other.metadata = o_meta
                other.is_read = True
                other.read_at = now
                other.save(update_fields=["metadata", "is_read", "read_at"])

            should_notify_admin_fallback = False

    if clean_action == "reject":
        if should_notify_admin_fallback:
            _notify_admin_dispatch_fallback(
                order,
                "dispatch_all_rejected",
                "All Nearby Drivers Rejected — Manual Assignment Needed",
                f"All offered nearby drivers rejected Order #{order.pk}. Please assign manually.",
            )
        return True, {
            "ok": True,
            "action": "reject",
            "message": f"Offer for Order #{order.pk} declined.",
        }, 200

    # Accepted: notify Admin & Customer
    for admin_user in _active_admin_users():
        create_notification(
            recipient=admin_user,
            role="admin",
            event_type="assignment_accepted",
            event_key=f"admin:u{admin_user.pk}:order:{order.pk}:dispatch_accepted:{partner.pk}",
            order=order,
            title="Driver Accepted Dispatch Offer",
            message=f"Order #{order.pk} was accepted by {partner.get_display_name()}.",
            action_url=f"/admin/orders/order/{order.pk}/change/",
            metadata={"order_id": order.pk, "partner_id": partner.pk},
        )
    notify_order_status_change(order, "Assigned", event_seq=f"dispatch{partner.pk}")
    return True, {
        "ok": True,
        "action": "accept",
        "message": f"Order #{order.pk} assigned to you! Proceed to pickup.",
        "redirect_url": f"/delivery/orders/{order.pk}/",
    }, 200


def get_active_offers_for_partner(partner: DeliveryPartner) -> list[dict]:
    """Return active, non-expired order offers for this partner (no customer PII)."""
    if not partner or not partner.is_active or partner.availability_status == "offline":
        return []
    check_and_handle_expired_offers()
    now = timezone.now()
    offers = (
        PortalNotification.objects.filter(
            recipient=partner.user,
            role="driver",
            event_type="delivery_offer",
            metadata__offer_status="pending",
            order__status="Packed",
        )
        .select_related("order")
        .order_by("-id")
    )
    results = []
    for n in offers:
        meta = n.metadata or {}
        exp_dt = _parse_iso_dt(meta.get("expires_at"))
        if exp_dt and exp_dt <= now:
            continue
        results.append({
            "notification_id": n.id,
            "order_id": n.order_id,
            "area": meta.get("area") or f"{n.order.city} ({n.order.pincode})",
            "distance_km": meta.get("distance_km"),
            "item_count": meta.get("item_count"),
            "expires_at": meta.get("expires_at"),
        })
    return results


def get_order_dispatch_summary(order: Order) -> dict:
    """Build dispatch status, offered drivers list, and final assigned driver for Admin."""
    check_and_handle_expired_offers(order)
    offers = list(
        PortalNotification.objects.filter(
            order=order,
            role="driver",
            event_type="delivery_offer",
        )
        .select_related("recipient")
        .order_by("id")
    )
    assignment = getattr(order, "delivery_assignment", None)
    offered_drivers = []
    pending_count = 0
    for off in offers:
        meta = off.metadata or {}
        st = meta.get("offer_status", "pending")
        if st == "pending":
            pending_count += 1
        offered_drivers.append({
            "partner_name": meta.get("partner_name") or off.recipient.username,
            "distance_km": meta.get("distance_km"),
            "status": st,
        })

    if assignment and assignment.status not in ("Rejected", "Cancelled"):
        dispatch_status = f"Assigned to {assignment.partner.get_display_name()} ({assignment.status})"
    elif pending_count > 0:
        dispatch_status = f"Offers Sent ({pending_count} pending response)"
    elif offers:
        dispatch_status = "No Driver Accepted (Expired / Rejected — Manual Assignment Needed)"
    elif order.status == "Packed":
        dispatch_status = "No Nearby Drivers Found (Manual Assignment Needed)"
    else:
        dispatch_status = f"Not Eligible ({order.status})"

    return {
        "dispatch_status": dispatch_status,
        "offered_drivers": offered_drivers,
        "assigned_partner": assignment.partner.get_display_name() if assignment else None,
    }


def get_store_pickup_context() -> dict:
    """Return configured Store address & Google Maps directions URL for driver pickup."""
    from accounts.serviceability import get_store_metadata

    meta = get_store_metadata()
    store_loc = get_configured_store_location()
    if store_loc:
        lat, lng = store_loc
        maps_url = (
            f"https://www.google.com/maps/dir/?api=1&destination={lat},{lng}&travelmode=two-wheeler"
        )
        has_coords = True
    else:
        maps_url = (
            f"https://www.google.com/maps/dir/?api=1&destination={quote_plus(meta['address'])}&travelmode=two-wheeler"
        )
        has_coords = False

    return {
        "store_name": meta["name"],
        "store_address": meta["address"],
        "store_pincode": meta["pincode"],
        "store_has_coordinates": has_coords,
        "store_google_maps_url": maps_url,
    }

import logging
import math
import sys
from decimal import Decimal

import requests
from django.conf import settings
from django.core.cache import cache
from django.core.exceptions import ValidationError
from django.utils import timezone

from accounts.models import validate_lat_lng_pair
from .models import DeliveryAssignment, DeliveryPartner

logger = logging.getLogger(__name__)

ACTIVE_DELIVERY_STATUSES = ("Assigned", "Accepted", "Picked Up", "Out for Delivery")
TERMINAL_DELIVERY_STATUSES = ("Delivered", "Cancelled", "Delivery Failed", "Rejected")
LOCATION_STALE_SECONDS = 180
STANDBY_GPS_TTL_SECONDS = 600
MAX_GPS_ACCURACY_METERS = 5000.0
AVERAGE_CITY_SPEED_KMH = 22.0
URBAN_ROAD_DETOUR_FACTOR = 1.3


def is_terminal_order_or_assignment(order, assignment=None) -> bool:
    if order and getattr(order, "status", "") in TERMINAL_DELIVERY_STATUSES:
        return True
    if assignment and getattr(assignment, "status", "") in TERMINAL_DELIVERY_STATUSES:
        return True
    return False


def partner_has_active_delivery(partner: DeliveryPartner) -> bool:
    if not partner or not partner.pk:
        return False
    return (
        DeliveryAssignment.objects.filter(
            partner=partner,
            status__in=ACTIVE_DELIVERY_STATUSES,
        )
        .exclude(order__status__in=TERMINAL_DELIVERY_STATUSES)
        .exists()
    )


def can_partner_share_location(partner: DeliveryPartner) -> tuple[bool, str]:
    """
    GPS sharing is strictly allowed only while the driver account is active,
    not offline, and assigned to at least one active non-terminal delivery.
    """
    if not partner or not partner.is_active:
        return False, "Your delivery partner account is inactive."
    if partner.availability_status == "offline":
        return False, "Live GPS sharing is disabled while your status is Offline."
    if not partner_has_active_delivery(partner):
        return False, "Live GPS sharing is only active when you have an assigned delivery."
    return True, ""


def stop_partner_location_sharing(partner: DeliveryPartner, clear_coords: bool = True) -> None:
    """Stop driver GPS sharing and optionally clear stored live coordinates & active ETAs."""
    if not partner or not partner.pk:
        return
    update_fields = ["is_sharing_location", "updated_at"]
    partner.is_sharing_location = False
    if clear_coords:
        partner.current_latitude = None
        partner.current_longitude = None
        partner.location_accuracy_meters = None
        partner.location_updated_at = None
        update_fields.extend([
            "current_latitude",
            "current_longitude",
            "location_accuracy_meters",
            "location_updated_at",
        ])
    partner.save(update_fields=update_fields)
    if partner.availability_status == "offline":
        clear_partner_standby_location(partner)


def _standby_cache_key(partner_id: int) -> str:
    return f"tc:driver:standby_gps:{partner_id}"


def clear_partner_standby_location(partner: DeliveryPartner) -> None:
    """Clear idle dispatch standby GPS check-in coordinates."""
    if partner and partner.pk:
        cache.delete(_standby_cache_key(partner.pk))


def set_partner_standby_location(
    partner: DeliveryPartner,
    raw_lat,
    raw_lng,
    raw_accuracy=None,
) -> tuple[bool, dict, int]:
    """
    Record standby dispatch GPS coordinates for an online driver without
    enabling customer-facing live order tracking until an order is assigned.
    """
    if not partner or not partner.is_active:
        return False, {"success": False, "error": "Your delivery partner account is inactive."}, 403
    if partner.availability_status == "offline":
        clear_partner_standby_location(partner)
        return False, {"success": False, "error": "Standby GPS is disabled while Offline."}, 403

    try:
        lat, lng = validate_lat_lng_pair(raw_lat, raw_lng)
    except ValidationError as exc:
        return False, {"success": False, "error": exc.messages[0]}, 400

    if lat is None or lng is None:
        return False, {"success": False, "error": "Both latitude and longitude are required."}, 400

    accuracy_val = None
    if raw_accuracy not in (None, ""):
        try:
            accuracy_val = float(raw_accuracy)
        except (TypeError, ValueError):
            accuracy_val = None
    if accuracy_val is not None and (accuracy_val < 0 or accuracy_val > MAX_GPS_ACCURACY_METERS):
        return False, {
            "success": False,
            "error": "GPS accuracy is too coarse. Move near a window or enable High Accuracy GPS.",
        }, 400

    now = timezone.now()
    cache.set(
        _standby_cache_key(partner.pk),
        {
            "lat": str(lat),
            "lng": str(lng),
            "accuracy_meters": accuracy_val,
            "updated_at": now.isoformat(),
        },
        timeout=STANDBY_GPS_TTL_SECONDS,
    )
    return True, {
        "success": True,
        "standby_active": True,
        "latitude": str(lat),
        "longitude": str(lng),
        "accuracy_meters": accuracy_val,
        "updated_at": now.isoformat(),
    }, 200


def get_partner_standby_location(partner: DeliveryPartner) -> dict | None:
    """Return fresh standby dispatch coordinates if available and unexpired."""
    if not partner or not partner.pk or not partner.is_active or partner.availability_status == "offline":
        return None
    cached = cache.get(_standby_cache_key(partner.pk))
    if not isinstance(cached, dict):
        return None
    try:
        lat = Decimal(str(cached["lat"]))
        lng = Decimal(str(cached["lng"]))
    except Exception:
        return None
    return {
        "lat": lat,
        "lng": lng,
        "accuracy_meters": cached.get("accuracy_meters"),
        "updated_at": cached.get("updated_at"),
    }


def stop_location_sharing_if_idle(partner: DeliveryPartner, clear_terminal_assignment: DeliveryAssignment | None = None) -> bool:
    """
    Stop sharing automatically whenever a driver goes offline or has no active deliveries left.
    Returns True if live sharing was shut down.
    """
    if clear_terminal_assignment is not None and clear_terminal_assignment.pk:
        clear_terminal_assignment.estimated_distance_km = None
        clear_terminal_assignment.estimated_eta_minutes = None
        clear_terminal_assignment.route_provider = ""
        clear_terminal_assignment.eta_updated_at = None
        clear_terminal_assignment.save(
            update_fields=[
                "estimated_distance_km",
                "estimated_eta_minutes",
                "route_provider",
                "eta_updated_at",
                "updated_at",
            ]
        )

    if partner and (partner.availability_status == "offline" or not partner_has_active_delivery(partner)):
        stop_partner_location_sharing(partner, clear_coords=True)
        return True
    return False


def haversine_km(lat1: float, lng1: float, lat2: float, lng2: float) -> float:
    r = 6371.0
    phi1, phi2 = math.radians(lat1), math.radians(lat2)
    dphi = math.radians(lat2 - lat1)
    dlambda = math.radians(lng2 - lng1)
    a = math.sin(dphi / 2.0) ** 2 + math.cos(phi1) * math.cos(phi2) * math.sin(dlambda / 2.0) ** 2
    return r * 2.0 * math.atan2(math.sqrt(a), math.sqrt(max(0.0, 1.0 - a)))


def compute_road_distance_and_eta(
    origin_lat: Decimal | float,
    origin_lng: Decimal | float,
    dest_lat: Decimal | float,
    dest_lng: Decimal | float,
) -> dict:
    """
    Compute road distance (km) and ETA (minutes) using free OpenStreetMap OSRM routing
    with short cache deduplication and automatic Haversine urban fallback if OSRM is unavailable.
    """
    o_lat, o_lng = float(origin_lat), float(origin_lng)
    d_lat, d_lng = float(dest_lat), float(dest_lng)

    cache_key = f"osrm_route:{o_lat:.4f},{o_lng:.4f}:{d_lat:.4f},{d_lng:.4f}"
    cached = cache.get(cache_key)
    if isinstance(cached, dict) and "distance_km" in cached:
        return cached

    osrm_base = str(getattr(settings, "OSRM_ROUTE_URL", "https://router.project-osrm.org") or "").rstrip("/")
    allow_live_network = bool(osrm_base) and (
        getattr(settings, "ENABLE_LIVE_OSRM_IN_TESTS", False) or "test" not in sys.argv
    )

    if allow_live_network:
        url = f"{osrm_base}/route/v1/driving/{o_lng:.6f},{o_lat:.6f};{d_lng:.6f},{d_lat:.6f}?overview=false"
        try:
            resp = requests.get(
                url,
                timeout=2.5,
                headers={"User-Agent": "TipsyCart-DeliveryTracking/1.0 (+https://tipsycart.in)"},
            )
            if resp.status_code == 200:
                payload = resp.json()
                routes = payload.get("routes") or []
                if payload.get("code") == "Ok" and routes:
                    dist_m = float(routes[0].get("distance") or 0.0)
                    dur_s = float(routes[0].get("duration") or 0.0)
                    distance_km = round(max(0.05, dist_m / 1000.0), 2)
                    eta_minutes = max(1, int(math.ceil(dur_s / 60.0)))
                    result = {
                        "distance_km": Decimal(f"{distance_km:.2f}"),
                        "eta_minutes": eta_minutes,
                        "route_provider": "osrm",
                    }
                    cache.set(cache_key, result, timeout=45)
                    return result
        except Exception as exc:
            logger.warning("OSRM routing unavailable, using Haversine fallback: %s", type(exc).__name__)

    straight_km = haversine_km(o_lat, o_lng, d_lat, d_lng)
    road_km = round(max(0.05, straight_km * URBAN_ROAD_DETOUR_FACTOR), 2)
    eta_minutes = max(2, int(math.ceil((road_km / AVERAGE_CITY_SPEED_KMH) * 60.0)))
    result = {
        "distance_km": Decimal(f"{road_km:.2f}"),
        "eta_minutes": eta_minutes,
        "route_provider": "haversine_fallback",
    }
    cache.set(cache_key, result, timeout=30)
    return result


def update_partner_location(
    partner: DeliveryPartner,
    raw_lat,
    raw_lng,
    raw_accuracy=None,
) -> tuple[bool, dict, int]:
    """
    Validate GPS update from an explicitly opted-in driver on an active delivery,
    update partner coordinates, and refresh distance/ETA on active assignments.
    """
    allowed, reason = can_partner_share_location(partner)
    if not allowed:
        stop_partner_location_sharing(partner, clear_coords=True)
        return False, {"success": False, "error": reason}, 403

    try:
        lat, lng = validate_lat_lng_pair(raw_lat, raw_lng)
        if lat is None or lng is None:
            return False, {"success": False, "error": "Both latitude and longitude are required."}, 400
    except ValidationError as exc:
        return False, {"success": False, "error": exc.messages[0]}, 400

    accuracy_val = None
    if raw_accuracy is not None and str(raw_accuracy).strip() != "":
        try:
            accuracy_val = float(raw_accuracy)
        except (TypeError, ValueError):
            return False, {"success": False, "error": "Invalid GPS accuracy value."}, 400
        if accuracy_val < 0 or accuracy_val > MAX_GPS_ACCURACY_METERS:
            return False, {
                "success": False,
                "error": "GPS accuracy is too coarse or invalid. Please move to an open area and retry.",
            }, 400

    now = timezone.now()
    partner.current_latitude = lat
    partner.current_longitude = lng
    partner.location_accuracy_meters = accuracy_val
    partner.location_updated_at = now
    partner.is_sharing_location = True
    partner.save(
        update_fields=[
            "current_latitude",
            "current_longitude",
            "location_accuracy_meters",
            "location_updated_at",
            "is_sharing_location",
            "updated_at",
        ]
    )

    active_assignments = list(
        DeliveryAssignment.objects.filter(
            partner=partner,
            status__in=ACTIVE_DELIVERY_STATUSES,
        )
        .exclude(order__status__in=TERMINAL_DELIVERY_STATUSES)
        .select_related("order")
    )

    assignment_summaries = []
    for asgn in active_assignments:
        order = asgn.order
        if order.has_valid_coordinates:
            route = compute_road_distance_and_eta(
                lat,
                lng,
                order.delivery_latitude,
                order.delivery_longitude,
            )
            asgn.estimated_distance_km = route["distance_km"]
            asgn.estimated_eta_minutes = route["eta_minutes"]
            asgn.route_provider = route["route_provider"]
            asgn.eta_updated_at = now
            asgn.save(
                update_fields=[
                    "estimated_distance_km",
                    "estimated_eta_minutes",
                    "route_provider",
                    "eta_updated_at",
                    "updated_at",
                ]
            )
            if asgn.status == "Out for Delivery" and asgn.estimated_distance_km is not None:
                from decimal import Decimal
                from orders.notifications import notify_driver_nearby

                if Decimal(str(asgn.estimated_distance_km)) <= Decimal("0.50"):
                    notify_driver_nearby(order, asgn.estimated_distance_km)
            assignment_summaries.append({
                "order_id": order.id,
                "distance_km": str(asgn.estimated_distance_km),
                "eta_minutes": asgn.estimated_eta_minutes,
                "route_provider": asgn.route_provider,
            })
        else:
            assignment_summaries.append({
                "order_id": order.id,
                "distance_km": None,
                "eta_minutes": None,
                "route_provider": "destination_coords_missing",
            })

    return True, {
        "success": True,
        "is_sharing_location": True,
        "latitude": str(partner.current_latitude),
        "longitude": str(partner.current_longitude),
        "accuracy_meters": partner.location_accuracy_meters,
        "location_updated_at": now.isoformat(),
        "assignments": assignment_summaries,
    }, 200


def is_user_authorized_for_order_tracking(user, order, assignment=None) -> tuple[bool, str]:
    """
    Strictly restrict tracking data to:
      1. The authenticated customer who owns the order
      2. The authenticated DeliveryPartner assigned to the order
      3. An authorized Django admin (is_staff / is_superuser)
    Returns `(authorized, role)`.
    """
    if not user or not getattr(user, "is_authenticated", False):
        return False, ""
    if getattr(user, "is_superuser", False) or getattr(user, "is_staff", False):
        return True, "admin"
    if order.user_id is not None and order.user_id == user.id:
        return True, "customer"
    if assignment is not None and assignment.partner_id and assignment.partner.user_id == user.id:
        return True, "driver"
    return False, ""


def get_store_summary() -> dict:
    """Return configured store metadata and coordinates using existing StoreSetting and settings."""
    from Homepage.models import StoreSetting
    from Homepage.seo_utils import PRIMARY_CITY, PRIMARY_STATE
    from accounts.serviceability import get_store_coordinates

    store_setting = StoreSetting.objects.first()
    store_name = (getattr(store_setting, "store_name", "") or "TipsyCart Store").strip()
    store_address = (
        getattr(store_setting, "store_address", "")
        or f"Geeta Nagar, {PRIMARY_CITY}, {PRIMARY_STATE}"
    ).strip()
    coords = get_store_coordinates()
    return {
        "name": store_name,
        "address": store_address,
        "latitude": float(coords[0]) if coords else None,
        "longitude": float(coords[1]) if coords else None,
    }


def build_order_tracking_payload(order, viewer_user) -> tuple[dict | None, int]:
    """
    Build live delivery tracking response safely without leaking unauthorized PII
    or stale/completed tracking coordinates.
    """
    assignment = getattr(order, "delivery_assignment", None)
    authorized, viewer_role = is_user_authorized_for_order_tracking(viewer_user, order, assignment)
    if not authorized:
        return {"success": False, "error": "You are not authorized to access tracking for this order."}, 403

    terminal = is_terminal_order_or_assignment(order, assignment)
    destination = None
    if order.has_valid_coordinates:
        destination = {
            "latitude": float(order.delivery_latitude),
            "longitude": float(order.delivery_longitude),
            "city": order.city,
            "pincode": order.pincode,
        }

    partner = assignment.partner if assignment else None
    now = timezone.now()
    driver_location = None
    is_stale = False
    tracking_active = False
    status_message = ""
    distance_km = None
    eta_minutes = None
    route_provider = ""

    if terminal:
        status_message = f"Live location sharing stopped because order status is {order.status}."
    elif not assignment or not partner:
        status_message = "Waiting for delivery partner assignment."
    elif partner.availability_status == "offline":
        status_message = "Delivery partner is currently offline."
    elif not partner.is_sharing_location or partner.current_latitude is None or partner.current_longitude is None:
        status_message = "Delivery partner has not started live GPS sharing yet."
    else:
        tracking_active = True
        updated_at = partner.location_updated_at
        age_seconds = int((now - updated_at).total_seconds()) if updated_at else LOCATION_STALE_SECONDS + 1
        is_stale = age_seconds > LOCATION_STALE_SECONDS
        driver_location = {
            "latitude": float(partner.current_latitude),
            "longitude": float(partner.current_longitude),
            "accuracy_meters": partner.location_accuracy_meters,
            "updated_at": updated_at.isoformat() if updated_at else None,
            "age_seconds": max(0, age_seconds),
            "stale": is_stale,
        }
        if order.has_valid_coordinates:
            if assignment.estimated_distance_km is None or assignment.estimated_eta_minutes is None:
                route = compute_road_distance_and_eta(
                    partner.current_latitude,
                    partner.current_longitude,
                    order.delivery_latitude,
                    order.delivery_longitude,
                )
                distance_km = float(route["distance_km"])
                eta_minutes = route["eta_minutes"]
                route_provider = route["route_provider"]
            else:
                distance_km = float(assignment.estimated_distance_km)
                eta_minutes = assignment.estimated_eta_minutes
                route_provider = assignment.route_provider or "osrm"

            if is_stale:
                status_message = "Driver GPS signal has not refreshed recently; displaying last known position."
            else:
                status_message = "Live delivery tracking active."
        else:
            if is_stale:
                status_message = "Driver GPS signal has not refreshed recently; destination map coordinates were not pinned."
            else:
                status_message = "Driver live location is active, but destination map coordinates were not pinned for this address."

    store_info = get_store_summary()

    from orders.photo_service import get_order_building_photo_url

    has_photo = bool(order.building_photo and not order.building_photo_deleted_at)
    photo_url = get_order_building_photo_url(order) if has_photo else ""

    rider_lat = driver_location["latitude"] if driver_location else None
    rider_lng = driver_location["longitude"] if driver_location else None
    dest_lat = destination["latitude"] if destination else None
    dest_lng = destination["longitude"] if destination else None

    google_maps_search_url = ""
    google_maps_directions_url = ""
    if rider_lat is not None and rider_lng is not None:
        google_maps_search_url = f"https://www.google.com/maps/search/?api=1&query={rider_lat},{rider_lng}"
        if dest_lat is not None and dest_lng is not None:
            google_maps_directions_url = (
                f"https://www.google.com/maps/dir/?api=1&origin={rider_lat},{rider_lng}"
                f"&destination={dest_lat},{dest_lng}&travelmode=driving"
            )
    elif dest_lat is not None and dest_lng is not None:
        google_maps_search_url = f"https://www.google.com/maps/search/?api=1&query={dest_lat},{dest_lng}"

    payload = {
        "success": True,
        "viewer_role": viewer_role,
        "order_id": order.id,
        "order_status": order.status,
        "assignment_status": assignment.status if assignment else None,
        "tracking_active": tracking_active,
        "is_terminal": terminal,
        "is_stale": is_stale,
        "status_message": status_message,
        "step_info": order.step_info,
        "eta_display": order.eta_display,
        "store": store_info,
        "destination": destination,
        "driver": (
            {
                "name": partner.get_display_name(),
                "phone": partner.phone or "",
                "vehicle_type": partner.get_vehicle_type_display(),
                "vehicle_number": partner.vehicle_number or "",
            }
            if partner and not terminal
            else None
        ),
        "driver_location": driver_location,
        "distance_km": distance_km,
        "eta_minutes": eta_minutes,
        "route_provider": route_provider,
        "google_maps_search_url": google_maps_search_url,
        "google_maps_directions_url": google_maps_directions_url,
        "rider_tip": str(order.rider_tip),
        "tip_released": order.tip_released,
        "address_label": order.address_label,
        "delivery_instructions": order.delivery_instructions,
        "has_building_photo": has_photo,
        "building_photo_url": photo_url,
    }
    return payload, 200

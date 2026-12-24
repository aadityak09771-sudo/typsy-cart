from django.conf import settings
from django.core.exceptions import ValidationError
import re

from accounts.models import validate_lat_lng_pair
from delivery.tracking_service import haversine_km

KANPUR_RESTRICTION_MESSAGE = (
    "Sorry! TipsyCart currently delivers only in selected areas of Kanpur."
)
MISSING_COORDINATES_MESSAGE = (
    "Please pin your delivery location on the map or share GPS so we can verify 10 km Kanpur delivery eligibility."
)
MANUAL_PIN_REQUIRED_MESSAGE = (
    "Please enter a valid 6-digit Kanpur PIN code (e.g. 208025) when GPS coordinates are unavailable."
)


def get_store_coordinates():
    """Return configured (latitude, longitude) floats for the store, or None if invalid/unset."""
    raw_lat = getattr(settings, "STORE_LATITUDE", None)
    raw_lng = getattr(settings, "STORE_LONGITUDE", None)
    try:
        lat, lng = validate_lat_lng_pair(raw_lat, raw_lng)
    except ValidationError:
        return None
    if lat is None or lng is None:
        return None
    return float(lat), float(lng)


def get_delivery_radius_km():
    """Return configured delivery radius in kilometers (default 10.0 km)."""
    try:
        radius = float(getattr(settings, "DELIVERY_RADIUS_KM", 10.0))
    except (TypeError, ValueError):
        radius = 10.0
    return max(0.0, radius)


def is_delivery_restriction_active():
    """Return True when Kanpur 10 km geofencing is active."""
    return bool(getattr(settings, "KANPUR_DELIVERY_RESTRICTION_ACTIVE", True))


def validate_delivery_coordinates(latitude, longitude):
    """
    Validate customer delivery coordinates against the configured store radius using Haversine distance.

    Returns (is_eligible: bool, error_message: str, distance_km: float | None).
    Never invents or approximates coordinates when missing or invalid.
    """
    try:
        lat, lng = validate_lat_lng_pair(latitude, longitude)
    except ValidationError as exc:
        if not is_delivery_restriction_active():
            return True, "", None
        return False, exc.messages[0], None

    store_coords = get_store_coordinates()
    if lat is None or lng is None:
        if not is_delivery_restriction_active():
            return True, "", None
        return False, MISSING_COORDINATES_MESSAGE, None

    if store_coords is None:
        if not is_delivery_restriction_active():
            return True, "", None
        return False, KANPUR_RESTRICTION_MESSAGE, None

    dist_km = haversine_km(store_coords[0], store_coords[1], float(lat), float(lng))
    rounded_km = round(dist_km, 2)

    if is_delivery_restriction_active() and dist_km > get_delivery_radius_km():
        return False, KANPUR_RESTRICTION_MESSAGE, rounded_km

    return True, "", rounded_km


def validate_manual_delivery_location(city, pincode, latitude=None, longitude=None):
    """
    Validate delivery serviceability using exact 10 km coordinate geofencing when
    coordinates are provided, or allow explicit manual Kanpur city + 6-digit 208xxx
    PIN code entry when GPS coordinates are unavailable (without fabricating coordinates).
    Returns `(is_eligible: bool, error_message: str, distance_km: float | None)`.
    """
    has_coords = latitude not in (None, "") or longitude not in (None, "")
    if has_coords:
        return validate_delivery_coordinates(latitude, longitude)

    if not is_delivery_restriction_active():
        return True, "", None

    clean_city = str(city or "").strip().lower()
    clean_pin = re.sub(r"\D", "", str(pincode or ""))
    if not clean_pin or len(clean_pin) != 6:
        return False, MANUAL_PIN_REQUIRED_MESSAGE, None
    if "kanpur" not in clean_city or not clean_pin.startswith("208"):
        return False, KANPUR_RESTRICTION_MESSAGE, None
    return True, "", None

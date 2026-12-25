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


DEFAULT_STORE_ADDRESS = "Geeta Nagar, Chhapeda Pulia, Kanpur, Uttar Pradesh, India - 208025"
LEGACY_PLACEHOLDER_STORE_ADDRESSES = {
    "",
    "kanpur, uttar pradesh, india - 208001",
    "kanpur, uttar pradesh, india",
}

VERIFIED_KANPUR_LOCALITIES = (
    {
        "id": "geeta-nagar",
        "name": "Geeta Nagar / Kakadeo",
        "area": "Geeta Nagar, Chhapeda Pulia",
        "pincode": "208025",
        "latitude": "26.483057",
        "longitude": "80.288212",
        "keywords": "geeta nagar chhapeda chapeda pulia kakadeo rawatpur sharda nagar",
        "verified": True,
    },
    {
        "id": "kakadeo",
        "name": "Kakadeo",
        "area": "Kakadeo",
        "pincode": "208025",
        "latitude": "26.479200",
        "longitude": "80.295200",
        "keywords": "kakadeo coaching mandi devki",
        "verified": True,
    },
    {
        "id": "sharda-nagar",
        "name": "Sharda Nagar",
        "area": "Sharda Nagar",
        "pincode": "208025",
        "latitude": "26.488200",
        "longitude": "80.284500",
        "keywords": "sharda nagar chhapera chhapeda pulia",
        "verified": True,
    },
    {
        "id": "swaroop-nagar",
        "name": "Swaroop Nagar",
        "area": "Swaroop Nagar",
        "pincode": "208002",
        "latitude": "26.472500",
        "longitude": "80.313000",
        "keywords": "swaroop nagar emerald motijheel",
        "verified": True,
    },
    {
        "id": "arya-nagar",
        "name": "Arya Nagar",
        "area": "Arya Nagar",
        "pincode": "208002",
        "latitude": "26.478500",
        "longitude": "80.317000",
        "keywords": "arya nagar khalasi line",
        "verified": True,
    },
    {
        "id": "gumti-5",
        "name": "Gumti No. 5",
        "area": "Gumti No. 5",
        "pincode": "208012",
        "latitude": "26.466000",
        "longitude": "80.310000",
        "keywords": "gumti no 5 darshan purwa",
        "verified": True,
    },
    {
        "id": "civil-lines",
        "name": "Civil Lines",
        "area": "Civil Lines",
        "pincode": "208001",
        "latitude": "26.469900",
        "longitude": "80.349000",
        "keywords": "civil lines mall road naveen market",
        "verified": True,
    },
    {
        "id": "kalyanpur",
        "name": "Kalyanpur",
        "area": "Kalyanpur",
        "pincode": "208017",
        "latitude": "26.501500",
        "longitude": "80.258000",
        "keywords": "kalyanpur iit kanpur indira nagar",
        "verified": True,
    },
    {
        "id": "rawatpur",
        "name": "Rawatpur",
        "area": "Rawatpur",
        "pincode": "208019",
        "latitude": "26.476500",
        "longitude": "80.303500",
        "keywords": "rawatpur gaon station",
        "verified": True,
    },
    {
        "id": "lajpat-nagar",
        "name": "Lajpat Nagar",
        "area": "Lajpat Nagar",
        "pincode": "208005",
        "latitude": "26.463800",
        "longitude": "80.306500",
        "keywords": "lajpat nagar pandu nagar",
        "verified": True,
    },
    {
        "id": "vijay-nagar",
        "name": "Vijay Nagar",
        "area": "Vijay Nagar",
        "pincode": "208005",
        "latitude": "26.466200",
        "longitude": "80.289500",
        "keywords": "vijay nagar fazalganj",
        "verified": True,
    },
    {
        "id": "tilak-nagar",
        "name": "Tilak Nagar",
        "area": "Tilak Nagar",
        "pincode": "208002",
        "latitude": "26.480500",
        "longitude": "80.323800",
        "keywords": "tilak nagar parwati bagla",
        "verified": True,
    },
    {
        "id": "nawabganj",
        "name": "Nawabganj",
        "area": "Nawabganj",
        "pincode": "208002",
        "latitude": "26.494500",
        "longitude": "80.310500",
        "keywords": "nawabganj azad nagar vishnupuri",
        "verified": True,
    },
    {
        "id": "govind-nagar",
        "name": "Govind Nagar",
        "area": "Govind Nagar",
        "pincode": "208006",
        "latitude": "26.453000",
        "longitude": "80.308000",
        "keywords": "govind nagar ranjit nagar",
        "verified": True,
    },
    {
        "id": "kidwai-nagar",
        "name": "Kidwai Nagar",
        "area": "Kidwai Nagar",
        "pincode": "208011",
        "latitude": "26.438500",
        "longitude": "80.326000",
        "keywords": "kidwai nagar saket nagar",
        "verified": True,
    },
    {
        "id": "barra",
        "name": "Barra",
        "area": "Barra",
        "pincode": "208027",
        "latitude": "26.425500",
        "longitude": "80.288500",
        "keywords": "barra world bank karrahi",
        "verified": True,
    },
)


def resolve_store_address(raw_address: str = "") -> str:
    """
    Resolve store address from StoreSetting while replacing unverified legacy
    208001 placeholders with the verified Geeta Nagar / Chhapeda Pulia address (208025).
    """
    candidate = str(raw_address or "").strip()
    configured_default = str(getattr(settings, "STORE_ADDRESS", DEFAULT_STORE_ADDRESS) or DEFAULT_STORE_ADDRESS).strip()
    if candidate.lower() in LEGACY_PLACEHOLDER_STORE_ADDRESSES:
        return configured_default
    return candidate


def get_store_metadata() -> dict:
    """Single source of truth for store identity, verified PIN (208025), and GPS coordinates."""
    from Homepage.models import StoreSetting

    store_setting = None
    try:
        store_setting = StoreSetting.objects.first()
    except Exception:
        store_setting = None

    store_name = (
        getattr(store_setting, "store_name", "")
        or getattr(settings, "STORE_NAME", "TipsyCart Store")
        or "TipsyCart Store"
    ).strip()
    raw_address = getattr(store_setting, "store_address", "") if store_setting else ""
    store_address = resolve_store_address(raw_address)
    pin_match = re.search(r"\b(208\d{3})\b", store_address)
    store_pincode = (
        pin_match.group(1)
        if pin_match
        else (str(getattr(settings, "STORE_PINCODE", "208025") or "208025").strip())
    )
    coords = get_store_coordinates()
    return {
        "name": store_name,
        "address": store_address,
        "pincode": store_pincode,
        "city": "Kanpur",
        "state": "Uttar Pradesh",
        "latitude": float(coords[0]) if coords else None,
        "longitude": float(coords[1]) if coords else None,
        "delivery_radius_km": get_delivery_radius_km(),
        "restriction_active": is_delivery_restriction_active(),
    }


def calculate_distance_and_serviceability(latitude=None, longitude=None, *, city=None, pincode=None) -> dict:
    """
    Centralized backend distance + 10 km radius serviceability calculation.
    Distinguishes straight-line Haversine distance from approximate urban road distance.
    """
    from delivery.tracking_service import URBAN_ROAD_DETOUR_FACTOR

    has_coords = latitude not in (None, "") or longitude not in (None, "")
    if has_coords:
        ok, err_msg, straight_km = validate_delivery_coordinates(latitude, longitude)
        distance_type = "straight_line_haversine"
    else:
        ok, err_msg, straight_km = validate_manual_delivery_location(city, pincode, None, None)
        distance_type = "manual_kanpur_pin"

    est_road_km = (
        round(straight_km * URBAN_ROAD_DETOUR_FACTOR, 2)
        if straight_km is not None
        else None
    )
    return {
        "serviceable": bool(ok),
        "error": err_msg or "",
        "distance_km": straight_km,
        "straight_line_distance_km": straight_km,
        "estimated_road_distance_km": est_road_km,
        "distance_type": distance_type,
        "road_distance_is_estimate": True,
        "delivery_radius_km": get_delivery_radius_km(),
        "restriction_active": is_delivery_restriction_active(),
    }


def get_location_config_payload() -> dict:
    """Canonical public configuration payload consumed by both website and Expo app."""
    meta = get_store_metadata()
    return {
        "success": True,
        "store": meta,
        "delivery_radius_km": meta["delivery_radius_km"],
        "restriction_active": meta["restriction_active"],
        "localities": [dict(item) for item in VERIFIED_KANPUR_LOCALITIES],
    }

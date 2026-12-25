import re

from django.core.exceptions import ValidationError
from django.db import transaction
from django.http import JsonResponse
from django.shortcuts import get_object_or_404
from django.views.decorators.http import require_POST
from rest_framework import status
from rest_framework.authentication import SessionAuthentication, TokenAuthentication
from rest_framework.decorators import api_view, authentication_classes, permission_classes
from rest_framework.permissions import AllowAny, IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from accounts.models import CustomerAddress, validate_lat_lng_pair


def _format_location_display(address_line: str, city: str, pincode: str) -> str:
    clean_city = (city or "Kanpur").strip()
    clean_pin = (pincode or "").strip()
    first_seg = ""
    for raw_part in (address_line or "").split(","):
        candidate = raw_part.strip()
        if candidate and candidate.lower() != clean_city.lower():
            first_seg = candidate[:28]
            break
    if first_seg and clean_pin:
        return f"{first_seg}, {clean_pin}"
    if first_seg:
        return f"{first_seg}, {clean_city}"
    return f"{clean_city} {clean_pin}".strip() if clean_pin else clean_city


def serialize_address(addr: CustomerAddress) -> dict:
    lbl = addr.label or "Home"
    display_lbl = "House" if lbl in ("Home", "House") else ("Office" if lbl in ("Work", "Office") else lbl)
    return {
        "id": addr.id,
        "label": addr.label,
        "address_type_display": display_lbl,
        "full_name": addr.full_name,
        "phone": addr.phone,
        "house_flat_number": addr.house_flat_number or "",
        "floor_number": addr.floor_number or "",
        "building_street": addr.building_street or "",
        "area_locality": addr.area_locality or "",
        "address_line": addr.address_line,
        "landmark": addr.landmark or "",
        "delivery_instructions": addr.delivery_instructions or "",
        "city": addr.city,
        "state": addr.state,
        "pincode": addr.pincode,
        "latitude": str(addr.latitude) if addr.latitude is not None else None,
        "longitude": str(addr.longitude) if addr.longitude is not None else None,
        "is_default": addr.is_default,
        "short_display": addr.short_display,
        "updated_at": addr.updated_at.isoformat(),
    }


def _compose_structured_address_line(
    *,
    house_flat: str = "",
    floor_no: str = "",
    building_street: str = "",
    area_locality: str = "",
    fallback_line: str = "",
) -> str:
    if fallback_line:
        return fallback_line
    floor_part = f"Floor {floor_no}" if floor_no and "floor" not in floor_no.lower() else floor_no
    parts = [p.strip() for p in (house_flat, floor_part, building_street, area_locality) if p and p.strip()]
    return ", ".join(dict.fromkeys(parts))[:255]


def _validate_address_payload(data: dict, partial: bool = False, existing_addr=None):
    cleaned = {}
    for opt_field, max_len in (
        ("house_flat_number", 100),
        ("floor_number", 50),
        ("building_street", 200),
        ("area_locality", 150),
        ("delivery_instructions", 255),
    ):
        if opt_field in data:
            cleaned[opt_field] = str(data.get(opt_field) or "").strip()[:max_len]

    has_structured_parts = any(
        cleaned.get(k) or (existing_addr and getattr(existing_addr, k, ""))
        for k in ("house_flat_number", "building_street", "area_locality")
    )

    if "address_line" in data:
        raw_addr = str(data.get("address_line") or "").strip()
        if not raw_addr and has_structured_parts:
            raw_addr = _compose_structured_address_line(
                house_flat=cleaned.get("house_flat_number", existing_addr.house_flat_number if existing_addr else ""),
                floor_no=cleaned.get("floor_number", existing_addr.floor_number if existing_addr else ""),
                building_street=cleaned.get("building_street", existing_addr.building_street if existing_addr else ""),
                area_locality=cleaned.get("area_locality", existing_addr.area_locality if existing_addr else ""),
            )
        if not raw_addr:
            return None, "Address Line is required."
        cleaned["address_line"] = raw_addr[:255]
    elif not partial:
        composed = _compose_structured_address_line(
            house_flat=cleaned.get("house_flat_number", ""),
            floor_no=cleaned.get("floor_number", ""),
            building_street=cleaned.get("building_street", ""),
            area_locality=cleaned.get("area_locality", ""),
        )
        if not composed:
            return None, "Address Line is required."
        cleaned["address_line"] = composed

    required = ("full_name", "phone", "city", "state", "pincode")

    for field in required:
        if field in data:
            val = str(data.get(field) or "").strip()
            if not val:
                return None, f"{field.replace('_', ' ').title()} is required."
            cleaned[field] = val
        elif not partial:
            return None, f"{field.replace('_', ' ').title()} is required."

    if "phone" in cleaned and not re.fullmatch(r"[0-9]{10}", cleaned["phone"]):
        return None, "Enter a valid 10-digit phone number."
    if "pincode" in cleaned and not re.fullmatch(r"[0-9]{6}", cleaned["pincode"]):
        return None, "Enter a valid 6-digit PIN code."
    if "label" in data:
        lbl = str(data.get("label") or "Home").strip()
        cleaned["label"] = lbl if lbl in ("Home", "Work", "House", "Office", "Other") else "Other"
    elif not partial:
        cleaned["label"] = "Home"
    if "landmark" in data:
        cleaned["landmark"] = str(data.get("landmark") or "").strip()[:150]

    if "latitude" in data or "longitude" in data:
        try:
            lat, lng = validate_lat_lng_pair(data.get("latitude"), data.get("longitude"))
        except ValidationError as exc:
            return None, exc.messages[0]
        cleaned["latitude"] = lat
        cleaned["longitude"] = lng

    if not partial or "latitude" in cleaned or "longitude" in cleaned or "city" in cleaned or "pincode" in cleaned:
        from accounts.serviceability import validate_manual_delivery_location

        eff_city = cleaned.get("city", existing_addr.city if existing_addr else "")
        eff_pin = cleaned.get("pincode", existing_addr.pincode if existing_addr else "")
        eff_lat = cleaned["latitude"] if "latitude" in cleaned else (existing_addr.latitude if existing_addr else None)
        eff_lng = cleaned["longitude"] if "longitude" in cleaned else (existing_addr.longitude if existing_addr else None)
        ok, err_msg, _ = validate_manual_delivery_location(eff_city, eff_pin, eff_lat, eff_lng)
        if not ok:
            return None, err_msg

    if "is_default" in data:
        raw_def = data.get("is_default")
        cleaned["is_default"] = (
            raw_def if isinstance(raw_def, bool) else str(raw_def).lower() in ("true", "1", "on")
        )

    return cleaned, None


class CustomerAddressListCreateAPIView(APIView):
    authentication_classes = [TokenAuthentication, SessionAuthentication]
    permission_classes = [IsAuthenticated]

    def get(self, request):
        addresses = CustomerAddress.objects.filter(user=request.user).order_by("-is_default", "-updated_at")
        return Response({
            "success": True,
            "addresses": [serialize_address(a) for a in addresses],
        })

    def post(self, request):
        cleaned, err = _validate_address_payload(request.data, partial=False)
        if err:
            return Response({"success": False, "error": err}, status=status.HTTP_400_BAD_REQUEST)

        with transaction.atomic():
            if cleaned.get("is_default") or not CustomerAddress.objects.filter(user=request.user).exists():
                CustomerAddress.objects.filter(user=request.user, is_default=True).update(is_default=False)
                cleaned["is_default"] = True

            addr = CustomerAddress.objects.create(user=request.user, **cleaned)
        return Response({
            "success": True,
            "address": serialize_address(addr),
        }, status=status.HTTP_201_CREATED)


class CustomerAddressDetailAPIView(APIView):
    authentication_classes = [TokenAuthentication, SessionAuthentication]
    permission_classes = [IsAuthenticated]

    def get(self, request, address_id):
        addr = get_object_or_404(CustomerAddress, pk=address_id, user=request.user)
        return Response({"success": True, "address": serialize_address(addr)})

    def patch(self, request, address_id):
        addr = get_object_or_404(CustomerAddress, pk=address_id, user=request.user)
        cleaned, err = _validate_address_payload(request.data, partial=True, existing_addr=addr)
        if err:
            return Response({"success": False, "error": err}, status=status.HTTP_400_BAD_REQUEST)

        with transaction.atomic():
            if cleaned.get("is_default"):
                CustomerAddress.objects.filter(user=request.user, is_default=True).exclude(pk=addr.pk).update(is_default=False)
            for k, v in cleaned.items():
                setattr(addr, k, v)
            addr.save()
        return Response({"success": True, "address": serialize_address(addr)})

    def delete(self, request, address_id):
        addr = get_object_or_404(CustomerAddress, pk=address_id, user=request.user)
        was_default = addr.is_default
        addr.delete()
        if was_default:
            nxt = CustomerAddress.objects.filter(user=request.user).first()
            if nxt:
                nxt.is_default = True
                nxt.save(update_fields=["is_default"])
        return Response({"success": True})


class CustomerAddressSetDefaultAPIView(APIView):
    authentication_classes = [TokenAuthentication, SessionAuthentication]
    permission_classes = [IsAuthenticated]

    def post(self, request, address_id):
        addr = get_object_or_404(CustomerAddress, pk=address_id, user=request.user)
        with transaction.atomic():
            CustomerAddress.objects.filter(user=request.user, is_default=True).exclude(pk=addr.pk).update(is_default=False)
            addr.is_default = True
            addr.save(update_fields=["is_default", "updated_at"])
        return Response({"success": True, "address": serialize_address(addr)})


@api_view(["GET"])
@authentication_classes([])
@permission_classes([AllowAny])
def location_config_api(request):
    """Public single-source-of-truth store metadata, 10 km radius, and verified Kanpur localities."""
    from accounts.serviceability import get_location_config_payload

    return JsonResponse(get_location_config_payload())


@api_view(["GET", "POST"])
@authentication_classes([])
@permission_classes([AllowAny])
def check_delivery_serviceability_api(request):
    """Validate distance & 10 km Kanpur delivery eligibility using centralized Django rules."""
    from accounts.serviceability import calculate_distance_and_serviceability, get_store_metadata

    payload = request.data if (request.method == "POST" and isinstance(request.data, dict)) else request.GET
    raw_lat = payload.get("latitude") if "latitude" in payload else payload.get("lat")
    raw_lng = payload.get("longitude") if "longitude" in payload else payload.get("lng")
    city = str(payload.get("city") or "Kanpur").strip()[:100]
    pincode = str(payload.get("pincode") or "").strip()[:10]

    result = calculate_distance_and_serviceability(raw_lat, raw_lng, city=city, pincode=pincode)
    store = get_store_metadata()
    response_body = {
        "success": True,
        "store": store,
        **result,
    }
    return JsonResponse(response_body, status=200 if result["serviceable"] else 400)


@api_view(["POST"])
@authentication_classes([TokenAuthentication, SessionAuthentication])
@permission_classes([AllowAny])
def select_delivery_location(request):
    """
    Persist active storefront delivery location (area/city/pincode/coordinates or own saved address)
    in session without exposing customer PII across sessions. Supports Token and Session auth.
    """
    from accounts.serviceability import (
        MISSING_COORDINATES_MESSAGE,
        calculate_distance_and_serviceability,
        get_store_metadata,
    )

    data = request.data
    if not isinstance(data, dict):
        return JsonResponse({"success": False, "error": "Invalid request format."}, status=400)

    raw_request = getattr(request, "_request", request)
    store_meta = get_store_metadata()

    address_id = data.get("address_id")
    if address_id:
        if not request.user.is_authenticated:
            return JsonResponse({"success": False, "error": "Authentication required for saved addresses."}, status=401)
        addr = get_object_or_404(CustomerAddress, pk=address_id, user=request.user)
        svc = calculate_distance_and_serviceability(
            addr.latitude,
            addr.longitude,
            city=addr.city,
            pincode=addr.pincode,
        )
        if not svc["serviceable"]:
            return JsonResponse(
                {
                    "success": False,
                    "serviceable": False,
                    "error": svc["error"],
                    "distance_km": svc["distance_km"],
                    "straight_line_distance_km": svc["straight_line_distance_km"],
                    "estimated_road_distance_km": svc["estimated_road_distance_km"],
                    "distance_type": svc["distance_type"],
                    "delivery_radius_km": svc["delivery_radius_km"],
                    "store": store_meta,
                },
                status=400,
            )
        loc_payload = {
            "address_id": addr.id,
            "label": addr.label,
            "full_name": addr.full_name,
            "phone": addr.phone,
            "house_flat_number": addr.house_flat_number or "",
            "floor_number": addr.floor_number or "",
            "building_street": addr.building_street or "",
            "area_locality": addr.area_locality or "",
            "delivery_instructions": addr.delivery_instructions or "",
            "address_line": addr.address_line,
            "landmark": addr.landmark or "",
            "city": addr.city,
            "state": addr.state,
            "pincode": addr.pincode,
            "latitude": str(addr.latitude) if addr.latitude is not None else "",
            "longitude": str(addr.longitude) if addr.longitude is not None else "",
            "distance_km": svc["distance_km"],
            "straight_line_distance_km": svc["straight_line_distance_km"],
            "estimated_road_distance_km": svc["estimated_road_distance_km"],
            "distance_type": svc["distance_type"],
            "display": _format_location_display(addr.address_line, addr.city, addr.pincode),
        }
        raw_request.session["tipsycart_delivery_location"] = loc_payload
        return JsonResponse({
            "success": True,
            "serviceable": True,
            "distance_km": svc["distance_km"],
            "straight_line_distance_km": svc["straight_line_distance_km"],
            "estimated_road_distance_km": svc["estimated_road_distance_km"],
            "distance_type": svc["distance_type"],
            "delivery_radius_km": svc["delivery_radius_km"],
            "store": store_meta,
            "location": loc_payload,
        })

    city = str(data.get("city") or "Kanpur").strip()[:100]
    state = str(data.get("state") or "Uttar Pradesh").strip()[:100]
    pincode = str(data.get("pincode") or "").strip()[:10]
    if pincode and not re.fullmatch(r"[0-9]{6}", pincode):
        return JsonResponse({"success": False, "serviceable": False, "error": "Enter a valid 6-digit PIN code."}, status=400)

    try:
        lat, lng = validate_lat_lng_pair(data.get("latitude"), data.get("longitude"))
    except ValidationError as exc:
        return JsonResponse({"success": False, "serviceable": False, "error": exc.messages[0]}, status=400)

    manual_street = str(
        data.get("address_line") or data.get("building_street") or data.get("area_locality") or ""
    ).strip()
    if (lat is None or lng is None) and not manual_street:
        return JsonResponse(
            {"success": False, "serviceable": False, "error": MISSING_COORDINATES_MESSAGE, "distance_km": None},
            status=400,
        )

    svc = calculate_distance_and_serviceability(lat, lng, city=city, pincode=pincode)
    if not svc["serviceable"]:
        return JsonResponse(
            {
                "success": False,
                "serviceable": False,
                "error": svc["error"],
                "distance_km": svc["distance_km"],
                "straight_line_distance_km": svc["straight_line_distance_km"],
                "estimated_road_distance_km": svc["estimated_road_distance_km"],
                "distance_type": svc["distance_type"],
                "delivery_radius_km": svc["delivery_radius_km"],
                "store": store_meta,
            },
            status=400,
        )

    loc_payload = {
        "address_id": None,
        "label": str(data.get("label") or "Selected Location").strip()[:40],
        "full_name": str(data.get("full_name") or "").strip()[:150],
        "phone": str(data.get("phone") or "").strip()[:15],
        "house_flat_number": str(data.get("house_flat_number") or "").strip()[:120],
        "floor_number": str(data.get("floor_number") or "").strip()[:60],
        "building_street": str(data.get("building_street") or "").strip()[:180],
        "area_locality": str(data.get("area_locality") or "").strip()[:180],
        "delivery_instructions": str(data.get("delivery_instructions") or "").strip()[:250],
        "address_line": str(data.get("address_line") or "").strip()[:255],
        "landmark": str(data.get("landmark") or "").strip()[:150],
        "city": city,
        "state": state,
        "pincode": pincode,
        "latitude": str(lat) if lat is not None else "",
        "longitude": str(lng) if lng is not None else "",
        "distance_km": svc["distance_km"],
        "straight_line_distance_km": svc["straight_line_distance_km"],
        "estimated_road_distance_km": svc["estimated_road_distance_km"],
        "distance_type": svc["distance_type"],
        "display": _format_location_display(
            str(data.get("address_line") or "").strip(),
            city,
            pincode,
        ),
    }
    raw_request.session["tipsycart_delivery_location"] = loc_payload
    return JsonResponse({
        "success": True,
        "serviceable": True,
        "distance_km": svc["distance_km"],
        "straight_line_distance_km": svc["straight_line_distance_km"],
        "estimated_road_distance_km": svc["estimated_road_distance_km"],
        "distance_type": svc["distance_type"],
        "delivery_radius_km": svc["delivery_radius_km"],
        "store": store_meta,
        "location": loc_payload,
    })


def reverse_geocode_location(request):
    """
    Configurable, cached server-side reverse geocoding endpoint.
    Validates coordinates and returns readable address components when available,
    falling back gracefully so manual entry & GPS pin always succeed.
    """
    import requests
    from django.conf import settings
    from django.core.cache import cache

    if request.method != "GET":
        return JsonResponse({"success": False, "error": "Method not allowed."}, status=405)

    try:
        lat, lng = validate_lat_lng_pair(request.GET.get("lat"), request.GET.get("lng"))
    except ValidationError as exc:
        return JsonResponse({"success": False, "error": exc.messages[0]}, status=400)

    if lat is None or lng is None:
        return JsonResponse({"success": False, "error": "Both lat and lng are required."}, status=400)

    fresh = str(request.GET.get("fresh") or "").strip().lower() in ("1", "true", "yes")
    cache_key = f"tc_revgeo_v2_{round(float(lat), 5)}_{round(float(lng), 5)}"
    cached = None if fresh else cache.get(cache_key)
    from accounts.serviceability import calculate_distance_and_serviceability

    store_distance = calculate_distance_and_serviceability(lat, lng)
    if cached is not None:
        return JsonResponse({**cached, "store_distance": store_distance})

    provider = getattr(settings, "GEOCODING_PROVIDER", "nominatim")
    api_key = getattr(settings, "GEOCODING_API_KEY", "")
    user_agent = getattr(settings, "GEOCODING_USER_AGENT", "TipsyCart/1.0 (+https://tipsycart.in)")

    parsed = {
        "display_name": "",
        "address_line": "",
        "locality": "",
        "city": "",
        "state": "",
        "pincode": "",
    }
    available = False

    try:
        if provider == "disabled":
            pass
        elif provider == "locationiq" and api_key:
            resp = requests.get(
                "https://us1.locationiq.com/v1/reverse",
                params={"key": api_key, "lat": str(lat), "lon": str(lng), "format": "json"},
                headers={"User-Agent": user_agent},
                timeout=4,
            )
            if resp.ok:
                j = resp.json()
                addr = j.get("address") or {}
                parsed = _extract_geo_fields(j.get("display_name", ""), addr, float(lat), float(lng))
                available = True
        elif provider == "opencage" and api_key:
            resp = requests.get(
                "https://api.opencagedata.com/geocode/v1/json",
                params={"key": api_key, "q": f"{lat},{lng}", "no_annotations": 1},
                headers={"User-Agent": user_agent},
                timeout=4,
            )
            if resp.ok:
                results = (resp.json() or {}).get("results") or []
                if results:
                    r0 = results[0]
                    parsed = _extract_geo_fields(r0.get("formatted", ""), r0.get("components") or {}, float(lat), float(lng))
                    available = True
        else:
            resp = requests.get(
                "https://nominatim.openstreetmap.org/reverse",
                params={"lat": str(lat), "lon": str(lng), "format": "jsonv2", "addressdetails": 1, "zoom": 18},
                headers={"User-Agent": user_agent, "Accept-Language": "en"},
                timeout=5,
            )
            if resp.ok:
                j = resp.json()
                addr = j.get("address") or {}
                parsed = _extract_geo_fields(j.get("display_name", ""), addr, float(lat), float(lng))
                available = bool(parsed.get("city") or parsed.get("locality") or parsed.get("address_line") or parsed.get("pincode"))
    except Exception:
        available = False

    payload = {
        "success": True,
        "available": available,
        "provider": provider,
        "latitude": str(lat),
        "longitude": str(lng),
        "address": parsed,
        "store_distance": store_distance,
    }
    if available:
        cache.set(cache_key, payload, timeout=86400)
    return JsonResponse(payload)


def _extract_geo_fields(display_name: str, addr: dict, lat: float | None = None, lng: float | None = None) -> dict:
    from accounts.serviceability import get_store_coordinates
    from delivery.tracking_service import haversine_km

    # Detect whether coordinates sit inside the Geeta Nagar core (~1.8 km around store)
    # where coarse OSM ward/suburb polygons sometimes mislabel pins as "Armapur".
    near_geeta_nagar_core = False
    if lat is not None and lng is not None:
        store_coords = get_store_coordinates()
        if store_coords is not None:
            near_geeta_nagar_core = haversine_km(store_coords[0], store_coords[1], lat, lng) <= 1.8

    raw_neighbourhood = (
        addr.get("neighbourhood")
        or addr.get("residential")
        or addr.get("quarter")
        or addr.get("hamlet")
        or ""
    ).strip()
    raw_suburb = (addr.get("suburb") or addr.get("town") or addr.get("city_district") or "").strip()
    road = (addr.get("road") or "").strip()

    if near_geeta_nagar_core:
        if "armapur" in raw_neighbourhood.lower():
            raw_neighbourhood = ""
        if "armapur" in raw_suburb.lower():
            raw_suburb = ""

    locality = raw_neighbourhood or raw_suburb or road or ("Geeta Nagar" if near_geeta_nagar_core else "")
    city = (addr.get("city") or addr.get("town") or addr.get("village") or addr.get("state_district") or "").strip()
    if not city and near_geeta_nagar_core:
        city = "Kanpur"

    area = ""
    if raw_suburb and raw_suburb.lower() != locality.lower() and raw_suburb.lower() != city.lower():
        if "district" not in raw_suburb.lower():
            area = raw_suburb

    house = (addr.get("house_number") or "").strip()
    parts = [p for p in (house, road, locality, area) if p]
    dedup_parts = list(dict.fromkeys(parts))
    state = (addr.get("state") or "").strip()
    raw_pin = re.sub(r"\D", "", str(addr.get("postcode") or ""))
    pincode = raw_pin if len(raw_pin) == 6 else ""
    readable_parts = list(dict.fromkeys(p for p in (locality, area, city, state) if p))
    readable = ", ".join(readable_parts)
    if pincode and readable:
        readable = f"{readable} - {pincode}"
    return {
        "display_name": str(readable or display_name or "")[:240],
        "address_line": ", ".join(dedup_parts)[:220],
        "locality": str(locality)[:120],
        "area": str(area)[:120],
        "city": str(city)[:100],
        "state": str(state)[:100],
        "pincode": pincode,
    }

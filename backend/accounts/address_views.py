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
    return {
        "id": addr.id,
        "label": addr.label,
        "full_name": addr.full_name,
        "phone": addr.phone,
        "address_line": addr.address_line,
        "landmark": addr.landmark or "",
        "city": addr.city,
        "state": addr.state,
        "pincode": addr.pincode,
        "latitude": str(addr.latitude) if addr.latitude is not None else None,
        "longitude": str(addr.longitude) if addr.longitude is not None else None,
        "is_default": addr.is_default,
        "short_display": addr.short_display,
        "updated_at": addr.updated_at.isoformat(),
    }


def _validate_address_payload(data: dict, partial: bool = False):
    cleaned = {}
    required = ("full_name", "phone", "address_line", "city", "state", "pincode")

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
        cleaned["label"] = lbl if lbl in ("Home", "Work", "Other") else "Other"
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

    if not partial or "latitude" in cleaned or "longitude" in cleaned:
        from accounts.serviceability import validate_delivery_coordinates

        ok, err_msg, _ = validate_delivery_coordinates(
            cleaned.get("latitude"),
            cleaned.get("longitude"),
        )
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
        cleaned, err = _validate_address_payload(request.data, partial=True)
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


@api_view(["POST"])
@authentication_classes([TokenAuthentication, SessionAuthentication])
@permission_classes([AllowAny])
def select_delivery_location(request):
    """
    Persist active storefront delivery location (area/city/pincode/coordinates or own saved address)
    in session without exposing customer PII across sessions. Supports Token and Session auth.
    """
    data = request.data
    if not isinstance(data, dict):
        return JsonResponse({"success": False, "error": "Invalid request format."}, status=400)

    raw_request = getattr(request, "_request", request)

    address_id = data.get("address_id")
    if address_id:
        if not request.user.is_authenticated:
            return JsonResponse({"success": False, "error": "Authentication required for saved addresses."}, status=401)
        addr = get_object_or_404(CustomerAddress, pk=address_id, user=request.user)
        from accounts.serviceability import validate_delivery_coordinates

        ok, err_msg, dist_km = validate_delivery_coordinates(addr.latitude, addr.longitude)
        if not ok:
            return JsonResponse(
                {"success": False, "serviceable": False, "error": err_msg, "distance_km": dist_km},
                status=400,
            )
        loc_payload = {
            "address_id": addr.id,
            "label": addr.label,
            "full_name": addr.full_name,
            "phone": addr.phone,
            "address_line": addr.address_line,
            "city": addr.city,
            "state": addr.state,
            "pincode": addr.pincode,
            "latitude": str(addr.latitude) if addr.latitude is not None else "",
            "longitude": str(addr.longitude) if addr.longitude is not None else "",
            "distance_km": dist_km,
            "display": _format_location_display(addr.address_line, addr.city, addr.pincode),
        }
        raw_request.session["tipsycart_delivery_location"] = loc_payload
        return JsonResponse({"success": True, "serviceable": True, "distance_km": dist_km, "location": loc_payload})

    city = str(data.get("city") or "Kanpur").strip()[:100]
    state = str(data.get("state") or "Uttar Pradesh").strip()[:100]
    pincode = str(data.get("pincode") or "").strip()[:10]
    if pincode and not re.fullmatch(r"[0-9]{6}", pincode):
        return JsonResponse({"success": False, "serviceable": False, "error": "Enter a valid 6-digit PIN code."}, status=400)

    try:
        lat, lng = validate_lat_lng_pair(data.get("latitude"), data.get("longitude"))
    except ValidationError as exc:
        return JsonResponse({"success": False, "serviceable": False, "error": exc.messages[0]}, status=400)

    from accounts.serviceability import validate_delivery_coordinates

    ok, err_msg, dist_km = validate_delivery_coordinates(lat, lng)
    if not ok:
        return JsonResponse(
            {"success": False, "serviceable": False, "error": err_msg, "distance_km": dist_km},
            status=400,
        )

    loc_payload = {
        "address_id": None,
        "label": str(data.get("label") or "Selected Location").strip()[:40],
        "full_name": str(data.get("full_name") or "").strip()[:150],
        "phone": str(data.get("phone") or "").strip()[:15],
        "address_line": str(data.get("address_line") or "").strip()[:255],
        "city": city,
        "state": state,
        "pincode": pincode,
        "latitude": str(lat) if lat is not None else "",
        "longitude": str(lng) if lng is not None else "",
        "distance_km": dist_km,
        "display": _format_location_display(
            str(data.get("address_line") or "").strip(),
            city,
            pincode,
        ),
    }
    raw_request.session["tipsycart_delivery_location"] = loc_payload
    return JsonResponse({"success": True, "serviceable": True, "distance_km": dist_km, "location": loc_payload})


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

    cache_key = f"tc_revgeo_v2_{round(float(lat), 5)}_{round(float(lng), 5)}"
    cached = cache.get(cache_key)
    if cached is not None:
        return JsonResponse(cached)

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
                parsed = _extract_geo_fields(j.get("display_name", ""), addr)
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
                    parsed = _extract_geo_fields(r0.get("formatted", ""), r0.get("components") or {})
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
                parsed = _extract_geo_fields(j.get("display_name", ""), addr)
                available = bool(parsed.get("city") or parsed.get("locality") or parsed.get("address_line") or parsed.get("pincode"))
    except Exception:
        available = False

    payload = {
        "success": True,
        "available": available,
        "provider": provider,
        "address": parsed,
    }
    if available:
        cache.set(cache_key, payload, timeout=86400)
    return JsonResponse(payload)


def _extract_geo_fields(display_name: str, addr: dict) -> dict:
    locality = (
        addr.get("neighbourhood")
        or addr.get("suburb")
        or addr.get("residential")
        or addr.get("quarter")
        or addr.get("hamlet")
        or addr.get("road")
        or ""
    )
    raw_area = (
        addr.get("suburb")
        or addr.get("town")
        or addr.get("city_district")
        or ""
    )
    city = addr.get("city") or addr.get("town") or addr.get("village") or addr.get("state_district") or ""
    area = ""
    if raw_area and raw_area.lower() != locality.lower() and raw_area.lower() != city.lower():
        if "district" not in raw_area.lower():
            area = raw_area
    road = addr.get("road") or ""
    house = addr.get("house_number") or ""
    parts = [p for p in (house, road, locality, area) if p]
    dedup_parts = list(dict.fromkeys(parts))
    state = addr.get("state") or ""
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

import re

from django.core.exceptions import ValidationError
from django.db import transaction
from django.http import JsonResponse
from django.shortcuts import get_object_or_404
from django.views.decorators.http import require_POST
from rest_framework import status
from rest_framework.authentication import SessionAuthentication, TokenAuthentication
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from accounts.models import CustomerAddress, validate_lat_lng_pair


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


@require_POST
def select_delivery_location(request):
    """
    Persist active storefront delivery location (area/city/pincode/coordinates or own saved address)
    in session without exposing customer PII across sessions.
    """
    import json

    try:
        data = json.loads(request.body.decode("utf-8")) if request.body else {}
    except Exception:
        return JsonResponse({"success": False, "error": "Invalid JSON payload."}, status=400)

    if not isinstance(data, dict):
        return JsonResponse({"success": False, "error": "Invalid request format."}, status=400)

    address_id = data.get("address_id")
    if address_id:
        if not request.user.is_authenticated:
            return JsonResponse({"success": False, "error": "Authentication required for saved addresses."}, status=401)
        addr = get_object_or_404(CustomerAddress, pk=address_id, user=request.user)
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
            "display": f"{addr.city} {addr.pincode}".strip(),
        }
        request.session["tipsycart_delivery_location"] = loc_payload
        return JsonResponse({"success": True, "location": loc_payload})

    city = str(data.get("city") or "Kanpur").strip()[:100]
    state = str(data.get("state") or "Uttar Pradesh").strip()[:100]
    pincode = str(data.get("pincode") or "").strip()[:10]
    if pincode and not re.fullmatch(r"[0-9]{6}", pincode):
        return JsonResponse({"success": False, "error": "Enter a valid 6-digit PIN code."}, status=400)

    try:
        lat, lng = validate_lat_lng_pair(data.get("latitude"), data.get("longitude"))
    except ValidationError as exc:
        return JsonResponse({"success": False, "error": exc.messages[0]}, status=400)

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
        "display": f"{city} {pincode}".strip() if pincode else city,
    }
    request.session["tipsycart_delivery_location"] = loc_payload
    return JsonResponse({"success": True, "location": loc_payload})

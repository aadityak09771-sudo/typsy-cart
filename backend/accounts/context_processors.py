from accounts.models import CustomerAddress, WishlistItem
from accounts.address_views import _format_location_display
from accounts.serviceability import validate_manual_delivery_location


def _hydrate_default_customer_location(request, user):
    """
    If session has no active delivery location yet, fall back to the
    authenticated customer's default serviceable saved address so location
    persists seamlessly across browser refreshes and new logins.
    """
    if not hasattr(request, "session"):
        return None
    existing = request.session.get("tipsycart_delivery_location")
    if isinstance(existing, dict) and (
        (existing.get("latitude") and existing.get("longitude"))
        or existing.get("address_id")
        or existing.get("pincode")
    ):
        return existing

    try:
        addrs = CustomerAddress.objects.filter(user=user).order_by("-is_default", "-updated_at")
        for addr in addrs:
            ok, _, dist_km = validate_manual_delivery_location(
                addr.city,
                addr.pincode,
                addr.latitude,
                addr.longitude,
            )
            if ok:
                payload = {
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
                    "distance_km": dist_km,
                    "display": _format_location_display(addr.address_line, addr.city, addr.pincode),
                }
                request.session["tipsycart_delivery_location"] = payload
                return payload
    except Exception:
        pass
    return existing


def customer_storefront_context(request):
    """
    Lightweight global context exposing authenticated customer's wishlist product IDs,
    selected delivery location, and active portal mode (customer vs driver) so a single
    user identity with both Customer and Driver roles works seamlessly across portals.
    """
    wishlist_ids = []
    user = getattr(request, "user", None)
    session = getattr(request, "session", None)
    active_portal = session.get("tc_active_portal", "") if session is not None else ""

    has_delivery_profile = bool(
        user and user.is_authenticated and user.is_active and hasattr(user, "delivery_profile")
    )
    # Only render storefront in Driver-locked mode when user actually has a driver profile
    # AND has not explicitly entered Customer mode in this session.
    is_driver_mode = bool(has_delivery_profile and active_portal != "customer")

    if (
        user
        and user.is_authenticated
        and user.is_active
        and not is_driver_mode
        and not hasattr(user, "staff_profile")
        and not hasattr(user, "vendor_profile")
    ):
        try:
            wishlist_ids = list(
                WishlistItem.objects.filter(user=user).values_list("product_id", flat=True)
            )
        except Exception:
            wishlist_ids = []

    selected_loc = None
    try:
        selected_loc = session.get("tipsycart_delivery_location") if session is not None else None
        if (
            not selected_loc
            and user
            and user.is_authenticated
            and user.is_active
            and not is_driver_mode
        ):
            selected_loc = _hydrate_default_customer_location(request, user)
    except Exception:
        selected_loc = None

    return {
        "wishlist_product_ids": set(wishlist_ids),
        "wishlist_count": len(wishlist_ids),
        "selected_location": selected_loc,
        "has_delivery_profile": has_delivery_profile,
        "is_driver_mode": is_driver_mode,
        "active_portal": active_portal,
    }

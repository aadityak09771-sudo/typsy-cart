from django.conf import settings

KANPUR_RESTRICTION_MESSAGE = (
    "Sorry! TipsyCart currently delivers only in selected areas of Kanpur."
)


def get_approved_kanpur_pincodes():
    """Return the configured set of approved Kanpur 6-digit PIN codes."""
    raw = getattr(settings, "APPROVED_KANPUR_PINCODES", ()) or ()
    return {str(pin).strip() for pin in raw if str(pin).strip()}


def is_delivery_restriction_active():
    """Return True when the Kanpur PIN-code allowlist restriction is active."""
    active = bool(getattr(settings, "KANPUR_DELIVERY_RESTRICTION_ACTIVE", False))
    return active and bool(get_approved_kanpur_pincodes())


def is_pincode_serviceable(pincode, city=""):
    """
    Validate whether a 6-digit PIN code is eligible for Kanpur delivery.

    Returns (True, "") when eligible, or (False, KANPUR_RESTRICTION_MESSAGE) when blocked.
    GPS coordinates alone never bypass this server-side PIN-code check.
    """
    clean_pin = str(pincode or "").strip()
    if not clean_pin.isdigit() or len(clean_pin) != 6:
        return False, "Enter a valid 6-digit PIN code."

    if not is_delivery_restriction_active():
        return True, ""

    if clean_pin not in get_approved_kanpur_pincodes():
        return False, KANPUR_RESTRICTION_MESSAGE

    return True, ""

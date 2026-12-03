from accounts.models import WishlistItem


def customer_storefront_context(request):
    """
    Lightweight global context exposing authenticated customer's wishlist product IDs
    and selected delivery location label to storefront templates without impacting
    Staff, Vendor, or Driver accounts.
    """
    wishlist_ids = []
    user = getattr(request, "user", None)
    if (
        user
        and user.is_authenticated
        and user.is_active
        and not hasattr(user, "delivery_profile")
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
        selected_loc = request.session.get("tipsycart_delivery_location")
    except Exception:
        selected_loc = None

    return {
        "wishlist_product_ids": set(wishlist_ids),
        "wishlist_count": len(wishlist_ids),
        "selected_location": selected_loc,
    }

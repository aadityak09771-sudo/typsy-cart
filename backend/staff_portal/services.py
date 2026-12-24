from django.core.cache import cache
from django.db import transaction
from django.db.models import Q
from django.utils import timezone

from delivery.models import OrderStatusHistory
from orders.models import Order
from products.models import Product
from products.services.catalog_service import (
    CatalogServiceError,
    create_submitted_category,
    create_submitted_product,
    create_submitted_subcategory,
    serialize_product_submission,
    update_submitted_product,
)

ALLOWED_STAFF_ORDER_STATUSES = ("Pending", "Confirmed", "Processing", "Packed")

PACKING_QUEUE_STATUSES = ("Pending", "Confirmed", "Processing", "Packed")
PACKING_TRANSITIONS = {
    "Pending": "Processing",
    "Confirmed": "Processing",
    "Processing": "Packed",
}


class StaffServiceError(Exception):
    def __init__(self, message: str, status: int = 400):
        super().__init__(message)
        self.message = message
        self.status = status


def serialize_staff_profile(profile) -> dict:
    return {
        "staff_id": profile.staff_id,
        "username": profile.user.username,
        "full_name": profile.full_name,
        "email": profile.email,
        "phone": profile.phone,
        "role": profile.role,
        "role_display": profile.get_role_display(),
        "is_active": profile.is_active,
        "permissions": profile.get_permissions_dict(),
    }


def serialize_staff_product(product: Product) -> dict:
    return serialize_product_submission(product)


def serialize_staff_order(order: Order, include_support_fields: bool = False) -> dict:
    data = {
        "id": order.id,
        "status": order.status,
        "payment_method": order.payment_method,
        "total_amount": str(order.total_amount),
        "discount_amount": str(order.discount_amount),
        "city": order.city,
        "pincode": order.pincode,
        "created_at": order.created_at.isoformat(),
        "items": [
            {
                "product_id": it.product_id,
                "product_name": it.product_name,
                "variant_name": it.variant_name,
                "quantity": it.quantity,
                "price": str(it.price),
            }
            for it in order.items.all()
        ],
    }
    if include_support_fields:
        phone_str = str(order.phone or "")
        masked_phone = ("******" + phone_str[-4:]) if len(phone_str) >= 4 else "****"
        data["customer_name"] = order.full_name
        data["phone_masked"] = masked_phone
    return data


def create_staff_product(profile, data: dict, uploaded_image=None, gallery_files=None, files=None) -> Product:
    if not profile.has_perm_flag("can_add_products"):
        raise StaffServiceError("You do not have permission to add products.", status=403)

    try:
        return create_submitted_product(
            submitted_by_user=profile.user,
            data=data,
            uploaded_image=uploaded_image,
            gallery_files=gallery_files,
            files=files,
            vendor=None,
        )
    except CatalogServiceError as exc:
        raise StaffServiceError(exc.message, status=exc.status)


def update_staff_product(profile, product: Product, data: dict, uploaded_image=None, gallery_files=None, files=None) -> Product:
    can_edit = profile.has_perm_flag("can_edit_products")
    can_inv = profile.has_perm_flag("can_manage_inventory")
    if not (can_edit or can_inv):
        raise StaffServiceError("You do not have permission to modify products.", status=403)

    if not can_edit:
        disallowed_keys = {
            k for k, v in data.items()
            if k not in ("stock", "is_available", "csrfmiddlewaretoken") and v not in (None, "")
        }
        if disallowed_keys or uploaded_image is not None or gallery_files:
            raise StaffServiceError(
                "Inventory permission only allows updating stock quantity and availability.",
                status=403,
            )

    try:
        with transaction.atomic():
            locked = Product.objects.select_for_update().get(pk=product.pk)
            if can_edit and locked.vendor_id is not None:
                raise StaffServiceError(
                    "Vendor-owned products are view-only in Staff Portal and cannot be edited by Staff.",
                    status=403,
                )
            return update_submitted_product(
                locked_product=locked,
                data=data,
                uploaded_image=uploaded_image,
                gallery_files=gallery_files,
                files=files,
                submitted_by_user=profile.user,
                allow_full_edit=can_edit,
                resubmit_on_rejected=True,
                force_pending_on_vendor_compliance=False,
                force_pending_on_full_edit=can_edit,
            )
    except CatalogServiceError as exc:
        raise StaffServiceError(exc.message, status=exc.status)


def create_staff_category(profile, data: dict, uploaded_image=None):
    if not profile.has_perm_flag("can_create_categories"):
        raise StaffServiceError("Admin has not enabled category creation permission for this account.", status=403)
    try:
        return create_submitted_category(
            submitted_by_user=profile.user,
            data=data,
            uploaded_image=uploaded_image,
            vendor=None,
        )
    except CatalogServiceError as exc:
        raise StaffServiceError(exc.message, status=exc.status)


def create_staff_subcategory(profile, data: dict, uploaded_image=None):
    if not profile.has_perm_flag("can_create_categories"):
        raise StaffServiceError("Admin has not enabled category/subcategory creation permission for this account.", status=403)
    try:
        return create_submitted_subcategory(
            submitted_by_user=profile.user,
            data=data,
            uploaded_image=uploaded_image,
            vendor=None,
        )
    except CatalogServiceError as exc:
        raise StaffServiceError(exc.message, status=exc.status)


def update_staff_order_status(profile, order: Order, new_status: str) -> Order:
    if not profile.has_perm_flag("can_process_orders"):
        raise StaffServiceError("You do not have permission to process orders.", status=403)

    clean_status = str(new_status or "").strip()
    if clean_status not in ALLOWED_STAFF_ORDER_STATUSES:
        raise StaffServiceError(
            f"Staff can only set status to: {', '.join(ALLOWED_STAFF_ORDER_STATUSES)}.",
            status=400,
        )

    with transaction.atomic():
        locked_order = Order.objects.select_for_update().get(pk=order.pk)
        if locked_order.status in ("Delivered", "Cancelled", "Delivery Failed"):
            raise StaffServiceError(
                f"Cannot modify an order already marked '{locked_order.status}'.",
                status=400,
            )
        old_status = locked_order.status
        if old_status != clean_status:
            locked_order.status = clean_status
            locked_order.save(update_fields=["status"])
            OrderStatusHistory.objects.create(
                order=locked_order,
                previous_status=old_status,
                new_status=clean_status,
                changed_by=profile.user,
                remarks=f"Processed by staff ({profile.full_name}).",
            )
            from orders.notifications import notify_order_status_change

            transaction.on_commit(
                lambda o_id=locked_order.pk, st=clean_status, actor=profile.full_name: notify_order_status_change(
                    Order.objects.get(pk=o_id),
                    st,
                    actor_name=actor,
                )
            )
        return locked_order


def has_unresolved_packing_issue(order: Order) -> bool:
    """Return True if an order has a logged [PACKING_ISSUE] without a newer resolution."""
    latest_issue = (
        OrderStatusHistory.objects.filter(order=order, remarks__startswith="[PACKING_ISSUE]")
        .order_by("-id")
        .first()
    )
    if not latest_issue:
        return False
    resolved = (
        OrderStatusHistory.objects.filter(order=order, id__gt=latest_issue.id)
        .filter(Q(remarks__startswith="[PACKING_RESOLVED]") | Q(changed_by__is_staff=True))
        .exists()
    )
    return not resolved


def update_staff_packing_status(profile, order: Order, new_status: str) -> Order:
    """
    Advance an order through the restricted packing workflow:
    Pending/Confirmed -> Processing -> Packed.
    """
    if not profile.has_perm_flag("can_pack_orders"):
        raise StaffServiceError("You do not have permission to pack orders.", status=403)

    clean_status = str(new_status or "").strip()
    if clean_status not in ("Processing", "Packed"):
        raise StaffServiceError(
            "Packing staff can only update status to Processing or Packed.",
            status=400,
        )

    with transaction.atomic():
        locked_order = Order.objects.select_for_update().get(pk=order.pk)
        old_status = locked_order.status

        if old_status == clean_status:
            raise StaffServiceError(
                f"Order #{locked_order.pk} is already marked '{clean_status}'.",
                status=409,
            )

        expected_next = PACKING_TRANSITIONS.get(old_status)
        if expected_next != clean_status:
            raise StaffServiceError(
                f"Invalid packing transition from '{old_status}' to '{clean_status}'.",
                status=400,
            )

        if clean_status == "Packed" and has_unresolved_packing_issue(locked_order):
            raise StaffServiceError(
                "Cannot mark order as Packed while unresolved packing issues remain. Please resolve with Admin first.",
                status=409,
            )

        locked_order.status = clean_status
        locked_order.save(update_fields=["status"])
        if clean_status == "Processing":
            claim_prefix = f"[PICKER_CLAIM:{profile.pk}] "
        else:
            claim_prefix = ""
        OrderStatusHistory.objects.create(
            order=locked_order,
            previous_status=old_status,
            new_status=clean_status,
            changed_by=profile.user,
            remarks=f"{claim_prefix}Packing updated to {clean_status} by {profile.full_name}.",
        )

    from orders.notifications import notify_order_status_change

    notify_order_status_change(
        locked_order,
        clean_status,
        actor_name=profile.full_name,
    )
    if clean_status == "Packed":
        from delivery.dispatch_service import dispatch_nearby_drivers

        dispatch_nearby_drivers(locked_order)
    return locked_order


def report_staff_packing_issue(
    profile,
    order: Order,
    *,
    product_name: str,
    ordered_qty: int,
    available_qty: int,
    note: str = "",
) -> Order:
    """Record a short-quantity or packing issue in OrderStatusHistory and notify Admin."""
    if not profile.has_perm_flag("can_pack_orders"):
        raise StaffServiceError("You do not have permission to report packing issues.", status=403)

    clean_product = str(product_name or "").strip()
    clean_note = str(note or "").strip()
    if not clean_product:
        raise StaffServiceError("Product name is required to report a packing issue.", status=400)
    if ordered_qty < 1 or available_qty < 0 or available_qty > ordered_qty:
        raise StaffServiceError("Please enter valid ordered and available quantities.", status=400)

    with transaction.atomic():
        locked_order = Order.objects.select_for_update().get(pk=order.pk)
        if locked_order.status not in ("Pending", "Confirmed", "Processing"):
            raise StaffServiceError(
                f"Cannot report a packing issue for an order in '{locked_order.status}' status.",
                status=400,
            )

        remarks = f"[PACKING_ISSUE] {clean_product}: ordered {ordered_qty}, available {available_qty}."
        if clean_note:
            remarks += f" {clean_note}"

        OrderStatusHistory.objects.create(
            order=locked_order,
            previous_status=locked_order.status,
            new_status=locked_order.status,
            changed_by=profile.user,
            remarks=remarks,
        )

    from orders.notifications import notify_packing_issue

    notify_packing_issue(
        locked_order,
        product_name=clean_product,
        ordered_qty=ordered_qty,
        available_qty=available_qty,
        note=clean_note,
        actor_name=profile.full_name,
    )
    return locked_order


PICKER_SHIFT_CHOICES = ("available", "busy", "offline")
PICKER_SHIFT_TTL_SECONDS = 86400


def _picker_shift_cache_key(staff_profile_id: int) -> str:
    return f"tc:picker:shift:{staff_profile_id}"


def get_picker_shift_status(profile) -> str:
    if not profile or not profile.pk:
        return "offline"
    status = cache.get(_picker_shift_cache_key(profile.pk))
    return status if status in PICKER_SHIFT_CHOICES else "available"


def set_picker_shift_status(profile, next_status: str) -> str:
    clean = str(next_status or "").strip().lower()
    if clean not in PICKER_SHIFT_CHOICES:
        raise StaffServiceError("Invalid shift status. Choose available, busy, or offline.", status=400)
    cache.set(_picker_shift_cache_key(profile.pk), clean, timeout=PICKER_SHIFT_TTL_SECONDS)
    return clean


def _parse_claim_staff_id(remarks: str) -> int | None:
    if not remarks:
        return None
    if remarks.startswith("[PICKER_CLAIM:"):
        end = remarks.find("]")
        if end > 14:
            try:
                return int(remarks[14:end])
            except ValueError:
                return None
    return None


def get_order_claims_map(order_ids: list[int]) -> dict[int, dict]:
    """Batch-load current active picker claim per order from OrderStatusHistory."""
    if not order_ids:
        return {}
    logs = (
        OrderStatusHistory.objects.filter(order_id__in=order_ids)
        .filter(Q(remarks__startswith="[PICKER_CLAIM:") | Q(remarks__startswith="[PICKER_RELEASE"))
        .select_related("changed_by", "changed_by__staff_profile")
        .order_by("id")
    )
    claims: dict[int, dict] = {}
    for log in logs:
        if log.remarks.startswith("[PICKER_RELEASE"):
            claims.pop(log.order_id, None)
            continue
        staff_id = _parse_claim_staff_id(log.remarks)
        picker_name = ""
        if log.changed_by:
            prof = getattr(log.changed_by, "staff_profile", None)
            picker_name = prof.full_name if prof else log.changed_by.username
        claims[log.order_id] = {
            "staff_id": staff_id,
            "user_id": log.changed_by_id,
            "name": picker_name or "Picker",
            "claimed_at": log.created_at,
        }
    return claims


def claim_order_for_picker(profile, order: Order, *, start_processing: bool = True) -> Order:
    """Atomically claim an order for a picker so concurrent pickers don't duplicate work."""
    if not profile.has_perm_flag("can_pack_orders"):
        raise StaffServiceError("You do not have permission to claim packing orders.", status=403)

    with transaction.atomic():
        locked_order = Order.objects.select_for_update().get(pk=order.pk)
        if locked_order.status not in ("Pending", "Confirmed", "Processing"):
            raise StaffServiceError(
                f"Cannot claim Order #{locked_order.pk} while in '{locked_order.status}' status.",
                status=400,
            )

        current_claim = get_order_claims_map([locked_order.pk]).get(locked_order.pk)
        if current_claim and current_claim.get("staff_id") not in (None, profile.pk):
            raise StaffServiceError(
                f"Order #{locked_order.pk} is already claimed by {current_claim['name']}.",
                status=409,
            )

        old_status = locked_order.status
        new_status = "Processing" if (start_processing and old_status in ("Pending", "Confirmed")) else old_status
        if new_status != old_status:
            locked_order.status = new_status
            locked_order.save(update_fields=["status"])

        OrderStatusHistory.objects.create(
            order=locked_order,
            previous_status=old_status,
            new_status=new_status,
            changed_by=profile.user,
            remarks=f"[PICKER_CLAIM:{profile.pk}] Claimed for packing by {profile.full_name}.",
        )

    if new_status != old_status:
        from orders.notifications import notify_order_status_change
        notify_order_status_change(locked_order, new_status, actor_name=profile.full_name)
    return locked_order


def release_order_picker_claim(profile, order: Order) -> Order:
    """Release picker lock on an order so another available picker can claim it."""
    if not profile.has_perm_flag("can_pack_orders"):
        raise StaffServiceError("You do not have permission to modify packing claims.", status=403)

    with transaction.atomic():
        locked_order = Order.objects.select_for_update().get(pk=order.pk)
        current_claim = get_order_claims_map([locked_order.pk]).get(locked_order.pk)
        if not current_claim:
            raise StaffServiceError(f"Order #{locked_order.pk} is already unassigned.", status=409)
        if current_claim.get("staff_id") != profile.pk and not profile.role == "store_manager":
            raise StaffServiceError(
                f"Only {current_claim['name']} or a Store Manager can release this claim.",
                status=403,
            )
        OrderStatusHistory.objects.create(
            order=locked_order,
            previous_status=locked_order.status,
            new_status=locked_order.status,
            changed_by=profile.user,
            remarks=f"[PICKER_RELEASE:{profile.pk}] Claim released by {profile.full_name}.",
        )
    return locked_order


def get_online_pickers_summary() -> list[dict]:
    """Return active packing-capable staff profiles along with shift status & active claim load."""
    from .models import StaffProfile

    pickers = list(
        StaffProfile.objects.filter(
            is_active=True,
            user__is_active=True,
            can_pack_orders=True,
        )
        .select_related("user")
        .order_by("id")
    )
    active_orders = list(
        Order.objects.filter(status__in=("Pending", "Confirmed", "Processing")).values_list("id", flat=True)
    )
    claims = get_order_claims_map(active_orders)
    load_by_staff: dict[int, int] = {}
    for info in claims.values():
        sid = info.get("staff_id")
        if sid:
            load_by_staff[sid] = load_by_staff.get(sid, 0) + 1

    summary = []
    for p in pickers:
        summary.append({
            "profile": p,
            "staff_id": p.pk,
            "full_name": p.full_name,
            "role_display": p.get_role_display(),
            "shift_status": get_picker_shift_status(p),
            "active_load": load_by_staff.get(p.pk, 0),
        })
    return summary


def auto_assign_free_picker(order: Order, *, notify: bool = True):
    """
    Assign an unclaimed active order to the online ('available') picker with the lowest
    active packing load, returning the chosen StaffProfile or None if none are online.
    """
    if not order or order.status not in ("Pending", "Confirmed", "Processing"):
        return None
    if get_order_claims_map([order.pk]).get(order.pk):
        return None

    available = [row for row in get_online_pickers_summary() if row["shift_status"] == "available"]
    if not available:
        return None

    available.sort(key=lambda r: (r["active_load"], r["staff_id"]))
    chosen = available[0]["profile"]
    claim_order_for_picker(chosen, order, start_processing=False)

    if notify:
        from orders.notifications import create_notification

        create_notification(
            recipient=chosen.user,
            role="staff",
            event_type="staff_packing_assigned",
            event_key=f"staff:u{chosen.user_id}:order:{order.pk}:auto_pick",
            order=order,
            title="Order Auto-Assigned to You for Packing",
            message=f"Order #{order.pk} has been assigned to you based on picker availability.",
            action_url="/staff/packing/",
            metadata={"order_id": order.pk, "assigned_picker": chosen.full_name},
        )
    return chosen

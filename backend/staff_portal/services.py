from django.db import transaction
from django.db.models import Q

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
        OrderStatusHistory.objects.create(
            order=locked_order,
            previous_status=old_status,
            new_status=clean_status,
            changed_by=profile.user,
            remarks=f"Packing updated to {clean_status} by {profile.full_name}.",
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

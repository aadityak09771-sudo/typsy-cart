from decimal import Decimal

from django.db import transaction

from orders.models import Order, OrderItem
from products.models import Product
from products.services.catalog_service import (
    CatalogServiceError,
    create_submitted_category,
    create_submitted_product,
    create_submitted_subcategory,
    serialize_product_submission,
    update_submitted_product,
)


class VendorServiceError(Exception):
    def __init__(self, message: str, status: int = 400):
        super().__init__(message)
        self.message = message
        self.status = status


def serialize_vendor_profile(vendor) -> dict:
    return {
        "vendor_id": vendor.vendor_id,
        "username": vendor.user.username,
        "full_name": vendor.full_name,
        "phone": vendor.phone,
        "email": vendor.email or vendor.user.email,
        "status": vendor.status,
        "status_display": vendor.get_status_display(),
        "can_publish_directly": vendor.can_publish_directly,
        "permissions": vendor.get_permissions_dict(),
        "shop": {
            "id": vendor.shop.id,
            "name": vendor.shop.name,
            "slug": vendor.shop.slug,
            "city": vendor.shop.city,
            "is_active": vendor.shop.is_active,
        },
    }


def serialize_vendor_product(product: Product) -> dict:
    return serialize_product_submission(product)


def create_vendor_product(vendor, data: dict, uploaded_image=None, gallery_files=None, files=None) -> Product:
    """
    Create a product strictly owned by `vendor`.
    Never trusts client-supplied vendor_id, shop_id, approval_status, or is_active.
    """
    if not vendor.has_perm_flag("can_add_products"):
        raise VendorServiceError("Admin has disabled adding new products for your vendor account.", status=403)
    try:
        return create_submitted_product(
            submitted_by_user=vendor.user,
            data=data,
            uploaded_image=uploaded_image,
            gallery_files=gallery_files,
            files=files,
            vendor=vendor,
        )
    except CatalogServiceError as exc:
        raise VendorServiceError(exc.message, status=exc.status)


def update_vendor_product(vendor, product: Product, data: dict, uploaded_image=None, gallery_files=None, files=None) -> Product:
    """
    Update a product belonging strictly to `vendor`.
    Respects `can_edit_products` and `can_manage_inventory`, and never allows deleting products.
    """
    if product.vendor_id != vendor.id:
        raise VendorServiceError("Product not found in your shop.", status=404)

    can_edit = vendor.has_perm_flag("can_edit_products")
    can_inv = vendor.has_perm_flag("can_manage_inventory")
    if not (can_edit or can_inv):
        raise VendorServiceError("Admin has not enabled product edit or inventory permissions for your account.", status=403)

    if not can_edit:
        disallowed_keys = {
            k for k, v in data.items()
            if k not in ("stock", "is_available", "csrfmiddlewaretoken") and v not in (None, "")
        }
        if disallowed_keys or uploaded_image is not None or gallery_files:
            raise VendorServiceError("You only have stock/inventory permission for your products.", status=403)

    try:
        with transaction.atomic():
            locked = Product.objects.select_for_update().filter(pk=product.pk, vendor=vendor).first()
            if locked is None:
                raise VendorServiceError("Product not found in your shop.", status=404)

            return update_submitted_product(
                locked_product=locked,
                data=data,
                uploaded_image=uploaded_image,
                gallery_files=gallery_files,
                files=files,
                submitted_by_user=vendor.user,
                vendor=vendor,
                allow_full_edit=can_edit,
                resubmit_on_rejected=True,
                force_pending_on_vendor_compliance=not vendor.can_publish_directly,
                force_pending_on_full_edit=not vendor.can_publish_directly,
            )
    except CatalogServiceError as exc:
        raise VendorServiceError(exc.message, status=exc.status)


def create_vendor_category(vendor, data: dict, uploaded_image=None):
    if not vendor.has_perm_flag("can_create_categories"):
        raise VendorServiceError("Admin has not enabled category creation permission for your vendor account.", status=403)
    try:
        return create_submitted_category(
            submitted_by_user=vendor.user,
            data=data,
            uploaded_image=uploaded_image,
            vendor=vendor,
        )
    except CatalogServiceError as exc:
        raise VendorServiceError(exc.message, status=exc.status)


def create_vendor_subcategory(vendor, data: dict, uploaded_image=None):
    if not vendor.has_perm_flag("can_create_categories"):
        raise VendorServiceError("Admin has not enabled category/subcategory creation permission for your vendor account.", status=403)
    try:
        return create_submitted_subcategory(
            submitted_by_user=vendor.user,
            data=data,
            uploaded_image=uploaded_image,
            vendor=vendor,
        )
    except CatalogServiceError as exc:
        raise VendorServiceError(exc.message, status=exc.status)


def get_vendor_orders_summary(vendor, limit: int = 50) -> list[dict]:
    """
    Return only orders containing `vendor`'s products, exposing strictly vendor-owned
    line items and privacy-minimized fulfillment metadata (no street address or phone).
    """
    orders_qs = (
        Order.objects.filter(items__product__vendor=vendor)
        .distinct()
        .order_by("-created_at")[:limit]
    )
    order_ids = [o.id for o in orders_qs]
    if not order_ids:
        return []

    vendor_items = (
        OrderItem.objects.filter(order_id__in=order_ids, product__vendor=vendor)
        .select_related("product")
        .order_by("id")
    )
    items_by_order: dict[int, list] = {}
    for item in vendor_items:
        items_by_order.setdefault(item.order_id, []).append(item)

    result = []
    for order in orders_qs:
        own_items = items_by_order.get(order.id, [])
        vendor_subtotal = sum((it.price * it.quantity for it in own_items), Decimal("0.00"))
        first_name = (order.full_name or "Customer").split()[0]
        result.append({
            "order_id": order.id,
            "status": order.status,
            "payment_method": order.payment_method,
            "created_at": order.created_at.isoformat(),
            "customer_first_name": first_name,
            "city": order.city,
            "pincode": order.pincode,
            "vendor_subtotal": str(vendor_subtotal.quantize(Decimal("0.01"))),
            "items": [
                {
                    "product_id": it.product_id,
                    "product_name": it.product_name,
                    "variant_name": it.variant_name,
                    "quantity": it.quantity,
                    "price": str(it.price),
                    "subtotal": str((it.price * it.quantity).quantize(Decimal("0.01"))),
                }
                for it in own_items
            ],
        })
    return result

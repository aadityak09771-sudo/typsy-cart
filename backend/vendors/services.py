from decimal import Decimal

from django.db import transaction

from orders.models import Order, OrderItem
from products.models import Product
from products.services.catalog_service import (
    CatalogServiceError,
    create_submitted_product,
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


def create_vendor_product(vendor, data: dict, uploaded_image=None, gallery_files=None) -> Product:
    """
    Create a product strictly owned by `vendor`.
    Never trusts client-supplied vendor_id, shop_id, approval_status, or is_active.
    """
    try:
        return create_submitted_product(
            submitted_by_user=vendor.user,
            data=data,
            uploaded_image=uploaded_image,
            gallery_files=gallery_files,
            vendor=vendor,
        )
    except CatalogServiceError as exc:
        raise VendorServiceError(exc.message, status=exc.status)


def update_vendor_product(vendor, product: Product, data: dict, uploaded_image=None, gallery_files=None) -> Product:
    """
    Update a product belonging strictly to `vendor`.
    Never allows modifying ownership or bypassing approval rules.
    """
    if product.vendor_id != vendor.id:
        raise VendorServiceError("Product not found in your shop.", status=404)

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
                allow_full_edit=True,
                resubmit_on_rejected=True,
                force_pending_on_vendor_compliance=not vendor.can_publish_directly,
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

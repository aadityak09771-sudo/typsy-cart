import os
from decimal import Decimal, InvalidOperation

from django.db import transaction

from Homepage.signals import purge_homepage_cache
from orders.models import Order, OrderItem
from products.admin import validate_direct_image_url
from products.models import Category, Product, Subcategory

ALLOWED_IMAGE_EXTENSIONS = {".jpg", ".jpeg", ".png", ".webp", ".gif"}
MAX_UPLOAD_IMAGE_BYTES = 10 * 1024 * 1024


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
    return {
        "id": product.id,
        "product_number": product.product_number or "",
        "name": product.name,
        "brand": product.brand or "",
        "description": product.description or "",
        "category_id": product.category_ref_id,
        "category": product.category_ref.name if product.category_ref else product.category,
        "subcategory_id": product.subcategory_ref_id,
        "subcategory": product.subcategory_ref.name if product.subcategory_ref else product.subcategory,
        "price": str(product.price),
        "original_price": str(product.original_price or product.price),
        "stock": product.stock,
        "is_available": product.is_available,
        "is_active": product.is_active,
        "approval_status": product.approval_status,
        "approval_status_display": product.get_approval_status_display(),
        "rejection_reason": product.rejection_reason or "",
        "unit": product.unit or "",
        "image_url": product.get_image_url(),
        "created_at": product.created_at.isoformat(),
    }


def _validate_uploaded_image(uploaded_image):
    if uploaded_image is None:
        return
    if getattr(uploaded_image, "size", 0) > MAX_UPLOAD_IMAGE_BYTES:
        raise VendorServiceError("Image file must be smaller than 10 MB.", status=400)
    ext = os.path.splitext(getattr(uploaded_image, "name", "") or "")[1].lower()
    if ext not in ALLOWED_IMAGE_EXTENSIONS:
        raise VendorServiceError("Supported image formats are JPG, PNG, WEBP, and GIF.", status=400)


def _resolve_category_refs(data):
    cat = None
    subcat = None
    cat_id = data.get("category_id") or data.get("category_ref")
    raw_category = data.get("category")
    if not cat_id and raw_category not in (None, "") and str(raw_category).strip().isdigit():
        cat_id = int(str(raw_category).strip())
    if cat_id:
        cat = Category.objects.filter(pk=cat_id, is_active=True).first()
        if not cat:
            raise VendorServiceError("Selected category does not exist or is inactive.", status=400)
    elif raw_category:
        cat = Category.objects.filter(name__iexact=str(raw_category).strip(), is_active=True).first()

    sub_id = data.get("subcategory_id") or data.get("subcategory_ref")
    if sub_id:
        subcat = Subcategory.objects.filter(pk=sub_id, is_active=True).first()
        if not subcat:
            raise VendorServiceError("Selected subcategory does not exist or is inactive.", status=400)
        if cat and subcat.category_id != cat.id:
            raise VendorServiceError("Selected subcategory does not belong to the chosen category.", status=400)
        if not cat:
            cat = subcat.category

    return cat, subcat


def create_vendor_product(vendor, data: dict, uploaded_image=None) -> Product:
    """
    Create a product strictly owned by `vendor`.
    Never trusts client-supplied vendor_id, shop_id, approval_status, or is_active.
    """
    name = str(data.get("name") or "").strip()
    if not name:
        raise VendorServiceError("Product name is required.", status=400)

    cat, subcat = _resolve_category_refs(data)
    if not cat:
        raise VendorServiceError("Please select a valid active category.", status=400)

    try:
        price = Decimal(str(data.get("price") or "")).quantize(Decimal("0.01"))
    except (InvalidOperation, ValueError):
        raise VendorServiceError("Enter a valid product price.", status=400)
    if price <= Decimal("0.00"):
        raise VendorServiceError("Price must be greater than zero.", status=400)

    orig_raw = data.get("original_price")
    if orig_raw not in (None, ""):
        try:
            orig_price = Decimal(str(orig_raw)).quantize(Decimal("0.01"))
        except (InvalidOperation, ValueError):
            raise VendorServiceError("Enter a valid original MRP.", status=400)
        if orig_price < price:
            raise VendorServiceError("Original price cannot be less than selling price.", status=400)
    else:
        orig_price = price

    try:
        stock = int(data.get("stock", 0))
    except (TypeError, ValueError):
        raise VendorServiceError("Stock must be a valid integer.", status=400)
    if stock < 0:
        raise VendorServiceError("Stock cannot be negative.", status=400)

    _validate_uploaded_image(uploaded_image)
    image_url = str(data.get("image_url") or "").strip()
    if image_url:
        try:
            image_url = validate_direct_image_url(image_url) or ""
        except Exception as exc:
            raise VendorServiceError(str(exc), status=400)

    initial_status = "approved" if vendor.can_publish_directly else "pending"
    initial_active = bool(vendor.can_publish_directly)

    with transaction.atomic():
        product = Product(
            name=name,
            brand=str(data.get("brand") or "").strip(),
            description=str(data.get("description") or "").strip(),
            category=cat.name,
            category_ref=cat,
            subcategory=subcat.name if subcat else "",
            subcategory_ref=subcat,
            price=price,
            original_price=orig_price,
            stock=stock,
            is_available=bool(stock > 0),
            unit=str(data.get("unit") or "").strip(),
            image_url=image_url,
            vendor=vendor,
            approval_status=initial_status,
            is_active=initial_active,
        )
        if uploaded_image is not None:
            product.image = uploaded_image
        product.full_clean(exclude=["product_number", "category", "subcategory"])
        product.save()
        if initial_active:
            purge_homepage_cache()
        return product


def update_vendor_product(vendor, product: Product, data: dict, uploaded_image=None) -> Product:
    """
    Update a product belonging strictly to `vendor`.
    Never allows modifying ownership or bypassing approval rules.
    """
    if product.vendor_id != vendor.id:
        raise VendorServiceError("Product not found in your shop.", status=404)

    _validate_uploaded_image(uploaded_image)

    with transaction.atomic():
        locked = Product.objects.select_for_update().filter(pk=product.pk, vendor=vendor).first()
        if locked is None:
            raise VendorServiceError("Product not found in your shop.", status=404)

        if "name" in data and str(data.get("name") or "").strip():
            locked.name = str(data["name"]).strip()
        if "brand" in data:
            locked.brand = str(data.get("brand") or "").strip()
        if "description" in data:
            locked.description = str(data.get("description") or "").strip()
        if "unit" in data:
            locked.unit = str(data.get("unit") or "").strip()

        if "price" in data and data.get("price") not in (None, ""):
            try:
                new_price = Decimal(str(data["price"])).quantize(Decimal("0.01"))
            except (InvalidOperation, ValueError):
                raise VendorServiceError("Enter a valid price.", status=400)
            if new_price <= Decimal("0.00"):
                raise VendorServiceError("Price must be greater than zero.", status=400)
            locked.price = new_price

        if "original_price" in data and data.get("original_price") not in (None, ""):
            try:
                new_orig = Decimal(str(data["original_price"])).quantize(Decimal("0.01"))
            except (InvalidOperation, ValueError):
                raise VendorServiceError("Enter a valid original price.", status=400)
            if new_orig < locked.price:
                raise VendorServiceError("Original price cannot be less than selling price.", status=400)
            locked.original_price = new_orig

        if "stock" in data and data.get("stock") not in (None, ""):
            try:
                stock = int(data["stock"])
            except (TypeError, ValueError):
                raise VendorServiceError("Stock must be a valid integer.", status=400)
            if stock < 0:
                raise VendorServiceError("Stock cannot be negative.", status=400)
            locked.stock = stock
            locked.is_available = stock > 0

        if data.get("category_id") or data.get("category_ref") or data.get("subcategory_id") or data.get("subcategory_ref"):
            cat, subcat = _resolve_category_refs(data)
            if cat:
                locked.category_ref = cat
                locked.category = cat.name
            if subcat:
                locked.subcategory_ref = subcat
                locked.subcategory = subcat.name

        if "image_url" in data:
            img_u = str(data.get("image_url") or "").strip()
            if img_u:
                try:
                    img_u = validate_direct_image_url(img_u) or ""
                except Exception as exc:
                    raise VendorServiceError(str(exc), status=400)
            locked.image_url = img_u

        if uploaded_image is not None:
            locked.image = uploaded_image

        # Re-enforce server-side approval state regardless of forged client params
        if locked.approval_status == "rejected":
            locked.approval_status = "approved" if vendor.can_publish_directly else "pending"
            locked.is_active = bool(vendor.can_publish_directly)
            locked.rejection_reason = ""
        elif locked.approval_status == "pending":
            if vendor.can_publish_directly:
                locked.approval_status = "approved"
                locked.is_active = True
            else:
                locked.is_active = False

        locked.save()
        if locked.approval_status == "approved" and locked.is_active:
            purge_homepage_cache()
        return locked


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

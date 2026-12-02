from decimal import Decimal, InvalidOperation

from django.db import transaction

from delivery.models import OrderStatusHistory
from Homepage.signals import purge_homepage_cache
from orders.models import Order
from products.admin import validate_direct_image_url
from products.models import Category, Product, Subcategory

ALLOWED_STAFF_ORDER_STATUSES = ("Pending", "Confirmed", "Processing", "Packed")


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
        "vendor_id": product.vendor_id,
        "shop_name": product.vendor.shop.name if product.vendor_id else "TipsyCart Store",
        "image_url": product.get_image_url(),
    }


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
            raise StaffServiceError("Selected category does not exist or is inactive.", status=400)
    elif raw_category:
        cat = Category.objects.filter(name__iexact=str(data["category"]).strip(), is_active=True).first()

    sub_id = data.get("subcategory_id") or data.get("subcategory_ref")
    if sub_id:
        subcat = Subcategory.objects.filter(pk=sub_id, is_active=True).first()
        if not subcat:
            raise StaffServiceError("Selected subcategory does not exist or is inactive.", status=400)
        if cat and subcat.category_id != cat.id:
            raise StaffServiceError("Selected subcategory does not belong to the chosen category.", status=400)
        if not cat:
            cat = subcat.category

    return cat, subcat


def create_staff_product(profile, data: dict, uploaded_image=None) -> Product:
    if not profile.has_perm_flag("can_add_products"):
        raise StaffServiceError("You do not have permission to add products.", status=403)

    name = str(data.get("name") or "").strip()
    if not name:
        raise StaffServiceError("Product name is required.", status=400)

    cat, subcat = _resolve_category_refs(data)
    if not cat:
        raise StaffServiceError("Please select a valid active category.", status=400)

    try:
        price = Decimal(str(data.get("price") or "")).quantize(Decimal("0.01"))
    except (InvalidOperation, ValueError):
        raise StaffServiceError("Enter a valid product price.", status=400)
    if price <= Decimal("0.00"):
        raise StaffServiceError("Product price must be greater than zero.", status=400)

    orig_raw = data.get("original_price")
    if orig_raw not in (None, ""):
        try:
            orig_price = Decimal(str(orig_raw)).quantize(Decimal("0.01"))
        except (InvalidOperation, ValueError):
            raise StaffServiceError("Enter a valid original MRP.", status=400)
        if orig_price < price:
            raise StaffServiceError("Original price cannot be less than selling price.", status=400)
    else:
        orig_price = price

    try:
        stock = int(data.get("stock", 0))
    except (TypeError, ValueError):
        raise StaffServiceError("Stock must be a valid integer.", status=400)
    if stock < 0:
        raise StaffServiceError("Stock cannot be negative.", status=400)

    image_url = str(data.get("image_url") or "").strip()
    if image_url:
        try:
            image_url = validate_direct_image_url(image_url) or ""
        except Exception as exc:
            raise StaffServiceError(str(exc), status=400)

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
            vendor=None,
            approval_status="approved",
            is_active=True,
        )
        if uploaded_image is not None:
            product.image = uploaded_image
        product.full_clean(exclude=["product_number", "category", "subcategory"])
        product.save()
        purge_homepage_cache()
        return product


def update_staff_product(profile, product: Product, data: dict, uploaded_image=None) -> Product:
    can_edit = profile.has_perm_flag("can_edit_products")
    can_inv = profile.has_perm_flag("can_manage_inventory")
    if not (can_edit or can_inv):
        raise StaffServiceError("You do not have permission to modify products.", status=403)

    if not can_edit:
        # Inventory Manager can strictly update stock and availability only
        allowed_inv_keys = {"stock", "is_available", "csrfmiddlewaretoken"}
        extra_keys = {k for k in data.keys() if k not in allowed_inv_keys}
        if extra_keys or uploaded_image is not None:
            raise StaffServiceError(
                "Inventory permissions allow updating stock and availability only.",
                status=403,
            )

    with transaction.atomic():
        locked = Product.objects.select_for_update().get(pk=product.pk)

        if "stock" in data and data.get("stock") not in (None, ""):
            try:
                stock = int(data.get("stock"))
            except (TypeError, ValueError):
                raise StaffServiceError("Stock must be a valid integer.", status=400)
            if stock < 0:
                raise StaffServiceError("Stock cannot be negative.", status=400)
            locked.stock = stock
            locked.is_available = stock > 0

        if "is_available" in data and can_edit:
            raw_avail = data.get("is_available")
            if isinstance(raw_avail, bool):
                locked.is_available = raw_avail and locked.stock > 0
            elif str(raw_avail).lower() in ("true", "1", "on"):
                locked.is_available = locked.stock > 0
            elif str(raw_avail).lower() in ("false", "0"):
                locked.is_available = False

        if can_edit:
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
                    raise StaffServiceError("Enter a valid price.", status=400)
                if new_price <= Decimal("0.00"):
                    raise StaffServiceError("Price must be greater than zero.", status=400)
                locked.price = new_price
            if "original_price" in data and data.get("original_price") not in (None, ""):
                try:
                    new_orig = Decimal(str(data["original_price"])).quantize(Decimal("0.01"))
                except (InvalidOperation, ValueError):
                    raise StaffServiceError("Enter a valid original price.", status=400)
                if new_orig < locked.price:
                    raise StaffServiceError("Original price cannot be less than selling price.", status=400)
                locked.original_price = new_orig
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
                        raise StaffServiceError(str(exc), status=400)
                locked.image_url = img_u
            if uploaded_image is not None:
                locked.image = uploaded_image

        locked.save()
        purge_homepage_cache()
        return locked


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
        return locked_order

import os
from decimal import Decimal, InvalidOperation

from django.db import transaction
from django.utils import timezone

from Homepage.signals import purge_homepage_cache
from products.admin import validate_direct_image_url
from products.forms import ALLOWED_IMAGE_EXTENSIONS, MAX_UPLOAD_IMAGE_BYTES, PortalProductForm
from products.models import Category, Product, ProductImage, Subcategory

FOOD_SENSITIVE_FIELDS = (
    "is_food_item",
    "dietary_preference",
    "ingredients",
    "allergen_info",
    "storage_instructions",
    "manufacture_date",
    "best_before_info",
    "manufacturer_packer_details",
    "fssai_license_number",
)


class CatalogServiceError(Exception):
    def __init__(self, message: str, status: int = 400):
        super().__init__(message)
        self.message = message
        self.status = status


def validate_uploaded_image_file(uploaded_image):
    if uploaded_image is None:
        return
    if getattr(uploaded_image, "size", 0) > MAX_UPLOAD_IMAGE_BYTES:
        raise CatalogServiceError("Image file must be smaller than 10 MB.", status=400)
    ext = os.path.splitext(getattr(uploaded_image, "name", "") or "")[1].lower()
    if ext not in ALLOWED_IMAGE_EXTENSIONS:
        raise CatalogServiceError("Supported image formats are JPG, PNG, WEBP, and GIF.", status=400)


def resolve_category_and_subcategory(data):
    cat = None
    subcat = None
    cat_id = data.get("category_id") or data.get("category_ref")
    raw_category = data.get("category")
    if not cat_id and raw_category not in (None, "") and str(raw_category).strip().isdigit():
        cat_id = int(str(raw_category).strip())
    if cat_id:
        cat = Category.objects.filter(pk=cat_id, is_active=True).first()
        if not cat:
            raise CatalogServiceError("Selected category does not exist or is inactive.", status=400)
    elif raw_category:
        cat = Category.objects.filter(name__iexact=str(raw_category).strip(), is_active=True).first()

    sub_id = data.get("subcategory_id") or data.get("subcategory_ref")
    raw_sub = data.get("subcategory")
    if not sub_id and raw_sub not in (None, "") and str(raw_sub).strip().isdigit():
        sub_id = int(str(raw_sub).strip())
    if sub_id:
        subcat = Subcategory.objects.filter(pk=sub_id, is_active=True).first()
        if not subcat:
            raise CatalogServiceError("Selected subcategory does not exist or is inactive.", status=400)
        if cat and subcat.category_id != cat.id:
            raise CatalogServiceError("Selected subcategory does not belong to the chosen category.", status=400)
        if not cat:
            cat = subcat.category

    return cat, subcat


def _is_truthy(val) -> bool:
    if isinstance(val, bool):
        return val
    return str(val or "").strip().lower() in ("true", "1", "on", "yes")


def _extract_decimal(val, label: str, required: bool = False):
    if val in (None, ""):
        if required:
            raise CatalogServiceError(f"{label} is required.", status=400)
        return None
    try:
        dec = Decimal(str(val)).quantize(Decimal("0.01"))
    except (InvalidOperation, ValueError):
        raise CatalogServiceError(f"Enter a valid {label.lower()}.", status=400)
    if dec <= Decimal("0.00"):
        raise CatalogServiceError(f"{label} must be greater than zero.", status=400)
    return dec


def _extract_int(val, label: str, allow_none: bool = False, min_val: int = 0):
    if val in (None, ""):
        if allow_none:
            return None
        return 0
    try:
        parsed = int(val)
    except (TypeError, ValueError):
        raise CatalogServiceError(f"{label} must be a valid integer.", status=400)
    if parsed < min_val:
        raise CatalogServiceError(f"{label} cannot be less than {min_val}.", status=400)
    return parsed


def _attach_gallery_images(product: Product, gallery_files):
    if not gallery_files:
        return
    start_order = product.gallery_images.count()
    for offset, gfile in enumerate(gallery_files[:10]):
        validate_uploaded_image_file(gfile)
        ProductImage.objects.create(
            product=product,
            image=gfile,
            alt_text=product.name,
            display_order=start_order + offset,
            is_primary=False,
        )


def _has_compliance_sensitive_fields(product: Product) -> bool:
    return bool(product.is_food_applicable)


def create_submitted_product(
    *,
    submitted_by_user,
    data: dict,
    uploaded_image=None,
    gallery_files=None,
    vendor=None,
) -> Product:
    """
    Create a product using shared Admin-aligned validation.
    Enforces ownership and mandatory Admin approval for Staff submissions,
    default Vendor submissions, and compliance-sensitive food items.
    """
    name = str(data.get("name") or "").strip()
    if not name:
        raise CatalogServiceError("Product name is required.", status=400)

    cat, subcat = resolve_category_and_subcategory(data)
    if not cat:
        raise CatalogServiceError("Please select a valid active category.", status=400)

    price = _extract_decimal(data.get("price"), "Selling price", required=True)
    orig_price = _extract_decimal(data.get("original_price"), "Original MRP", required=False) or price
    if orig_price < price:
        raise CatalogServiceError("Original price cannot be less than selling price.", status=400)

    stock = _extract_int(data.get("stock", 0), "Stock", allow_none=False, min_val=0)
    unit_val_raw = data.get("unit_value")
    unit_value = _extract_decimal(unit_val_raw, "Unit quantity", required=False) if unit_val_raw not in (None, "") else None
    pieces_count = _extract_int(data.get("pieces_count"), "Pieces count", allow_none=True, min_val=1)

    validate_uploaded_image_file(uploaded_image)
    image_url = str(data.get("image_url") or "").strip()
    if image_url:
        try:
            image_url = validate_direct_image_url(image_url) or ""
        except Exception as exc:
            raise CatalogServiceError(str(exc), status=400)

    unit_type = str(data.get("unit_type") or "none").strip() or "none"
    valid_unit_types = {k for k, _ in Product.UNIT_TYPE_CHOICES}
    if unit_type not in valid_unit_types:
        unit_type = "none"

    product_type = str(data.get("product_type") or "simple").strip() or "simple"
    if product_type not in ("simple", "variable"):
        product_type = "simple"

    dietary = str(data.get("dietary_preference") or "").strip()
    valid_diets = {k for k, _ in Product.DIETARY_CHOICES}
    if dietary not in valid_diets:
        raise CatalogServiceError("Invalid dietary preference selection.", status=400)

    is_food_item = _is_truthy(data.get("is_food_item")) or bool(cat.is_food_category)
    mfg_date = data.get("manufacture_date") or None
    if isinstance(mfg_date, str):
        mfg_date = mfg_date.strip() or None

    product = Product(
        name=name,
        product_number=str(data.get("product_number") or "").strip(),
        barcode=str(data.get("barcode") or "").strip(),
        brand=str(data.get("brand") or "").strip(),
        description=str(data.get("description") or "").strip(),
        category=cat.name,
        category_ref=cat,
        subcategory=subcat.name if subcat else "",
        subcategory_ref=subcat,
        product_type=product_type,
        unit_type=unit_type,
        unit=str(data.get("unit") or "").strip(),
        unit_value=unit_value,
        pack_size=str(data.get("pack_size") or "").strip(),
        pieces_count=pieces_count,
        price=price,
        original_price=orig_price,
        stock=stock,
        is_available=bool(stock > 0),
        image_url=image_url,
        vendor=vendor,
        submitted_by=submitted_by_user,
        is_food_item=is_food_item,
        dietary_preference=dietary,
        ingredients=str(data.get("ingredients") or "").strip(),
        allergen_info=str(data.get("allergen_info") or "").strip(),
        storage_instructions=str(data.get("storage_instructions") or "").strip(),
        manufacture_date=mfg_date,
        best_before_info=str(data.get("best_before_info") or "").strip(),
        manufacturer_packer_details=str(data.get("manufacturer_packer_details") or "").strip(),
        fssai_license_number=str(data.get("fssai_license_number") or "").strip(),
    )

    if uploaded_image is not None:
        product.image = uploaded_image

    # Compliance & governance:
    # - Staff submissions always require Admin review.
    # - Vendor submissions require Admin review unless vendor.can_publish_directly AND non-food-compliance item.
    if vendor is not None and vendor.can_publish_directly and not _has_compliance_sensitive_fields(product):
        product.approval_status = "approved"
        product.is_active = True
    else:
        product.approval_status = "pending"
        product.is_active = False

    with transaction.atomic():
        product.full_clean(exclude=["product_number", "category", "subcategory"])
        product.save()
        _attach_gallery_images(product, gallery_files)
        if product.approval_status == "approved" and product.is_active:
            purge_homepage_cache()
        return product


def update_submitted_product(
    *,
    locked_product: Product,
    data: dict,
    uploaded_image=None,
    gallery_files=None,
    allow_full_edit: bool = True,
    resubmit_on_rejected: bool = True,
    force_pending_on_vendor_compliance: bool = False,
) -> Product:
    """
    Shared update routine used by Staff/Vendor services.
    When `allow_full_edit` is False (Inventory Manager), restricts edits strictly to `stock` and `is_available`.
    """
    validate_uploaded_image_file(uploaded_image)

    if not allow_full_edit:
        if "stock" in data and data.get("stock") not in (None, ""):
            stock = _extract_int(data.get("stock"), "Stock", allow_none=False, min_val=0)
            locked_product.stock = stock
            locked_product.is_available = stock > 0
        if "is_available" in data:
            locked_product.is_available = _is_truthy(data.get("is_available")) and locked_product.stock > 0
        locked_product.save()
        if locked_product.approval_status == "approved" and locked_product.is_active:
            purge_homepage_cache()
        return locked_product

    if "name" in data and str(data.get("name") or "").strip():
        locked_product.name = str(data["name"]).strip()
    if "product_number" in data:
        locked_product.product_number = str(data.get("product_number") or "").strip()
    if "barcode" in data:
        locked_product.barcode = str(data.get("barcode") or "").strip()
    if "brand" in data:
        locked_product.brand = str(data.get("brand") or "").strip()
    if "description" in data:
        locked_product.description = str(data.get("description") or "").strip()
    if "unit" in data:
        locked_product.unit = str(data.get("unit") or "").strip()
    if "pack_size" in data:
        locked_product.pack_size = str(data.get("pack_size") or "").strip()
    if "unit_type" in data and str(data.get("unit_type") or "").strip() in {k for k, _ in Product.UNIT_TYPE_CHOICES}:
        locked_product.unit_type = str(data["unit_type"]).strip()
    if "unit_value" in data:
        uv = data.get("unit_value")
        locked_product.unit_value = _extract_decimal(uv, "Unit quantity", required=False) if uv not in (None, "") else None
    if "pieces_count" in data:
        locked_product.pieces_count = _extract_int(data.get("pieces_count"), "Pieces count", allow_none=True, min_val=1)

    if any(k in data for k in ("category", "category_id", "category_ref", "subcategory", "subcategory_id", "subcategory_ref")):
        cat, subcat = resolve_category_and_subcategory(data)
        if cat:
            locked_product.category_ref = cat
            locked_product.category = cat.name
        if "subcategory_id" in data or "subcategory_ref" in data or "subcategory" in data:
            locked_product.subcategory_ref = subcat
            locked_product.subcategory = subcat.name if subcat else ""

    if "price" in data and data.get("price") not in (None, ""):
        locked_product.price = _extract_decimal(data.get("price"), "Selling price", required=True)
    if "original_price" in data and data.get("original_price") not in (None, ""):
        locked_product.original_price = _extract_decimal(data.get("original_price"), "Original MRP", required=False)
    if locked_product.original_price and locked_product.price and locked_product.original_price < locked_product.price:
        raise CatalogServiceError("Original price cannot be less than selling price.", status=400)

    if "stock" in data and data.get("stock") not in (None, ""):
        stock = _extract_int(data.get("stock"), "Stock", allow_none=False, min_val=0)
        locked_product.stock = stock
        locked_product.is_available = stock > 0
    if "is_available" in data:
        locked_product.is_available = _is_truthy(data.get("is_available")) and locked_product.stock > 0

    if "image_url" in data:
        img_u = str(data.get("image_url") or "").strip()
        if img_u:
            try:
                img_u = validate_direct_image_url(img_u) or ""
            except Exception as exc:
                raise CatalogServiceError(str(exc), status=400)
        locked_product.image_url = img_u
    if uploaded_image is not None:
        locked_product.image = uploaded_image

    # Food fields
    if "is_food_item" in data:
        locked_product.is_food_item = _is_truthy(data.get("is_food_item"))
    if "dietary_preference" in data:
        diet = str(data.get("dietary_preference") or "").strip()
        if diet not in {k for k, _ in Product.DIETARY_CHOICES}:
            raise CatalogServiceError("Invalid dietary preference selection.", status=400)
        locked_product.dietary_preference = diet
    for text_field in (
        "ingredients",
        "allergen_info",
        "storage_instructions",
        "best_before_info",
        "manufacturer_packer_details",
        "fssai_license_number",
    ):
        if text_field in data:
            setattr(locked_product, text_field, str(data.get(text_field) or "").strip())
    if "manufacture_date" in data:
        mfg_raw = data.get("manufacture_date")
        locked_product.manufacture_date = mfg_raw.strip() if isinstance(mfg_raw, str) and mfg_raw.strip() else (mfg_raw or None)

    if resubmit_on_rejected and locked_product.approval_status == "rejected":
        locked_product.approval_status = "pending"
        locked_product.is_active = False
        locked_product.rejection_reason = ""
    elif force_pending_on_vendor_compliance and _has_compliance_sensitive_fields(locked_product) and locked_product.vendor_id:
        # Compliance-sensitive updates by vendors enter review
        locked_product.approval_status = "pending"
        locked_product.is_active = False

    locked_product.full_clean(exclude=["product_number", "category", "subcategory"])
    locked_product.save()
    _attach_gallery_images(locked_product, gallery_files)
    if locked_product.approval_status == "approved" and locked_product.is_active:
        purge_homepage_cache()
    return locked_product


def approve_product_submission(admin_user, product: Product) -> Product:
    if not (admin_user and admin_user.is_authenticated and admin_user.is_staff):
        raise CatalogServiceError("Only authorized Administrators can approve product submissions.", status=403)
    with transaction.atomic():
        locked = Product.objects.select_for_update().get(pk=product.pk)
        locked.approval_status = "approved"
        locked.is_active = True
        locked.rejection_reason = ""
        locked.reviewed_by = admin_user
        locked.reviewed_at = timezone.now()
        locked.save()
    purge_homepage_cache()
    return locked


def reject_product_submission(admin_user, product: Product, rejection_reason: str) -> Product:
    if not (admin_user and admin_user.is_authenticated and admin_user.is_staff):
        raise CatalogServiceError("Only authorized Administrators can reject product submissions.", status=403)
    clean_reason = str(rejection_reason or "").strip()
    if not clean_reason:
        raise CatalogServiceError("A rejection reason is required when rejecting a submission.", status=400)
    with transaction.atomic():
        locked = Product.objects.select_for_update().get(pk=product.pk)
        locked.approval_status = "rejected"
        locked.is_active = False
        locked.rejection_reason = clean_reason
        locked.reviewed_by = admin_user
        locked.reviewed_at = timezone.now()
        locked.save()
    purge_homepage_cache()
    return locked


def serialize_product_submission(product: Product) -> dict:
    return {
        "id": product.id,
        "name": product.name,
        "product_number": product.product_number or "",
        "barcode": product.barcode or "",
        "brand": product.brand or "",
        "description": product.description or "",
        "category_id": product.category_ref_id,
        "category": product.category_ref.name if product.category_ref else product.category,
        "subcategory_id": product.subcategory_ref_id,
        "subcategory": product.subcategory_ref.name if product.subcategory_ref else product.subcategory,
        "pack_size": product.display_pack_label,
        "unit": product.unit or "",
        "unit_value": str(product.unit_value) if product.unit_value is not None else "",
        "pieces_count": product.pieces_count,
        "price": str(product.price),
        "original_price": str(product.original_price or product.price),
        "stock": product.stock,
        "is_available": product.is_available,
        "is_active": product.is_active,
        "approval_status": product.approval_status,
        "rejection_reason": product.rejection_reason or "",
        "submitted_by": product.submitted_by.username if product.submitted_by else None,
        "vendor_id": product.vendor.vendor_id if product.vendor_id else None,
        "shop_name": product.vendor.shop.name if product.vendor_id else "TipsyCart Store",
        "reviewed_by": product.reviewed_by.username if product.reviewed_by_id else None,
        "reviewed_at": product.reviewed_at.isoformat() if product.reviewed_at else None,
        "image_url": product.get_image_url(),
        "is_food_item": product.is_food_applicable,
        "dietary_preference": product.dietary_preference or "",
        "ingredients": product.ingredients or "",
        "allergen_info": product.allergen_info or "",
        "storage_instructions": product.storage_instructions or "",
        "manufacture_date": product.manufacture_date.isoformat() if product.manufacture_date else None,
        "best_before_info": product.best_before_info or "",
        "manufacturer_packer_details": product.manufacturer_packer_details or "",
        "fssai_license_number": product.fssai_license_number or "",
        "created_at": product.created_at.isoformat(),
    }

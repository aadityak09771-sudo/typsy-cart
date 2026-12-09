import json
import os
from decimal import Decimal, InvalidOperation

from django.db import transaction
from django.db.models import Q
from django.utils import timezone

from Homepage.signals import purge_homepage_cache
from products.admin import validate_direct_image_url
from products.forms import ALLOWED_IMAGE_EXTENSIONS, MAX_UPLOAD_IMAGE_BYTES, PortalProductForm
from products.models import (
    Category,
    ColorMaster,
    Product,
    ProductColour,
    ProductColourImage,
    ProductImage,
    ProductSize,
    ProductVariant,
    ProductVariantImage,
    Subcategory,
)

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


def resolve_category_and_subcategory(data, *, submitted_by_user=None, vendor=None):
    cat = None
    subcat = None
    cat_filter = Q(is_active=True, approval_status="approved")
    sub_filter = Q(is_active=True, approval_status="approved")
    if vendor is not None:
        cat_filter |= Q(submitted_by_vendor=vendor, approval_status="pending")
        sub_filter |= Q(submitted_by_vendor=vendor, approval_status="pending")
    if submitted_by_user is not None:
        cat_filter |= Q(submitted_by=submitted_by_user, approval_status="pending")
        sub_filter |= Q(submitted_by=submitted_by_user, approval_status="pending")

    cat_id = data.get("category_id") or data.get("category_ref")
    raw_category = data.get("category")
    if not cat_id and raw_category not in (None, "") and str(raw_category).strip().isdigit():
        cat_id = int(str(raw_category).strip())
    if cat_id:
        cat = Category.objects.filter(cat_filter, pk=cat_id).first()
        if not cat:
            raise CatalogServiceError("Selected category does not exist or is inactive.", status=400)
    elif raw_category:
        cat = Category.objects.filter(cat_filter, name__iexact=str(raw_category).strip()).first()

    sub_id = data.get("subcategory_id") or data.get("subcategory_ref")
    raw_sub = data.get("subcategory")
    if not sub_id and raw_sub not in (None, "") and str(raw_sub).strip().isdigit():
        sub_id = int(str(raw_sub).strip())
    if sub_id:
        subcat = Subcategory.objects.filter(sub_filter, pk=sub_id).first()
        if not subcat:
            raise CatalogServiceError("Selected subcategory does not exist or is inactive.", status=400)
        if cat and subcat.category_id != cat.id:
            raise CatalogServiceError("Selected subcategory does not belong to the chosen category.", status=400)
        if not cat:
            cat = subcat.category

    return cat, subcat


def _sync_discount_and_prices(
    orig_raw,
    price_raw,
    discount_enabled_raw,
    discount_type_raw,
    discount_value_raw,
    *,
    require_price: bool = True,
):
    """Mirror Admin two-way MRP / Discount / Selling Price calculation."""
    price = _extract_decimal(price_raw, "Selling price", required=False)
    orig_price = _extract_decimal(orig_raw, "Original MRP", required=False)
    disc_enabled = _is_truthy(discount_enabled_raw)
    disc_type = str(discount_type_raw or "percentage").strip()
    if disc_type not in ("percentage", "fixed"):
        disc_type = "percentage"
    disc_val = Decimal("0.00")
    if discount_value_raw not in (None, ""):
        try:
            disc_val = Decimal(str(discount_value_raw)).quantize(Decimal("0.01"))
        except (InvalidOperation, ValueError):
            raise CatalogServiceError("Enter a valid discount value.", status=400)
        if disc_val < Decimal("0.00"):
            raise CatalogServiceError("Discount value cannot be negative.", status=400)

    if disc_enabled and disc_val > Decimal("0.00"):
        if disc_type == "percentage" and disc_val > Decimal("99.00"):
            raise CatalogServiceError("Percentage discount cannot exceed 99%.", status=400)
        if disc_type == "fixed" and orig_price and disc_val >= orig_price:
            raise CatalogServiceError("Fixed discount cannot equal or exceed original MRP.", status=400)

    if price is None:
        if orig_price is not None and orig_price > Decimal("0.00"):
            if disc_enabled and disc_val > Decimal("0.00"):
                if disc_type == "percentage":
                    pct = min(Decimal("99.00"), max(Decimal("0.00"), disc_val))
                    price = max(Decimal("1.00"), round(orig_price * (Decimal("100.00") - pct) / Decimal("100.00"), 2))
                else:
                    price = max(Decimal("1.00"), round(orig_price - disc_val, 2))
            else:
                price = orig_price
        elif require_price:
            raise CatalogServiceError("Selling price or Original MRP is required.", status=400)

    if orig_price is None and price is not None:
        orig_price = price

    if orig_price is not None and price is not None and orig_price < price:
        raise CatalogServiceError("Original price cannot be less than selling price.", status=400)

    if orig_price and price and orig_price > price:
        disc_enabled = True
        if (
            disc_type == "fixed"
            and disc_val > Decimal("0.00")
            and max(Decimal("1.00"), round(orig_price - disc_val, 2)) == price
        ):
            pass
        else:
            disc_type = "percentage"
            disc_val = round(((orig_price - price) / orig_price) * Decimal("100.00"), 2)
    elif not (disc_enabled and disc_val > Decimal("0.00")):
        disc_enabled = False
        disc_val = Decimal("0.00")

    return orig_price, price, disc_enabled, disc_type, disc_val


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
    for offset, gfile in enumerate(gallery_files[:12]):
        validate_uploaded_image_file(gfile)
        ProductImage.objects.create(
            product=product,
            image=gfile,
            alt_text=product.name,
            display_order=start_order + offset,
            is_primary=False,
        )


def _manage_existing_gallery_and_extras(product: Product, data, files=None):
    """Apply gallery updates, similar_products, and full variable colours/sizes/variants when provided."""
    # Gallery item updates (primary, delete, order)
    primary_gal_id = data.get("gallery_primary_id")
    if primary_gal_id and str(primary_gal_id).isdigit():
        gid = int(primary_gal_id)
        product.gallery_images.filter(is_primary=True).exclude(pk=gid).update(is_primary=False)
        product.gallery_images.filter(pk=gid).update(is_primary=True)

    for gimg in list(product.gallery_images.all()):
        if str(data.get(f"gallery_delete_{gimg.id}") or "") == "1":
            gimg.delete()
        else:
            ord_raw = data.get(f"gallery_order_{gimg.id}")
            if ord_raw not in (None, "") and str(ord_raw).strip().isdigit():
                new_ord = int(str(ord_raw).strip())
                if gimg.display_order != new_ord:
                    gimg.display_order = new_ord
                    gimg.save(update_fields=["display_order"])

    # Similar products / linked styles
    if "similar_products" in data or "tc_similar_submitted" in data:
        if hasattr(data, "getlist"):
            raw_ids = data.getlist("similar_products")
        else:
            raw_val = data.get("similar_products")
            raw_ids = raw_val if isinstance(raw_val, (list, tuple)) else ([raw_val] if raw_val else [])
        valid_ids = [int(x) for x in raw_ids if str(x).strip().isdigit() and int(x) != product.id]
        if valid_ids:
            similar_qs = Product.objects.filter(pk__in=valid_ids, is_active=True, approval_status="approved")
            product.similar_products.set(similar_qs)
        else:
            product.similar_products.clear()

    # Variable Product Options (Colours, Sizes, Variants + Multi-Images)
    has_var_payload = any(k in data for k in ("tc_colours_json", "tc_sizes_json", "tc_variants_json"))
    if not has_var_payload:
        return

    def _parse_json_list(key):
        raw = data.get(key)
        if not raw:
            return []
        if isinstance(raw, list):
            return raw
        try:
            parsed = json.loads(raw)
            return parsed if isinstance(parsed, list) else []
        except (TypeError, ValueError):
            raise CatalogServiceError(f"Invalid format submitted for {key}.", status=400)

    colours_data = _parse_json_list("tc_colours_json")
    sizes_data = _parse_json_list("tc_sizes_json")
    variants_data = _parse_json_list("tc_variants_json")

    colour_map: dict[str, ProductColour] = {}
    for idx, c_item in enumerate(colours_data):
        if not isinstance(c_item, dict):
            continue
        cid = c_item.get("id")
        if c_item.get("_deleted"):
            if cid and str(cid).isdigit():
                ProductColour.objects.filter(pk=int(cid), product=product).delete()
            continue
        c_name = str(c_item.get("name") or "").strip()
        if not c_name:
            continue
        cm_id = c_item.get("color_master_id")
        cm_obj = ColorMaster.objects.filter(pk=int(cm_id)).first() if cm_id and str(cm_id).isdigit() else None
        c_code = str(c_item.get("color_code") or (cm_obj.hex_code if cm_obj else "#000000")).strip() or "#000000"
        if not c_code.startswith("#"):
            c_code = f"#{c_code}"
        c_order = _extract_int(c_item.get("display_order", idx), "Colour order", min_val=0)
        c_active = bool(c_item.get("is_active", True))

        colour_obj = None
        if cid and str(cid).isdigit():
            colour_obj = ProductColour.objects.filter(pk=int(cid), product=product).first()
        if colour_obj is None:
            colour_obj = ProductColour(product=product)
        colour_obj.color_master = cm_obj
        colour_obj.name = c_name
        colour_obj.color_code = c_code.upper()
        colour_obj.display_order = c_order
        colour_obj.is_active = c_active
        colour_obj.save()

        client_key = str(c_item.get("client_key") or f"c_{idx}")
        colour_map[client_key] = colour_obj
        colour_map[str(colour_obj.id)] = colour_obj
        colour_map[c_name.lower()] = colour_obj

        # Delete / Primary / Upload colour images
        for del_id in (c_item.get("delete_image_ids") or []):
            if str(del_id).isdigit():
                ProductColourImage.objects.filter(pk=int(del_id), colour=colour_obj).delete()
        prim_id = c_item.get("primary_image_id")
        if prim_id and str(prim_id).isdigit():
            pid = int(prim_id)
            colour_obj.images.filter(is_primary=True).exclude(pk=pid).update(is_primary=False)
            colour_obj.images.filter(pk=pid).update(is_primary=True)

        if files:
            c_files = files.getlist(f"colour_files_{client_key}")
            if c_files:
                has_prim = colour_obj.images.filter(is_primary=True).exists()
                cur_max = colour_obj.images.count()
                for f_idx, f_obj in enumerate(c_files[:12]):
                    validate_uploaded_image_file(f_obj)
                    ProductColourImage.objects.create(
                        colour=colour_obj,
                        image=f_obj,
                        display_order=cur_max + f_idx + 1,
                        is_primary=(not has_prim and f_idx == 0),
                    )
        if colour_obj.images.exists() and not colour_obj.images.filter(is_primary=True).exists():
            first_ci = colour_obj.images.order_by("display_order", "id").first()
            if first_ci:
                first_ci.is_primary = True
                first_ci.save(update_fields=["is_primary"])

    size_map: dict[str, ProductSize] = {}
    for idx, s_item in enumerate(sizes_data):
        if not isinstance(s_item, dict):
            continue
        sid = s_item.get("id")
        if s_item.get("_deleted"):
            if sid and str(sid).isdigit():
                ProductSize.objects.filter(pk=int(sid), product=product).delete()
            continue
        s_name = str(s_item.get("name") or "").strip()
        if not s_name:
            continue
        s_order = _extract_int(s_item.get("display_order", idx), "Size order", min_val=0)
        s_active = bool(s_item.get("is_active", True))

        size_obj = None
        if sid and str(sid).isdigit():
            size_obj = ProductSize.objects.filter(pk=int(sid), product=product).first()
        if size_obj is None:
            size_obj = ProductSize(product=product)
        size_obj.name = s_name
        size_obj.display_order = s_order
        size_obj.is_active = s_active
        size_obj.save()

        client_key = str(s_item.get("client_key") or f"s_{idx}")
        size_map[client_key] = size_obj
        size_map[str(size_obj.id)] = size_obj
        size_map[s_name.lower()] = size_obj

    for idx, v_item in enumerate(variants_data):
        if not isinstance(v_item, dict):
            continue
        vid = v_item.get("id")
        if v_item.get("_deleted"):
            if vid and str(vid).isdigit():
                ProductVariant.objects.filter(pk=int(vid), product=product).delete()
            continue

        c_ref = str(v_item.get("colour_key") or v_item.get("colour_id") or "").strip()
        s_ref = str(v_item.get("size_key") or v_item.get("size_id") or "").strip()
        colour_obj = colour_map.get(c_ref) or (colour_map.get(c_ref.lower()) if c_ref else None)
        if not colour_obj and c_ref.isdigit():
            colour_obj = ProductColour.objects.filter(pk=int(c_ref), product=product).first()
        size_obj = size_map.get(s_ref) or (size_map.get(s_ref.lower()) if s_ref else None)
        if not size_obj and s_ref.isdigit():
            size_obj = ProductSize.objects.filter(pk=int(s_ref), product=product).first()

        v_orig, v_price, v_disc_on, v_disc_type, v_disc_val = _sync_discount_and_prices(
            v_item.get("original_price"),
            v_item.get("price") or product.price,
            v_item.get("discount_enabled"),
            v_item.get("discount_type"),
            v_item.get("discount_value"),
            require_price=True,
        )
        v_stock = _extract_int(v_item.get("stock", 0), "Variant stock", min_val=0)
        v_name = str(v_item.get("variant_name") or "").strip()
        v_sku = str(v_item.get("sku") or "").strip()
        v_active = bool(v_item.get("is_active", True))
        v_img_url = str(v_item.get("image_url") or "").strip()
        if v_img_url:
            try:
                v_img_url = validate_direct_image_url(v_img_url) or ""
            except Exception as exc:
                raise CatalogServiceError(str(exc), status=400)

        var_obj = None
        if vid and str(vid).isdigit():
            var_obj = ProductVariant.objects.filter(pk=int(vid), product=product).first()
        if var_obj is None:
            # Avoid violating unique_together (product, colour, size)
            var_obj = ProductVariant.objects.filter(product=product, colour=colour_obj, size=size_obj).first()
        if var_obj is None:
            var_obj = ProductVariant(product=product)

        var_obj.colour = colour_obj
        var_obj.size = size_obj
        var_obj.variant_name = v_name
        var_obj.sku = v_sku
        var_obj.original_price = v_orig
        var_obj.price = v_price
        var_obj.discount_enabled = v_disc_on
        var_obj.discount_type = v_disc_type
        var_obj.discount_value = v_disc_val
        var_obj.stock = v_stock
        var_obj.is_active = v_active
        if v_img_url:
            var_obj.image_url = v_img_url

        client_key = str(v_item.get("client_key") or f"v_{idx}")
        if files and f"variant_primary_file_{client_key}" in files:
            v_prim = files[f"variant_primary_file_{client_key}"]
            validate_uploaded_image_file(v_prim)
            var_obj.image = v_prim
        var_obj.save()

        for del_id in (v_item.get("delete_image_ids") or []):
            if str(del_id).isdigit():
                ProductVariantImage.objects.filter(pk=int(del_id), variant=var_obj).delete()
        v_prim_id = v_item.get("primary_image_id")
        if v_prim_id and str(v_prim_id).isdigit():
            vp_id = int(v_prim_id)
            var_obj.images.filter(is_primary=True).exclude(pk=vp_id).update(is_primary=False)
            var_obj.images.filter(pk=vp_id).update(is_primary=True)

        if files:
            v_files = files.getlist(f"variant_files_{client_key}")
            if v_files:
                has_v_prim = var_obj.images.filter(is_primary=True).exists()
                cur_max = var_obj.images.count()
                for f_idx, f_obj in enumerate(v_files[:12]):
                    validate_uploaded_image_file(f_obj)
                    ProductVariantImage.objects.create(
                        variant=var_obj,
                        image=f_obj,
                        display_order=cur_max + f_idx + 1,
                        is_primary=(not has_v_prim and f_idx == 0),
                    )
        if var_obj.images.exists() and not var_obj.images.filter(is_primary=True).exists():
            first_vi = var_obj.images.order_by("display_order", "id").first()
            if first_vi:
                first_vi.is_primary = True
                first_vi.save(update_fields=["is_primary"])


def _has_compliance_sensitive_fields(product: Product) -> bool:
    return bool(product.is_food_applicable)


def create_submitted_product(
    *,
    submitted_by_user,
    data: dict,
    uploaded_image=None,
    gallery_files=None,
    files=None,
    vendor=None,
) -> Product:
    """
    Create a product using shared Admin-aligned validation.
    Enforces ownership and mandatory Admin approval for Staff submissions,
    default Vendor submissions, compliance-sensitive food items, and pending taxonomy.
    """
    name = str(data.get("name") or "").strip()
    if not name:
        raise CatalogServiceError("Product name is required.", status=400)

    cat, subcat = resolve_category_and_subcategory(data, submitted_by_user=submitted_by_user, vendor=vendor)
    if not cat:
        raise CatalogServiceError("Please select a valid active category.", status=400)

    product_type = str(data.get("product_type") or "simple").strip() or "simple"
    if product_type not in ("simple", "variable"):
        product_type = "simple"

    orig_price, price, disc_enabled, disc_type, disc_val = _sync_discount_and_prices(
        data.get("original_price"),
        data.get("price"),
        data.get("discount_enabled"),
        data.get("discount_type"),
        data.get("discount_value"),
        require_price=(product_type != "variable"),
    )
    price_deferred = price is None
    if price is None:
        price = Decimal("0.00")
        orig_price = Decimal("0.00")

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

    variant_display_style = str(data.get("variant_display_style") or "colour").strip() or "colour"
    if variant_display_style not in {k for k, _ in Product.VARIANT_DISPLAY_CHOICES}:
        variant_display_style = "colour"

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
        variant_display_style=variant_display_style,
        unit_type=unit_type,
        unit=str(data.get("unit") or "").strip(),
        unit_value=unit_value,
        pack_size=str(data.get("pack_size") or "").strip(),
        pieces_count=pieces_count,
        price=price,
        original_price=orig_price,
        discount_enabled=disc_enabled,
        discount_type=disc_type,
        discount_value=disc_val,
        stock=stock,
        is_available=bool(_is_truthy(data.get("is_available", True)) and stock > 0),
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
    # - Submissions inside pending Category/Subcategory always require Admin review.
    # - Vendor submissions require Admin review unless vendor.can_publish_directly AND non-food-compliance item.
    uses_pending_taxonomy = (
        cat.approval_status != "approved"
        or (subcat is not None and subcat.approval_status != "approved")
    )
    if (
        vendor is not None
        and vendor.can_publish_directly
        and not _has_compliance_sensitive_fields(product)
        and not uses_pending_taxonomy
    ):
        product.approval_status = "approved"
        product.is_active = True
    else:
        product.approval_status = "pending"
        product.is_active = False

    with transaction.atomic():
        product.full_clean(exclude=["product_number", "category", "subcategory"])
        product.save()
        _attach_gallery_images(product, gallery_files)
        _manage_existing_gallery_and_extras(product, data, files=files)
        if product.product_type == "variable":
            active_vars = product.variants.filter(is_active=True)
            update_fields = []
            if price_deferred:
                min_var = active_vars.order_by("price", "id").first()
                if not min_var:
                    raise CatalogServiceError("Selling price or Original MRP is required.", status=400)
                product.price = min_var.price
                product.original_price = min_var.original_price or min_var.price
                update_fields.extend(["price", "original_price"])
            if _is_truthy(data.get("is_available", True)) and not product.is_available and active_vars.filter(stock__gt=0).exists():
                product.is_available = True
                update_fields.append("is_available")
                if product.stock == 0:
                    product.stock = sum(v.stock for v in active_vars)
                    update_fields.append("stock")
            if update_fields:
                product.save(update_fields=update_fields)
        if product.approval_status == "approved" and product.is_active:
            purge_homepage_cache()
        elif product.approval_status == "pending":
            from orders.notifications import notify_product_approval_requested

            notify_product_approval_requested(product, submitted_by_user=submitted_by_user)
        return product


def update_submitted_product(
    *,
    locked_product: Product,
    data: dict,
    uploaded_image=None,
    gallery_files=None,
    files=None,
    submitted_by_user=None,
    vendor=None,
    allow_full_edit: bool = True,
    resubmit_on_rejected: bool = True,
    force_pending_on_vendor_compliance: bool = False,
    force_pending_on_full_edit: bool = False,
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
    if "product_type" in data and str(data.get("product_type") or "").strip() in ("simple", "variable"):
        locked_product.product_type = str(data["product_type"]).strip()
    if "variant_display_style" in data and str(data.get("variant_display_style") or "").strip() in {
        k for k, _ in Product.VARIANT_DISPLAY_CHOICES
    }:
        locked_product.variant_display_style = str(data["variant_display_style"]).strip()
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
        cat, subcat = resolve_category_and_subcategory(
            data,
            submitted_by_user=submitted_by_user,
            vendor=vendor or locked_product.vendor,
        )
        if cat:
            locked_product.category_ref = cat
            locked_product.category = cat.name
        if "subcategory_id" in data or "subcategory_ref" in data or "subcategory" in data:
            locked_product.subcategory_ref = subcat
            locked_product.subcategory = subcat.name if subcat else ""

    if any(k in data for k in ("price", "original_price", "discount_enabled", "discount_type", "discount_value")):
        orig_in = data.get("original_price") if "original_price" in data else locked_product.original_price
        price_in = data.get("price") if "price" in data else locked_product.price
        disc_on_in = data.get("discount_enabled") if "discount_enabled" in data else locked_product.discount_enabled
        disc_type_in = data.get("discount_type") if "discount_type" in data else locked_product.discount_type
        disc_val_in = data.get("discount_value") if "discount_value" in data else locked_product.discount_value
        orig_p, sell_p, d_on, d_type, d_val = _sync_discount_and_prices(
            orig_in,
            price_in,
            disc_on_in,
            disc_type_in,
            disc_val_in,
            require_price=True,
        )
        locked_product.original_price = orig_p
        locked_product.price = sell_p
        locked_product.discount_enabled = d_on
        locked_product.discount_type = d_type
        locked_product.discount_value = d_val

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

    was_live = locked_product.approval_status == "approved" and locked_product.is_active
    uses_pending_taxonomy = (
        (locked_product.category_ref and locked_product.category_ref.approval_status != "approved")
        or (locked_product.subcategory_ref and locked_product.subcategory_ref.approval_status != "approved")
    )
    if uses_pending_taxonomy:
        locked_product.approval_status = "pending"
        locked_product.is_active = False
    elif force_pending_on_full_edit:
        locked_product.approval_status = "pending"
        locked_product.is_active = False
        locked_product.rejection_reason = ""
    elif resubmit_on_rejected and locked_product.approval_status == "rejected":
        locked_product.approval_status = "pending"
        locked_product.is_active = False
        locked_product.rejection_reason = ""
    elif force_pending_on_vendor_compliance and _has_compliance_sensitive_fields(locked_product) and locked_product.vendor_id:
        locked_product.approval_status = "pending"
        locked_product.is_active = False

    locked_product.full_clean(exclude=["product_number", "category", "subcategory"])
    locked_product.save()
    _attach_gallery_images(locked_product, gallery_files)
    _manage_existing_gallery_and_extras(locked_product, data, files=files)
    if (
        locked_product.product_type == "variable"
        and _is_truthy(data.get("is_available", True))
        and not locked_product.is_available
        and locked_product.variants.filter(is_active=True, stock__gt=0).exists()
    ):
        locked_product.is_available = True
        locked_product.save(update_fields=["is_available"])
    if was_live or (locked_product.approval_status == "approved" and locked_product.is_active):
        purge_homepage_cache()
    return locked_product


def approve_product_submission(admin_user, product: Product, *, approve_taxonomy: bool = False) -> Product:
    if not (admin_user and admin_user.is_authenticated and admin_user.is_staff):
        raise CatalogServiceError("Only authorized Administrators can approve product submissions.", status=403)
    now = timezone.now()
    with transaction.atomic():
        locked = Product.objects.select_for_update().select_related("category_ref", "subcategory_ref").get(pk=product.pk)
        if approve_taxonomy:
            if locked.category_ref and locked.category_ref.approval_status != "approved":
                cat = Category.objects.select_for_update().get(pk=locked.category_ref_id)
                cat.approval_status = "approved"
                cat.is_active = True
                cat.rejection_reason = ""
                cat.reviewed_by = admin_user
                cat.reviewed_at = now
                cat.save()
            if locked.subcategory_ref and locked.subcategory_ref.approval_status != "approved":
                sub = Subcategory.objects.select_for_update().get(pk=locked.subcategory_ref_id)
                sub.approval_status = "approved"
                sub.is_active = True
                sub.rejection_reason = ""
                sub.reviewed_by = admin_user
                sub.reviewed_at = now
                sub.save()

        locked.approval_status = "approved"
        locked.is_active = True
        locked.rejection_reason = ""
        locked.reviewed_by = admin_user
        locked.reviewed_at = now
        locked.save()
    purge_homepage_cache()
    from orders.notifications import notify_product_approval_decision

    notify_product_approval_decision(locked, approved=True)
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
    from orders.notifications import notify_product_approval_decision

    notify_product_approval_decision(locked, approved=False, reason=clean_reason)
    return locked


def create_submitted_category(
    *,
    submitted_by_user,
    data: dict,
    uploaded_image=None,
    vendor=None,
) -> Category:
    """Create a portal-submitted Category always entering Pending Approval (never live until Admin approves)."""
    name = str(data.get("name") or "").strip()
    if not name:
        raise CatalogServiceError("Category name is required.", status=400)
    if Category.objects.filter(name__iexact=name).exists():
        raise CatalogServiceError(f"A category named '{name}' already exists in TipsyCart.", status=400)

    validate_uploaded_image_file(uploaded_image)
    image_url = str(data.get("image_url") or "").strip()
    if image_url:
        try:
            image_url = validate_direct_image_url(image_url) or ""
        except Exception as exc:
            raise CatalogServiceError(str(exc), status=400)

    cat = Category(
        name=name,
        description=str(data.get("description") or "").strip(),
        image_url=image_url,
        is_food_category=_is_truthy(data.get("is_food_category")),
        is_active=False,
        approval_status="pending",
        submitted_by=submitted_by_user,
        submitted_by_vendor=vendor,
    )
    if uploaded_image is not None:
        cat.image = uploaded_image
    cat.save()
    return cat


def create_submitted_subcategory(
    *,
    submitted_by_user,
    data: dict,
    uploaded_image=None,
    vendor=None,
) -> Subcategory:
    """Create a portal-submitted Subcategory always entering Pending Approval (never live until Admin approves)."""
    name = str(data.get("name") or "").strip()
    if not name:
        raise CatalogServiceError("Subcategory name is required.", status=400)

    cat, _ = resolve_category_and_subcategory(
        {"category_id": data.get("category") or data.get("category_id")},
        submitted_by_user=submitted_by_user,
        vendor=vendor,
    )
    if not cat:
        raise CatalogServiceError("Please choose a valid parent Category.", status=400)
    if Subcategory.objects.filter(category=cat, name__iexact=name).exists():
        raise CatalogServiceError(f"Subcategory '{name}' already exists inside '{cat.name}'.", status=400)

    validate_uploaded_image_file(uploaded_image)
    image_url = str(data.get("image_url") or "").strip()
    if image_url:
        try:
            image_url = validate_direct_image_url(image_url) or ""
        except Exception as exc:
            raise CatalogServiceError(str(exc), status=400)

    sub = Subcategory(
        category=cat,
        name=name,
        description=str(data.get("description") or "").strip(),
        image_url=image_url,
        is_active=False,
        approval_status="pending",
        submitted_by=submitted_by_user,
        submitted_by_vendor=vendor,
    )
    if uploaded_image is not None:
        sub.image = uploaded_image
    sub.save()
    return sub


def approve_category_submission(admin_user, category: Category) -> Category:
    if not (admin_user and admin_user.is_authenticated and admin_user.is_staff):
        raise CatalogServiceError("Only authorized Administrators can approve categories.", status=403)
    with transaction.atomic():
        locked = Category.objects.select_for_update().get(pk=category.pk)
        locked.approval_status = "approved"
        locked.is_active = True
        locked.rejection_reason = ""
        locked.reviewed_by = admin_user
        locked.reviewed_at = timezone.now()
        locked.save()
    purge_homepage_cache()
    return locked


def reject_category_submission(admin_user, category: Category, rejection_reason: str) -> Category:
    if not (admin_user and admin_user.is_authenticated and admin_user.is_staff):
        raise CatalogServiceError("Only authorized Administrators can reject categories.", status=403)
    clean_reason = str(rejection_reason or "").strip()
    if not clean_reason:
        raise CatalogServiceError("A rejection reason is required when rejecting a category.", status=400)
    with transaction.atomic():
        locked = Category.objects.select_for_update().get(pk=category.pk)
        locked.approval_status = "rejected"
        locked.is_active = False
        locked.rejection_reason = clean_reason
        locked.reviewed_by = admin_user
        locked.reviewed_at = timezone.now()
        locked.save()
    purge_homepage_cache()
    return locked


def approve_subcategory_submission(admin_user, subcategory: Subcategory, *, approve_parent_category: bool = True) -> Subcategory:
    if not (admin_user and admin_user.is_authenticated and admin_user.is_staff):
        raise CatalogServiceError("Only authorized Administrators can approve subcategories.", status=403)
    now = timezone.now()
    with transaction.atomic():
        locked = Subcategory.objects.select_for_update().select_related("category").get(pk=subcategory.pk)
        if approve_parent_category and locked.category and locked.category.approval_status != "approved":
            parent = Category.objects.select_for_update().get(pk=locked.category_id)
            parent.approval_status = "approved"
            parent.is_active = True
            parent.rejection_reason = ""
            parent.reviewed_by = admin_user
            parent.reviewed_at = now
            parent.save()
        locked.approval_status = "approved"
        locked.is_active = True
        locked.rejection_reason = ""
        locked.reviewed_by = admin_user
        locked.reviewed_at = now
        locked.save()
    purge_homepage_cache()
    return locked


def reject_subcategory_submission(admin_user, subcategory: Subcategory, rejection_reason: str) -> Subcategory:
    if not (admin_user and admin_user.is_authenticated and admin_user.is_staff):
        raise CatalogServiceError("Only authorized Administrators can reject subcategories.", status=403)
    clean_reason = str(rejection_reason or "").strip()
    if not clean_reason:
        raise CatalogServiceError("A rejection reason is required when rejecting a subcategory.", status=400)
    with transaction.atomic():
        locked = Subcategory.objects.select_for_update().get(pk=subcategory.pk)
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


import json
import re
import logging
from decimal import Decimal

from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.core.files.storage import default_storage
from django.core.paginator import Paginator
from django.db import transaction
from django.db.models import F, Prefetch, Q
from django.http import HttpResponse, JsonResponse
from django.shortcuts import get_object_or_404, redirect
from django.views.decorators.cache import never_cache
from django.views.decorators.csrf import csrf_exempt
from django.views.decorators.http import require_GET, require_POST

from rest_framework.decorators import (
    api_view,
    authentication_classes,
    permission_classes,
)
from rest_framework.authentication import SessionAuthentication, TokenAuthentication
from rest_framework.permissions import AllowAny, IsAuthenticated

from delivery.models import DeliveryAssignment, OrderStatusHistory
from products.models import (
    Product,
    Category,
    Subcategory,
    ProductVariant,
    ProductColour,
    ProductSize,
    ColorMaster,
    optimize_image_url,
    _resolve_media_or_url,
    sync_product_stock_from_variants,
)

from .models import Cart, CartItem, Order, OrderItem, Coupon
from .photo_service import (
    BuildingPhotoError,
    attach_staged_photo_to_order,
    cleanup_expired_building_photos,
    delete_order_building_photo,
    delete_staged_photo_record,
    get_order_building_photo_url,
    get_staged_photo_record,
    is_user_authorized_for_building_photo,
    maybe_cleanup_expired_building_photos,
    stage_building_photo,
)
from .services import (
    CouponValidationError,
    check_coupon_rate_limit,
    has_non_empty_coupon_input,
    parse_single_coupon_code,
    record_coupon_abuse_attempt,
    record_coupon_redemption,
    sqlite_checkout_lock,
    sync_coupon_redemption_for_order_status,
    validate_and_calculate_coupon,
    validate_rider_tip,
)


logger = logging.getLogger(__name__)


def read_json_object(request):
    """Parse JSON and require an object/dictionary."""
    try:
        data = json.loads(request.body)
    except (json.JSONDecodeError, UnicodeDecodeError):
        return None

    return data if isinstance(data, dict) else None


def get_cart_count(cart):
    return sum(item.quantity for item in cart.items.all())


def _normalize_checkout_address_label(raw_label: str) -> str:
    cleaned = str(raw_label or "").strip().lower()
    mapping = {
        "house": "House",
        "home": "Home",
        "office": "Office",
        "work": "Work",
        "other": "Other",
    }
    return mapping.get(cleaned, "")


def _compose_checkout_address(house_flat: str, floor_num: str, building_street: str, area_locality: str) -> str:
    parts = []
    if house_flat:
        parts.append(house_flat)
    if floor_num:
        parts.append(f"Floor {floor_num}" if "floor" not in floor_num.lower() else floor_num)
    if building_street:
        parts.append(building_street)
    if area_locality:
        parts.append(area_locality)
    return ", ".join(parts)


def validate_delivery_details(data, *, require_coordinates=True):
    """Validate delivery fields shared by checkout endpoints."""
    house_flat_number = str(data.get("house_flat_number") or "").strip()[:120]
    floor_number = str(data.get("floor_number") or "").strip()[:60]
    building_street = str(data.get("building_street") or "").strip()[:180]
    area_locality = str(data.get("area_locality") or "").strip()[:180]
    delivery_instructions = str(data.get("delivery_instructions") or "").strip()[:250]
    raw_label = data.get("address_label") or data.get("address_type") or ""
    address_label = _normalize_checkout_address_label(raw_label)

    # Compose legacy `address` summary automatically if structured fields were sent without pre-joined `address`.
    effective_data = dict(data)
    raw_address = data.get("address")
    if (not isinstance(raw_address, str) or not raw_address.strip()) and (
        house_flat_number or building_street or area_locality
    ):
        effective_data["address"] = _compose_checkout_address(
            house_flat_number,
            floor_number,
            building_street,
            area_locality,
        )[:255]

    fields = (
        "full_name",
        "phone",
        "address",
        "city",
        "state",
        "pincode",
    )

    values = {}

    for field in fields:
        value = effective_data.get(field)

        if not isinstance(value, str):
            return None, "Please provide valid delivery details."

        value = value.strip()

        if not value:
            return None, "Please fill all delivery address fields."

        values[field] = value

    if len(values["full_name"]) > 150:
        return None, "Name is too long."

    if len(values["phone"]) > 15 or not re.fullmatch(
        r"[0-9]{10}", values["phone"]
    ):
        return None, "Enter a valid 10-digit phone number."

    if len(values["address"]) > 255:
        values["address"] = values["address"][:255]

    landmark = str(data.get("landmark") or "").strip()[:120]
    if landmark and landmark.lower() not in values["address"].lower():
        near_text = landmark if landmark.lower().startswith("near ") else f"Near {landmark}"
        values["address"] = f"{values['address']}, {near_text}"[:255]

    if len(values["city"]) > 100 or len(values["state"]) > 100:
        return None, "City or state is too long."

    if not re.fullmatch(r"[0-9]{6}", values["pincode"]):
        return None, "Enter a valid 6-digit PIN code."

    values["address_label"] = address_label or ("House" if (house_flat_number or building_street or area_locality) else "")
    values["house_flat_number"] = house_flat_number
    values["floor_number"] = floor_number
    values["building_street"] = building_street
    values["area_locality"] = area_locality
    values["delivery_instructions"] = delivery_instructions

    raw_lat = data.get("delivery_latitude") if "delivery_latitude" in data else data.get("latitude")
    raw_lng = data.get("delivery_longitude") if "delivery_longitude" in data else data.get("longitude")
    if raw_lat not in (None, "") or raw_lng not in (None, ""):
        from django.core.exceptions import ValidationError
        from accounts.models import validate_lat_lng_pair
        try:
            lat, lng = validate_lat_lng_pair(raw_lat, raw_lng)
        except ValidationError as exc:
            return None, exc.messages[0]
        values["delivery_latitude"] = lat
        values["delivery_longitude"] = lng

    if require_coordinates:
        from accounts.serviceability import validate_delivery_coordinates

        ok, err_msg, _ = validate_delivery_coordinates(
            values.get("delivery_latitude"),
            values.get("delivery_longitude"),
        )
        if not ok:
            return None, err_msg

    return values, None


def validate_mobile_order_items(raw_items):
    """Validate mobile and guest checkout product IDs, variant IDs, and quantities."""
    if not isinstance(raw_items, list) or not raw_items:
        return None, "Your cart is empty."

    if len(raw_items) > 50:
        return None, "Too many different products in one order."

    requested_items = []
    seen_keys = set()

    for entry in raw_items:
        if not isinstance(entry, dict):
            return None, "Invalid cart item."

        product_id = entry.get("product_id") or entry.get("id")
        quantity = entry.get("quantity")
        variant_id = entry.get("variant_id")

        if (
            isinstance(product_id, bool)
            or not isinstance(product_id, int)
            or product_id < 1
        ):
            return None, "Invalid product ID."

        if (
            isinstance(quantity, bool)
            or not isinstance(quantity, int)
            or quantity < 1
            or quantity > 100
        ):
            return None, "Quantity must be between 1 and 100."

        v_id = None
        if variant_id is not None and str(variant_id).strip() != "":
            try:
                v_id = int(variant_id)
            except (ValueError, TypeError):
                v_id = None

        key = (product_id, v_id)
        if key in seen_keys:
            return None, "Duplicate items in cart request."
        seen_keys.add(key)

        requested_items.append({
            "product_id": product_id,
            "variant_id": v_id,
            "quantity": quantity,
        })

    return requested_items, None



def _prefetched_colour_primary_image_url(colour, fallback_cover_url):
    """Resolve primary colour image from prefetched `colour.images` without triggering SQL."""
    imgs = sorted(
        list(colour.images.all()),
        key=lambda img: (not bool(img.is_primary), img.display_order or 0, img.id),
    )
    for img in imgs:
        url = _resolve_media_or_url(img.image, img.image_url)
        if url:
            return url
    return fallback_cover_url


def _prefetched_variant_image_urls(variant, colour_img_map, cover_image_url):
    """Build ordered variant gallery URLs from prefetched `variant.images` and fields without SQL."""
    urls = []
    seen = set()
    has_primary = False

    if getattr(variant, "pk", None):
        raw_imgs = sorted(
            list(variant.images.all()),
            key=lambda item: (not bool(item.is_primary), item.display_order or 0, item.id),
        )
        for vimg in raw_imgs:
            url = _resolve_media_or_url(vimg.image, vimg.image_url)
            if url and url not in seen:
                urls.append(url)
                seen.add(url)
                if vimg.is_primary:
                    has_primary = True

    own_url = _resolve_media_or_url(variant.image, variant.image_url)
    if own_url and own_url not in seen:
        if not has_primary:
            urls.insert(0, own_url)
        else:
            urls.append(own_url)
        seen.add(own_url)

    if urls:
        primary_url = urls[0]
    elif variant.colour_id:
        c_url = colour_img_map.get(variant.colour_id)
        if c_url is None and variant.colour:
            c_url = _prefetched_colour_primary_image_url(variant.colour, cover_image_url)
            colour_img_map[variant.colour_id] = c_url
        primary_url = optimize_image_url(c_url) if c_url else cover_image_url
    else:
        primary_url = cover_image_url

    return primary_url, urls


def _prefetched_product_gallery_urls(product, cover_url):
    """Build ordered product gallery URLs from prefetched `product.gallery_images` without SQL."""
    urls = []
    seen = set()
    has_primary = False

    gallery = sorted(
        list(product.gallery_images.all()),
        key=lambda img: (not bool(img.is_primary), img.display_order or 0, img.id),
    )
    for gimg in gallery:
        url = _resolve_media_or_url(gimg.image, gimg.image_url)
        if url and url not in seen:
            urls.append(url)
            seen.add(url)
            if gimg.is_primary:
                has_primary = True

    optimized_cover = optimize_image_url(cover_url) if cover_url else ""
    if optimized_cover and optimized_cover not in seen:
        if not has_primary:
            urls.insert(0, optimized_cover)
        else:
            urls.append(optimized_cover)

    if not urls:
        urls.append("/static/home/images/tipsycart-logo.png")

    return urls


def _serialize_product_json(product):
    """Serialize a Product using only prefetched relations (no per-product N+1 queries)."""
    is_var = product.is_variable
    cover_image_url = product.get_image_url()
    base_price = product.price if product.price is not None else Decimal("0.00")
    base_orig_price = product.original_price if product.original_price is not None else base_price
    base_stock = int(product.stock or 0)

    prefetched_sizes = getattr(product, "prefetched_active_sizes", None)
    prefetched_colours = getattr(product, "prefetched_active_colours", None)
    prefetched_variants = getattr(product, "prefetched_active_variants", None)

    active_sizes = (
        list(prefetched_sizes)
        if prefetched_sizes is not None
        else [s for s in product.sizes.all() if s.is_active]
    ) if is_var else []
    active_colours = (
        list(prefetched_colours)
        if prefetched_colours is not None
        else [c for c in product.colours.all() if c.is_active]
    ) if is_var else []
    active_variants = (
        list(prefetched_variants)
        if prefetched_variants is not None
        else [v for v in product.variants.all() if v.is_active]
    ) if is_var else []

    prod_sizes = [{"id": s.id, "name": s.name} for s in active_sizes]

    # If variable product has active variants but no separate size objects,
    # synthesize option choices from variant_name / title
    if is_var and not prod_sizes and active_variants:
        seen_opt_names = set()
        for v in active_variants:
            opt_title = v.variant_name or v.get_title()
            if opt_title and opt_title not in seen_opt_names:
                seen_opt_names.add(opt_title)
                prod_sizes.append({
                    "id": v.size_id or v.id,
                    "name": opt_title,
                })

    colour_img_map = {}
    colours_payload = []
    for c in active_colours:
        c_img_url = _prefetched_colour_primary_image_url(c, cover_image_url)
        colour_img_map[c.id] = c_img_url
        colours_payload.append({
            "id": c.id,
            "name": c.name,
            "color_code": c.color_code or "#000000",
            "image_url": c_img_url,
        })

    if is_var and active_variants:
        var_prices = [v.price for v in active_variants if v.price is not None]
        if var_prices:
            min_price = min(var_prices)
            max_price = max(var_prices)
        else:
            min_price = base_price
            max_price = base_price
        total_stock = sum(int(v.stock or 0) for v in active_variants)
        price_range_display = (
            f"₹{min_price}" if min_price == max_price else f"₹{min_price} – ₹{max_price}"
        )
    else:
        min_price = base_price
        max_price = base_price
        total_stock = base_stock
        price_range_display = f"₹{base_price}"

    variants_payload = []
    for v in active_variants:
        v_img_url, v_images = _prefetched_variant_image_urls(
            v, colour_img_map, cover_image_url
        )
        v_price = v.price if v.price is not None else base_price
        v_orig = v.original_price if v.original_price is not None else v_price
        v_stock = int(v.stock or 0)
        v_disc_pct = v.discount_percentage if (v.price is not None and v.original_price) else 0
        v_savings = v.savings_amount if (v.price is not None and v.original_price) else Decimal("0.00")

        variants_payload.append({
            "id": v.id,
            "colour_id": v.colour_id,
            "size_id": v.size_id or v.id,
            "colour_name": v.colour.name if v.colour else "",
            "size_name": v.size.name if v.size else (v.variant_name or v.get_title()),
            "variant_name": v.variant_name or "",
            "unit": v.unit or product.unit or "",
            "unit_value": (
                str(v.unit_value)
                if v.unit_value is not None
                else (str(product.unit_value) if product.unit_value is not None else "")
            ),
            "title": v.get_title(),
            "sku": v.sku or "",
            "price": str(v_price),
            "original_price": str(v_orig),
            "discount_percentage": v_disc_pct,
            "savings_amount": str(v_savings),
            "stock": v_stock,
            "is_available": bool(v.is_active and v_stock > 0),
            "image_url": v_img_url,
            "images": v_images,
        })

    prod_disc_pct = product.discount_percentage if product.price is not None else 0
    prod_savings = product.savings_amount if product.price is not None else Decimal("0.00")
    has_food_data = bool(product.has_food_compliance_data)
    food_info_payload = (
        {
            "has_data": True,
            "is_food_item": bool(product.is_food_item),
            "dietary_preference": product.dietary_preference or "",
            "dietary_label": product.get_dietary_preference_display() if product.dietary_preference else "",
            "ingredients": (product.ingredients or "").strip(),
            "allergen_info": (product.allergen_info or "").strip(),
            "storage_instructions": (product.storage_instructions or "").strip(),
            "manufacture_date": product.manufacture_date.isoformat() if product.manufacture_date else "",
            "best_before_info": (product.best_before_info or "").strip(),
            "manufacturer_packer_details": (product.manufacturer_packer_details or "").strip(),
            "fssai_license_number": (product.fssai_license_number or "").strip(),
        }
        if has_food_data
        else None
    )

    return {
        "id": product.id,
        "product_number": product.product_number or "",
        "barcode": product.barcode or "",
        "product_type": product.product_type,
        "is_variable": is_var,
        "name": product.name,
        "description": product.description or "",
        "category": product.category or (product.category_ref.name if product.category_ref else ""),
        "subcategory": product.subcategory or (product.subcategory_ref.name if product.subcategory_ref else ""),
        "category_id": product.category_ref_id,
        "category_slug": product.category_ref.slug if product.category_ref else "",
        "subcategory_id": product.subcategory_ref_id,
        "subcategory_slug": product.subcategory_ref.slug if product.subcategory_ref else "",
        "brand": product.brand or "",
        "image_url": cover_image_url,
        "gallery_images": _prefetched_product_gallery_urls(product, cover_image_url),
        "unit_type": product.unit_type,
        "unit": product.unit or "",
        "unit_value": str(product.unit_value) if product.unit_value is not None else "",
        "pack_size": product.display_pack_label,
        "pieces_count": product.pieces_count,
        "unit_selector_label": product.unit_selector_label,
        "price": str(min_price if is_var else base_price),
        "original_price": str(base_orig_price),
        "min_price": str(min_price),
        "max_price": str(max_price),
        "price_range_display": price_range_display,
        "discount_enabled": bool(
            product.discount_enabled or (base_orig_price and base_orig_price > base_price)
        ),
        "discount_type": product.discount_type or "percentage",
        "discount_value": str(product.discount_value if product.discount_value is not None else Decimal("0.00")),
        "discount_percentage": prod_disc_pct,
        "savings_amount": str(prod_savings),
        "is_featured": product.is_featured,
        "is_available": total_stock > 0 and product.is_available if is_var else (product.is_available and base_stock > 0),
        "stock": total_stock if is_var else base_stock,
        "food_info": food_info_payload,
        "colours": colours_payload,
        "sizes": prod_sizes,
        "variants": variants_payload,
    }


def _active_catalog_products_queryset():
    """Shared prefetched queryset for active, approved catalog products."""
    return (
        Product.objects.filter(
            is_active=True,
            approval_status="approved",
        )
        .filter(
            Q(category_ref__is_active=True, category_ref__approval_status="approved")
            | (Q(category_ref__isnull=True) & ~Q(category=""))
        )
        .filter(
            Q(subcategory_ref__isnull=True)
            | Q(subcategory_ref__is_active=True, subcategory_ref__approval_status="approved")
        )
        .select_related("category_ref", "subcategory_ref")
        .prefetch_related(
            "gallery_images",
            Prefetch(
                "colours",
                queryset=ProductColour.objects.filter(is_active=True).prefetch_related("images"),
                to_attr="prefetched_active_colours",
            ),
            Prefetch(
                "sizes",
                queryset=ProductSize.objects.filter(is_active=True),
                to_attr="prefetched_active_sizes",
            ),
            Prefetch(
                "variants",
                queryset=ProductVariant.objects.filter(is_active=True)
                .select_related("colour", "size")
                .prefetch_related("images", "colour__images"),
                to_attr="prefetched_active_variants",
            ),
        )
        .order_by("id")
    )


# PUBLIC API: Active products for the mobile app.
@never_cache
@require_GET
def products_json(request):
    items = []
    pagination_meta = None

    try:
        base_qs = _active_catalog_products_queryset()

        category_param = (request.GET.get("category") or "").strip()
        if category_param and category_param.lower() != "all":
            clean_cat = category_param.replace("-", " ")
            base_qs = base_qs.filter(
                Q(category_ref__slug__iexact=category_param)
                | Q(category_ref__name__iexact=clean_cat)
                | Q(category__iexact=clean_cat)
                | Q(category__iexact=category_param)
            )

        subcategory_param = (request.GET.get("subcategory") or "").strip()
        if subcategory_param and subcategory_param.lower() != "all":
            clean_sub = subcategory_param.replace("-", " ")
            base_qs = base_qs.filter(
                Q(subcategory_ref__slug__iexact=subcategory_param)
                | Q(subcategory_ref__name__iexact=clean_sub)
                | Q(subcategory__iexact=clean_sub)
                | Q(subcategory__iexact=subcategory_param)
            )

        page_param = request.GET.get("page")
        limit_param = request.GET.get("limit")

        if page_param is not None or limit_param is not None:
            try:
                page_num = max(1, int(page_param or 1))
            except (TypeError, ValueError):
                page_num = 1
            try:
                limit_num = min(200, max(1, int(limit_param or 20)))
            except (TypeError, ValueError):
                limit_num = 20

            paginator = Paginator(base_qs, limit_num)
            if paginator.count == 0:
                _ensure_initial_catalog_seeded()
                paginator = Paginator(base_qs, limit_num)

            if page_num <= paginator.num_pages:
                page_obj = paginator.page(page_num)
                products = list(page_obj.object_list)
                has_next = page_obj.has_next()
                has_previous = page_obj.has_previous()
            else:
                products = []
                has_next = False
                has_previous = paginator.num_pages > 0 and page_num > 1

            pagination_meta = {
                "page": page_num,
                "limit": limit_num,
                "total": paginator.count,
                "total_pages": paginator.num_pages,
                "has_next": has_next,
                "has_previous": has_previous,
            }
        else:
            products = list(base_qs)
            if not products:
                if _ensure_initial_catalog_seeded():
                    products = list(base_qs)

        for product in products:
            try:
                items.append(_serialize_product_json(product))
            except Exception as pe:
                logger.exception(
                    "Error serializing product id=%s in products_json: %s",
                    getattr(product, "id", None),
                    pe,
                )
    except Exception as e:
        logger.exception("Error in products_json: %s", e)
        items = []

    payload = {"products": items}
    if pagination_meta is not None:
        payload.update(pagination_meta)

    return JsonResponse(payload)


def get_recommended_similar_products(product, limit=8):
    """
    Recommend up to `limit` active, approved products related to `product` using
    the website's similarity rules: linked styles -> same subcategory ->
    same brand within category -> same category -> same brand across catalog.
    Never returns `product` itself.
    """
    max_items = max(1, min(20, int(limit or 8)))
    base_qs = _active_catalog_products_queryset().exclude(pk=product.pk)

    chosen = []
    seen_ids = {product.pk}

    def _collect(qs):
        remaining = max_items - len(chosen)
        if remaining <= 0:
            return
        candidates = list(qs.exclude(id__in=seen_ids).order_by("-is_available", "-stock", "id")[:remaining])
        for item in candidates:
            if item.id not in seen_ids:
                seen_ids.add(item.id)
                chosen.append(item)

    # 1. Curated / linked similar products (M2M) if defined
    try:
        linked_ids = list(product.similar_products.values_list("id", flat=True))
        if linked_ids:
            _collect(base_qs.filter(id__in=linked_ids))
    except Exception:
        pass

    # 2. Same subcategory
    if len(chosen) < max_items:
        if product.subcategory_ref_id:
            _collect(base_qs.filter(subcategory_ref_id=product.subcategory_ref_id))
        elif (product.subcategory or "").strip():
            _collect(base_qs.filter(subcategory__iexact=product.subcategory.strip()))

    clean_brand = (product.brand or "").strip()
    cat_filter = None
    if product.category_ref_id:
        cat_filter = Q(category_ref_id=product.category_ref_id)
    elif (product.category or "").strip():
        cat_filter = Q(category__iexact=product.category.strip())

    # 3. Same brand in same category
    if len(chosen) < max_items and clean_brand and cat_filter is not None:
        _collect(base_qs.filter(cat_filter, brand__iexact=clean_brand))

    # 4. Remaining items in same category
    if len(chosen) < max_items and cat_filter is not None:
        _collect(base_qs.filter(cat_filter))

    # 5. Same brand across other categories if still below limit
    if len(chosen) < max_items and clean_brand:
        _collect(base_qs.filter(brand__iexact=clean_brand))

    return chosen[:max_items]


@never_cache
@require_GET
def similar_products_json(request, pk):
    """Public read-only API returning recommended similar products for a product detail view."""
    product = (
        Product.objects.filter(pk=pk, is_active=True, approval_status="approved")
        .select_related("category_ref", "subcategory_ref")
        .first()
    )
    if product is None:
        return JsonResponse(
            {"success": False, "error": "Product not found.", "products": [], "total": 0},
            status=404,
        )

    try:
        limit = max(1, min(20, int(request.GET.get("limit") or 8)))
    except (TypeError, ValueError):
        limit = 8

    try:
        similar_qs = get_recommended_similar_products(product, limit=limit)
        items = [_serialize_product_json(p) for p in similar_qs]
    except Exception as exc:
        logger.exception("Error in similar_products_json for product %s: %s", pk, exc)
        return JsonResponse(
            {"success": False, "error": "Could not load similar products.", "products": [], "total": 0},
            status=500,
        )

    return JsonResponse({
        "success": True,
        "product_id": product.id,
        "total": len(items),
        "products": items,
    })


def _ensure_initial_catalog_seeded():
    """Seed initial products/categories only when the database tables are empty."""
    seeded = False
    if not Product.objects.exists():
        from django.core.management import call_command
        try:
            call_command("loaddata", "initial_products.json", verbosity=0)
            seeded = True
        except Exception as se:
            logger.warning("Could not auto-seed initial products: %s", se)

    if not Category.objects.exists():
        try:
            from sync_initial_data import run_sync
            run_sync()
            seeded = True
        except Exception as se:
            logger.warning("Could not sync categories: %s", se)
    return seeded


# PUBLIC API: Active categories & subcategories
@require_GET
def categories_json(request):
    try:
        cat_qs = (
            Category.objects.filter(is_active=True, approval_status="approved")
            .prefetch_related(
                Prefetch(
                    "subcategories",
                    queryset=Subcategory.objects.filter(
                        is_active=True, approval_status="approved"
                    ).order_by("display_order", "name"),
                    to_attr="active_subcategories",
                )
            )
            .order_by("display_order", "name")
        )
        categories = list(cat_qs)
        if not categories and not Category.objects.exists():
            try:
                from sync_initial_data import run_sync
                run_sync()
                categories = list(cat_qs)
            except Exception as se:
                logger.warning("Could not sync categories: %s", se)

        data = [
            {
                "id": cat.id,
                "name": cat.name,
                "slug": cat.slug,
                "description": cat.description,
                "image_url": cat.get_image_url(),
                "display_order": cat.display_order,
                "subcategories": [
                    {
                        "id": sub.id,
                        "name": sub.name,
                        "slug": sub.slug,
                        "description": sub.description,
                        "image_url": sub.get_image_url(),
                        "display_order": sub.display_order,
                    }
                    for sub in getattr(cat, "active_subcategories", ())
                ],
            }
            for cat in categories
        ]
        return JsonResponse({"categories": data})
    except Exception as e:
        logger.exception("Error in categories_json: %s", e)
        return JsonResponse({"categories": []})



# LOGIN REQUIRED: Customer's server-side cart (supports both Token and Session auth).
@api_view(["GET"])
@authentication_classes([TokenAuthentication, SessionAuthentication])
@permission_classes([IsAuthenticated])
def cart_json(request):
    cart = Cart.objects.filter(user=request.user).first()
    items = []
    total = Decimal("0.00")
    total_count = 0

    if cart:
        for item in cart.items.select_related("product", "variant", "variant__colour", "variant__size").all():
            unit_price = item.variant.price if item.variant else item.product.price
            sub = unit_price * item.quantity
            total += sub
            total_count += item.quantity
            var_title = item.variant.get_title() if item.variant else ""
            var_img = item.variant.get_image_url() if item.variant else item.product.get_image_url()
            item_in_stock = bool(
                item.product.is_active
                and item.product.approval_status == "approved"
                and item.product.is_available
                and (
                    (item.variant.is_active and item.variant.stock >= item.quantity)
                    if item.variant
                    else (item.product.stock >= item.quantity)
                )
            )
            items.append({
                "product_id": item.product_id,
                "id": item.product_id,
                "variant_id": item.variant_id,
                "cart_item_id": item.id,
                "name": item.product.name,
                "variant_title": var_title,
                "variant_name": var_title,
                "full_name": f"{item.product.name} ({var_title})" if var_title else item.product.name,
                "colour": item.variant.colour.name if (item.variant and item.variant.colour) else "",
                "size": item.variant.size.name if (item.variant and item.variant.size) else "",
                "sku": item.variant.sku if item.variant else (item.product.product_number or ""),
                "price": str(unit_price),
                "quantity": item.quantity,
                "subtotal": str(sub),
                "image_url": var_img,
                "in_stock": item_in_stock,
            })

    return JsonResponse({
        "items": items,
        "total": str(total),
        "count": total_count,
    })


@api_view(["POST"])
@authentication_classes([TokenAuthentication, SessionAuthentication])
@permission_classes([IsAuthenticated])
def add_to_cart(request):
    data = request.data if isinstance(request.data, dict) else None

    if data is None:
        return JsonResponse(
            {"error": "Invalid JSON request."},
            status=400,
        )

    try:
        product_id = int(data.get("product_id", 0))
        quantity = int(data.get("quantity", 1))
        variant_id = data.get("variant_id")
        if variant_id is not None and str(variant_id).strip() != "":
            variant_id = int(variant_id)
        else:
            variant_id = None
    except (ValueError, TypeError, OverflowError):
        return JsonResponse(
            {"error": "Invalid product, variant, or quantity."},
            status=400,
        )

    if product_id < 1 or quantity < 1:
        return JsonResponse(
            {"error": "Invalid product or quantity."},
            status=400,
        )

    try:
        with transaction.atomic():
            product = Product.objects.select_for_update().get(
                id=product_id,
                is_active=True,
                approval_status="approved",
            )

            variant = None
            if product.is_variable:
                if not variant_id:
                    return JsonResponse(
                        {"error": "Please select a colour and size before adding to cart."},
                        status=400,
                    )
                try:
                    variant = ProductVariant.objects.order_by().select_for_update().get(
                        id=variant_id,
                        product=product,
                        is_active=True,
                    )
                except ProductVariant.DoesNotExist:
                    return JsonResponse(
                        {"error": "The selected product variant is unavailable or inactive."},
                        status=404,
                    )
                max_stock = variant.stock
            else:
                max_stock = product.stock

            cart, _ = Cart.objects.get_or_create(user=request.user)

            item, _ = CartItem.objects.get_or_create(
                cart=cart,
                product=product,
                variant=variant,
                defaults={"quantity": 0},
            )

            new_quantity = item.quantity + quantity

            if max_stock < 1 or not product.is_available:
                return JsonResponse(
                    {"error": "This product is currently out of stock."},
                    status=400,
                )

            if new_quantity > max_stock:
                return JsonResponse(
                    {"error": "Not enough stock available for the requested quantity."},
                    status=400,
                )

            item.quantity = new_quantity
            item.save(update_fields=["quantity"])

            cart_count = get_cart_count(cart)

    except Product.DoesNotExist:
        return JsonResponse(
            {"error": "Product not found or inactive."},
            status=404,
        )

    item_label = f"{product.name} ({variant.get_title()})" if variant else product.name
    return JsonResponse({
        "success": True,
        "message": f"{item_label} added to cart.",
        "cart_count": cart_count,
        "quantity": item.quantity,
        "product_id": product.id,
        "variant_id": variant.id if variant else None,
        "cart_item_id": item.id,
    })


@api_view(["POST"])
@authentication_classes([TokenAuthentication, SessionAuthentication])
@permission_classes([IsAuthenticated])
def remove_from_cart(request):
    data = request.data if isinstance(request.data, dict) else None

    if data is None:
        return JsonResponse(
            {"error": "Invalid JSON request."},
            status=400,
        )

    try:
        product_id = int(data.get("product_id", 0))
        variant_id = data.get("variant_id")
        if variant_id is not None and str(variant_id).strip() != "":
            variant_id = int(variant_id)
        else:
            variant_id = None
        cart_item_id = data.get("cart_item_id")
        if cart_item_id is not None and str(cart_item_id).strip() != "":
            cart_item_id = int(cart_item_id)
        else:
            cart_item_id = None
    except (ValueError, TypeError, OverflowError):
        return JsonResponse(
            {"error": "Invalid product or variant ID."},
            status=400,
        )

    if product_id < 1 and not cart_item_id:
        return JsonResponse(
            {"error": "Invalid product ID."},
            status=400,
        )

    with transaction.atomic():
        cart = Cart.objects.select_for_update().filter(
            user=request.user
        ).first()

        rem_qty = 0
        if not cart:
            cart_count = 0
        else:
            if cart_item_id:
                item = cart.items.filter(id=cart_item_id).first()
            elif variant_id is not None:
                item = cart.items.filter(product_id=product_id, variant_id=variant_id).first()
            else:
                item = cart.items.filter(product_id=product_id, variant__isnull=True).first()
                if not item:
                    item = cart.items.filter(product_id=product_id).first()

            if item:
                if item.quantity > 1:
                    item.quantity -= 1
                    item.save(update_fields=["quantity"])
                    rem_qty = item.quantity
                else:
                    item.delete()
                    rem_qty = 0

            cart_count = get_cart_count(cart)

    return JsonResponse({
        "success": True,
        "message": "Cart item updated.",
        "cart_count": cart_count,
        "quantity": rem_qty,
        "product_id": product_id,
        "variant_id": variant_id,
    })


@api_view(["POST"])
@authentication_classes([TokenAuthentication, SessionAuthentication])
@permission_classes([IsAuthenticated])
def clear_cart(request):
    with transaction.atomic():
        cart = Cart.objects.select_for_update().filter(
            user=request.user
        ).first()

        if cart:
            cart.items.all().delete()

    return JsonResponse({
        "success": True,
        "message": "Your cart has been cleared.",
        "cart_count": 0,
    })


# PUBLIC / LOGGED-IN: Validate and apply coupon code (server-side price calculation)
@api_view(["POST"])
@authentication_classes([TokenAuthentication, SessionAuthentication])
@permission_classes([AllowAny])
def apply_coupon(request):
    allowed, rl_error = check_coupon_rate_limit(request, user=request.user)
    if not allowed:
        return JsonResponse({"error": rl_error}, status=429)

    data = request.data if isinstance(request.data, dict) else None
    if data is None:
        return JsonResponse({"error": "Invalid JSON request."}, status=400)

    raw_code = data.get("coupon_codes") if "coupon_codes" in data else data.get("code", "")
    try:
        code = parse_single_coupon_code(raw_code)
    except CouponValidationError as ce:
        record_coupon_abuse_attempt(request, str(raw_code), ce.abuse_reason, user=request.user)
        return JsonResponse({"error": ce.message}, status=ce.status)

    if not code:
        return JsonResponse({"error": "Please enter a coupon code."}, status=400)

    priced_items = []
    raw_items = data.get("items")
    if raw_items is not None:
        requested_items, err = validate_mobile_order_items(raw_items)
        if err:
            return JsonResponse({"error": err}, status=400)

        product_ids = sorted({item["product_id"] for item in requested_items})
        variant_ids = sorted({item["variant_id"] for item in requested_items if item["variant_id"]})
        products_map = {
            p.id: p for p in Product.objects.filter(id__in=product_ids, is_active=True, approval_status="approved")
        }
        variants_map = {
            v.id: v for v in ProductVariant.objects.filter(id__in=variant_ids, is_active=True)
        } if variant_ids else {}

        for item_req in requested_items:
            product = products_map.get(item_req["product_id"])
            if not product:
                return JsonResponse({"error": "One or more products are unavailable."}, status=400)
            v_id = item_req["variant_id"]
            variant = None
            if v_id:
                variant = variants_map.get(v_id)
                if variant is None or variant.product_id != product.id:
                    return JsonResponse({"error": f"A selected variant for {product.name} is unavailable."}, status=400)
                unit_price = variant.price
            else:
                unit_price = product.price
            priced_items.append((product, variant, unit_price, item_req["quantity"]))
    elif request.user.is_authenticated:
        cart = Cart.objects.filter(user=request.user).first()
        if not cart:
            return JsonResponse({"error": "Your cart is empty."}, status=400)
        cart_items = list(cart.items.select_related("product", "variant").all())
        if not cart_items:
            return JsonResponse({"error": "Your cart is empty."}, status=400)
        for item in cart_items:
            if not item.product.is_active:
                return JsonResponse({"error": "A product in your cart is unavailable."}, status=400)
            if item.variant and (not item.variant.is_active or item.variant.product_id != item.product_id):
                return JsonResponse({"error": f"A selected variant for {item.product.name} is unavailable."}, status=400)
            priced_items.append((item.product, item.variant, item.unit_price, item.quantity))
    else:
        coupon_probe = Coupon.objects.filter(code__iexact=code).first()
        if not coupon_probe:
            record_coupon_abuse_attempt(request, code, "not_found", user=request.user)
            return JsonResponse({"error": f"Coupon '{code}' does not exist."}, status=404)
        if coupon_probe.first_order_only or coupon_probe.per_user_limit is not None:
            record_coupon_abuse_attempt(request, code, "anonymous_ineligible", user=request.user)
            return JsonResponse(
                {"error": f"Please log in with your customer account to redeem {coupon_probe.code}."},
                status=401,
            )
        return JsonResponse(
            {"error": "Please log in or provide cart items to validate this coupon."},
            status=400,
        )

    try:
        pricing = validate_and_calculate_coupon(
            priced_items,
            code,
            user=request.user,
            lock_for_update=False,
        )
    except CouponValidationError as ce:
        record_coupon_abuse_attempt(request, code, ce.abuse_reason, user=request.user)
        return JsonResponse({"error": ce.message}, status=ce.status)

    coupon = pricing["coupon"]
    discount = pricing["discount_amount"]
    try:
        rider_tip = validate_rider_tip(data.get("rider_tip"))
    except ValueError as exc:
        return JsonResponse({"error": str(exc)}, status=400)

    tax_amount = Decimal("0.00")
    delivery_fee = Decimal("0.00")
    payable_total = pricing["final_total"] + rider_tip

    return JsonResponse({
        "success": True,
        "code": coupon.code,
        "discount_type": coupon.discount_type,
        "discount_value": str(coupon.discount_value),
        "discount_amount": str(discount),
        "subtotal": str(pricing["raw_subtotal"]),
        "item_total": str(pricing["raw_subtotal"]),
        "tax_amount": str(tax_amount),
        "delivery_fee": str(delivery_fee),
        "rider_tip": str(rider_tip),
        "eligible_subtotal": str(pricing["eligible_subtotal"]),
        "new_total": str(pricing["final_total"]),
        "payable_total": str(payable_total),
        "message": f"Coupon {coupon.code} applied successfully! You saved ₹{discount}.",
    })


def _get_checkout_store_info():
    from delivery.tracking_service import get_store_summary

    return get_store_summary()


def _extract_order_extras(data):
    try:
        rider_tip = validate_rider_tip(data.get("rider_tip"))
    except ValueError as exc:
        return None, "", "", str(exc)
    building_photo_token = str(data.get("building_photo_token") or "").strip()[:64]
    idempotency_key = str(data.get("idempotency_key") or "").strip()[:80]
    return rider_tip, building_photo_token, idempotency_key, None


def _build_order_placed_payload(order, *, request=None, include_items=False, include_redirect=False, message=None):
    has_photo = bool(order.building_photo and not order.building_photo_deleted_at)
    photo_url = get_order_building_photo_url(order, request=request) if has_photo else ""
    payload = {
        "success": True,
        "message": message or "Order placed successfully!",
        "order_id": order.id,
        "subtotal": str(order.item_total if order.item_total is not None else (order.total_amount + order.discount_amount - order.rider_tip)),
        "item_total": str(order.item_total if order.item_total is not None else (order.total_amount + order.discount_amount - order.rider_tip)),
        "tax_amount": str(order.tax_amount),
        "delivery_fee": str(order.delivery_fee),
        "rider_tip": str(order.rider_tip),
        "discount_amount": str(order.discount_amount),
        "coupon_code": order.coupon.code if order.coupon else "",
        "total_amount": str(order.total_amount),
        "status": order.status,
        "payment_method": order.payment_method,
        "payment_status": order.payment_status,
        "address_label": order.address_label,
        "delivery_instructions": order.delivery_instructions,
        "delivery_address": f"{order.full_name}, {order.address}, {order.city} - {order.pincode}",
        "phone": order.phone,
        "has_building_photo": has_photo,
        "building_photo_url": photo_url,
        "store": _get_checkout_store_info(),
        "eta": order.eta_display,
        "step_info": order.step_info,
    }
    if include_items:
        payload["items"] = [
            {
                "name": item.product_name,
                "variant_name": item.variant_name,
                "quantity": item.quantity,
                "price": str(item.price),
                "subtotal": str(item.subtotal),
                "image_url": item.image_url,
            }
            for item in order.items.all()
        ]
    if include_redirect:
        payload["redirect_url"] = f"/dashboard/?order_placed={order.id}#active-tracking"
    return payload


# EXISTING WEBSITE LOGGED-IN CHECKOUT.
@login_required
@require_POST
def place_order(request):
    data = read_json_object(request)

    if data is None:
        return JsonResponse(
            {"error": "Invalid JSON request."},
            status=400,
        )

    payment_method = str(data.get("payment_method", "COD") or "COD").strip().upper()
    if payment_method != "COD":
        return JsonResponse(
            {"error": "Only Cash on Delivery (COD) is currently supported."},
            status=400,
        )

    rider_tip, building_photo_token, idempotency_key, extra_error = _extract_order_extras(data)
    if extra_error:
        return JsonResponse({"error": extra_error}, status=400)

    delivery, error = validate_delivery_details(data, require_coordinates=False)

    if error:
        return JsonResponse({"error": error}, status=400)

    raw_addr_id = data.get("delivery_address_id") or data.get("saved_address_id")
    if raw_addr_id not in (None, ""):
        from accounts.models import CustomerAddress
        addr_obj = CustomerAddress.objects.filter(pk=raw_addr_id, user=request.user).first()
        if addr_obj is None:
            return JsonResponse({"error": "Selected saved address was not found."}, status=404)
        delivery["delivery_address_ref"] = addr_obj
        if "delivery_latitude" not in delivery and addr_obj.latitude is not None and addr_obj.longitude is not None:
            delivery["delivery_latitude"] = addr_obj.latitude
            delivery["delivery_longitude"] = addr_obj.longitude

    from accounts.serviceability import validate_delivery_coordinates

    ok, err_msg, _ = validate_delivery_coordinates(
        delivery.get("delivery_latitude"),
        delivery.get("delivery_longitude"),
    )
    if not ok:
        return JsonResponse({"error": err_msg}, status=400)

    raw_coupon_input = data.get("coupon_codes") if "coupon_codes" in data else data.get("coupon_code", "")
    if has_non_empty_coupon_input(raw_coupon_input):
        allowed, rl_error = check_coupon_rate_limit(request, user=request.user, scope="checkout")
        if not allowed:
            return JsonResponse({"error": rl_error}, status=429)

    try:
        with sqlite_checkout_lock(), transaction.atomic():
            if idempotency_key:
                existing_order = (
                    Order.objects.select_related("coupon")
                    .prefetch_related("items")
                    .filter(user=request.user, idempotency_key=idempotency_key)
                    .first()
                )
                if existing_order:
                    return JsonResponse(
                        _build_order_placed_payload(
                            existing_order,
                            request=request,
                            include_items=True,
                            include_redirect=True,
                        ),
                        status=200,
                    )

            cart = Cart.objects.select_for_update().filter(
                user=request.user
            ).first()

            if not cart:
                return JsonResponse(
                    {"error": "Your cart is empty."},
                    status=400,
                )

            cart_items = list(
                cart.items.select_related("product", "variant", "variant__colour", "variant__size").all()
            )

            if not cart_items:
                return JsonResponse(
                    {"error": "Your cart is empty."},
                    status=400,
                )

            product_ids = sorted({
                item.product_id for item in cart_items
            })
            variant_ids = sorted({
                item.variant_id for item in cart_items if item.variant_id
            })

            locked_products = {
                product.id: product
                for product in Product.objects.select_for_update()
                .filter(
                    id__in=product_ids,
                    is_active=True,
                    approval_status="approved",
                )
                .order_by("id")
            }

            locked_variants = {
                variant.id: variant
                for variant in ProductVariant.objects.select_for_update()
                .filter(
                    id__in=variant_ids,
                    is_active=True,
                )
                .order_by("id")
            } if variant_ids else {}

            checked_items = []
            priced_items = []

            for item in cart_items:
                product = locked_products.get(item.product_id)

                if product is None:
                    return JsonResponse(
                        {
                            "error": (
                                "A product in your cart is unavailable."
                            )
                        },
                        status=400,
                    )

                variant = None
                if item.variant_id:
                    variant = locked_variants.get(item.variant_id)
                    if variant is None or variant.product_id != product.id or not variant.is_active:
                        return JsonResponse(
                            {"error": f"A selected variant for {product.name} is unavailable."},
                            status=400,
                        )
                    available_stock = variant.stock
                    item_price = variant.price
                else:
                    available_stock = product.stock
                    item_price = product.price

                if item.quantity < 1 or item.quantity > available_stock:
                    item_label = f"{product.name} ({variant.get_title()})" if variant else product.name
                    return JsonResponse(
                        {
                            "error": (
                                f"Insufficient stock for {item_label}. "
                                "Please update your cart."
                            )
                        },
                        status=400,
                    )

                checked_items.append((item, product, variant, item_price))
                priced_items.append((product, variant, item_price, item.quantity))

            pricing = validate_and_calculate_coupon(
                priced_items,
                raw_coupon_input,
                user=request.user,
                lock_for_update=True,
            )
            applied_coupon = pricing["coupon"]
            discount_amount = pricing["discount_amount"]
            tax_amount = Decimal("0.00")
            delivery_fee = Decimal("0.00")
            final_total = pricing["final_total"] + rider_tip

            order = Order.objects.create(
                user=request.user,
                **delivery,
                item_total=pricing["raw_subtotal"],
                tax_amount=tax_amount,
                delivery_fee=delivery_fee,
                rider_tip=rider_tip,
                idempotency_key=idempotency_key,
                total_amount=final_total,
                discount_amount=discount_amount,
                coupon=applied_coupon,
                payment_method="COD",
                status="Pending",
            )

            if building_photo_token:
                attach_staged_photo_to_order(order, building_photo_token, user=request.user)

            if applied_coupon:
                record_coupon_redemption(order, applied_coupon, request.user, discount_amount)

            for item, product, variant, item_price in checked_items:
                OrderItem.objects.create(
                    order=order,
                    product=product,
                    variant=variant,
                    variant_name=variant.get_title() if variant else "",
                    variant_sku=variant.sku if variant else (product.product_number or ""),
                    product_name=product.name,
                    price=item_price,
                    quantity=item.quantity,
                )

                if variant:
                    variant.stock -= item.quantity
                    variant.save(update_fields=["stock"])
                    sync_product_stock_from_variants(product)
                else:
                    product.stock -= item.quantity
                    product.is_available = product.stock > 0
                    product.save(update_fields=["stock", "is_available"])

            cart.items.all().delete()

            # Record initial order placed status in audit history
            OrderStatusHistory.objects.create(
                order=order,
                previous_status="",
                new_status=order.status,
                changed_by=request.user,
                remarks="Order placed successfully by customer via checkout.",
            )

            from orders.notifications import notify_low_stock_for_order, notify_order_placed

            transaction.on_commit(
                lambda o_id=order.pk: (
                    notify_order_placed(Order.objects.prefetch_related("items").get(pk=o_id)),
                    notify_low_stock_for_order(Order.objects.prefetch_related("items").get(pk=o_id)),
                )
            )

        return JsonResponse(
            _build_order_placed_payload(
                order,
                request=request,
                include_items=True,
                include_redirect=True,
            ),
            status=201,
        )

    except BuildingPhotoError as bpe:
        return JsonResponse({"error": str(bpe)}, status=400)

    except CouponValidationError as ce:
        record_coupon_abuse_attempt(
            request,
            str(raw_coupon_input) if not isinstance(raw_coupon_input, (list, dict)) else "MULTI",
            ce.abuse_reason,
            user=request.user,
        )
        return JsonResponse({"error": ce.message}, status=ce.status)

    except Exception:
        logger.exception("Logged-in order placement failed.")

        return JsonResponse(
            {
                "error": (
                    "We could not place your order. Please try again."
                )
            },
            status=500,
        )


# TOKEN-AUTHENTICATED MOBILE CHECKOUT.
@api_view(["POST"])
@authentication_classes([TokenAuthentication])
@permission_classes([IsAuthenticated])
def mobile_place_order(request):
    data = request.data

    if not isinstance(data, dict):
        return JsonResponse(
            {"error": "Invalid JSON request."},
            status=400,
        )

    delivery, error = validate_delivery_details(data, require_coordinates=False)

    if error:
        return JsonResponse({"error": error}, status=400)

    raw_addr_id = data.get("delivery_address_id") or data.get("saved_address_id")
    if raw_addr_id not in (None, ""):
        from accounts.models import CustomerAddress
        addr_obj = CustomerAddress.objects.filter(pk=raw_addr_id, user=request.user).first()
        if addr_obj is None:
            return JsonResponse({"error": "Selected saved address was not found."}, status=404)
        delivery["delivery_address_ref"] = addr_obj
        if "delivery_latitude" not in delivery and addr_obj.latitude is not None and addr_obj.longitude is not None:
            delivery["delivery_latitude"] = addr_obj.latitude
            delivery["delivery_longitude"] = addr_obj.longitude

    from accounts.serviceability import validate_delivery_coordinates

    ok, err_msg, _ = validate_delivery_coordinates(
        delivery.get("delivery_latitude"),
        delivery.get("delivery_longitude"),
    )
    if not ok:
        return JsonResponse({"error": err_msg}, status=400)

    requested_items, error = validate_mobile_order_items(
        data.get("items")
    )

    if error:
        return JsonResponse({"error": error}, status=400)

    payment_method = str(data.get("payment_method", "COD") or "COD").strip().upper()

    if payment_method != "COD":
        return JsonResponse(
            {"error": "Only Cash on Delivery (COD) is currently supported."},
            status=400,
        )

    rider_tip, building_photo_token, idempotency_key, extra_error = _extract_order_extras(data)
    if extra_error:
        return JsonResponse({"error": extra_error}, status=400)

    raw_coupon_input = data.get("coupon_codes") if "coupon_codes" in data else data.get("coupon_code", "")
    if has_non_empty_coupon_input(raw_coupon_input):
        allowed, rl_error = check_coupon_rate_limit(request, user=request.user, scope="checkout")
        if not allowed:
            return JsonResponse({"error": rl_error}, status=429)

    try:
        with sqlite_checkout_lock(), transaction.atomic():
            if idempotency_key and request.user.is_authenticated:
                existing_order = (
                    Order.objects.select_related("coupon")
                    .prefetch_related("items")
                    .filter(user=request.user, idempotency_key=idempotency_key)
                    .first()
                )
                if existing_order:
                    return JsonResponse(
                        _build_order_placed_payload(
                            existing_order,
                            request=request,
                            include_items=True,
                            include_redirect=True,
                            message="Your order has been received.",
                        ),
                        status=200,
                    )

            product_ids = sorted({item["product_id"] for item in requested_items})
            variant_ids = sorted({item["variant_id"] for item in requested_items if item["variant_id"]})

            locked_products = {
                product.id: product
                for product in Product.objects.select_for_update()
                .filter(
                    id__in=product_ids,
                    is_active=True,
                    approval_status="approved",
                )
                .order_by("id")
            }

            locked_variants = {
                variant.id: variant
                for variant in ProductVariant.objects.select_for_update()
                .filter(
                    id__in=variant_ids,
                    is_active=True,
                )
                .order_by("id")
            } if variant_ids else {}

            if len(locked_products) != len(product_ids):
                return JsonResponse(
                    {
                        "error": (
                            "One or more products are unavailable. "
                            "Refresh your cart and try again."
                        )
                    },
                    status=400,
                )

            checked_items = []
            priced_items = []

            for item_req in requested_items:
                product = locked_products[item_req["product_id"]]
                v_id = item_req["variant_id"]
                quantity = item_req["quantity"]

                variant = None
                if v_id:
                    variant = locked_variants.get(v_id)
                    if variant is None or variant.product_id != product.id or not variant.is_active:
                        return JsonResponse(
                            {"error": f"A selected variant for {product.name} is unavailable."},
                            status=400,
                        )
                    avail_stock = variant.stock
                    price = variant.price
                else:
                    avail_stock = product.stock
                    price = product.price

                if avail_stock < quantity:
                    item_label = f"{product.name} ({variant.get_title()})" if variant else product.name
                    return JsonResponse(
                        {
                            "error": (
                                f"Insufficient stock for {item_label}. "
                                "Please update your cart."
                            )
                        },
                        status=400,
                    )

                checked_items.append((product, variant, price, quantity))
                priced_items.append((product, variant, price, quantity))

            pricing = validate_and_calculate_coupon(
                priced_items,
                raw_coupon_input,
                user=request.user,
                lock_for_update=True,
            )
            applied_coupon = pricing["coupon"]
            discount_amount = pricing["discount_amount"]
            tax_amount = Decimal("0.00")
            delivery_fee = Decimal("0.00")
            final_total = pricing["final_total"] + rider_tip

            order = Order.objects.create(
                user=request.user,
                **delivery,
                item_total=pricing["raw_subtotal"],
                tax_amount=tax_amount,
                delivery_fee=delivery_fee,
                rider_tip=rider_tip,
                idempotency_key=idempotency_key,
                total_amount=final_total,
                discount_amount=discount_amount,
                coupon=applied_coupon,
                payment_method="COD",
                status="Pending",
            )

            if building_photo_token:
                attach_staged_photo_to_order(order, building_photo_token, user=request.user)

            if applied_coupon:
                record_coupon_redemption(order, applied_coupon, request.user, discount_amount)

            for product, variant, price, quantity in checked_items:
                OrderItem.objects.create(
                    order=order,
                    product=product,
                    variant=variant,
                    variant_name=variant.get_title() if variant else "",
                    variant_sku=variant.sku if variant else (product.product_number or ""),
                    product_name=product.name,
                    price=price,
                    quantity=quantity,
                )

                if variant:
                    variant.stock -= quantity
                    variant.save(update_fields=["stock"])
                    sync_product_stock_from_variants(product)
                else:
                    product.stock -= quantity
                    product.is_available = product.stock > 0
                    product.save(update_fields=["stock", "is_available"])

            OrderStatusHistory.objects.create(
                order=order,
                previous_status="",
                new_status=order.status,
                changed_by=request.user,
                remarks="Order placed successfully by customer via mobile checkout.",
            )

            from orders.notifications import notify_low_stock_for_order, notify_order_placed

            transaction.on_commit(
                lambda o_id=order.pk: (
                    notify_order_placed(Order.objects.prefetch_related("items").get(pk=o_id)),
                    notify_low_stock_for_order(Order.objects.prefetch_related("items").get(pk=o_id)),
                )
            )

        return JsonResponse(
            _build_order_placed_payload(
                order,
                request=request,
                include_items=True,
                message="Your order has been received.",
            ),
            status=201,
        )

    except BuildingPhotoError as bpe:
        return JsonResponse({"error": str(bpe)}, status=400)

    except CouponValidationError as ce:
        record_coupon_abuse_attempt(
            request,
            str(raw_coupon_input) if not isinstance(raw_coupon_input, (list, dict)) else "MULTI",
            ce.abuse_reason,
            user=request.user,
        )
        return JsonResponse({"error": ce.message}, status=ce.status)

    except Exception:
        logger.exception("Mobile authenticated order placement failed.")

        return JsonResponse(
            {
                "error": (
                    "We could not place your order. Please try again."
                )
            },
            status=500,
        )


# PUBLIC GUEST CHECKOUT API.
@csrf_exempt
@require_POST
def guest_place_order(request):
    content_type = request.headers.get("Content-Type", "")

    if "application/json" not in content_type.lower():
        return JsonResponse(
            {"error": "Content-Type must be application/json."},
            status=415,
        )

    data = read_json_object(request)

    if data is None:
        return JsonResponse(
            {"error": "Invalid JSON request."},
            status=400,
        )

    delivery, error = validate_delivery_details(data, require_coordinates=False)

    if error:
        return JsonResponse({"error": error}, status=400)

    raw_addr_id = data.get("delivery_address_id") or data.get("saved_address_id")
    if raw_addr_id not in (None, ""):
        from accounts.models import CustomerAddress
        addr_obj = CustomerAddress.objects.filter(pk=raw_addr_id, user=request.user).first()
        if addr_obj is None:
            return JsonResponse({"error": "Selected saved address was not found."}, status=404)
        delivery["delivery_address_ref"] = addr_obj
        if "delivery_latitude" not in delivery and addr_obj.latitude is not None and addr_obj.longitude is not None:
            delivery["delivery_latitude"] = addr_obj.latitude
            delivery["delivery_longitude"] = addr_obj.longitude

    from accounts.serviceability import validate_delivery_coordinates

    ok, err_msg, _ = validate_delivery_coordinates(
        delivery.get("delivery_latitude"),
        delivery.get("delivery_longitude"),
    )
    if not ok:
        return JsonResponse({"error": err_msg}, status=400)

    requested_items, error = validate_mobile_order_items(
        data.get("items")
    )

    if error:
        return JsonResponse({"error": error}, status=400)

    payment_method = str(data.get("payment_method", "COD") or "COD").strip().upper()

    if payment_method != "COD":
        return JsonResponse(
            {"error": "Only Cash on Delivery (COD) is currently supported."},
            status=400,
        )

    rider_tip, building_photo_token, idempotency_key, extra_error = _extract_order_extras(data)
    if extra_error:
        return JsonResponse({"error": extra_error}, status=400)

    raw_coupon_input = data.get("coupon_codes") if "coupon_codes" in data else data.get("coupon_code", "")
    if has_non_empty_coupon_input(raw_coupon_input):
        allowed, rl_error = check_coupon_rate_limit(request, user=request.user, scope="checkout")
        if not allowed:
            return JsonResponse({"error": rl_error}, status=429)

    try:
        with sqlite_checkout_lock(), transaction.atomic():
            if idempotency_key and request.user.is_authenticated:
                existing_order = (
                    Order.objects.select_related("coupon")
                    .prefetch_related("items")
                    .filter(user=request.user, idempotency_key=idempotency_key)
                    .first()
                )
                if existing_order:
                    return JsonResponse(
                        _build_order_placed_payload(
                            existing_order,
                            request=request,
                            include_items=True,
                            include_redirect=True,
                            message="Your order has been received.",
                        ),
                        status=200,
                    )

            product_ids = sorted({item["product_id"] for item in requested_items})
            variant_ids = sorted({item["variant_id"] for item in requested_items if item["variant_id"]})

            locked_products = {
                product.id: product
                for product in Product.objects.select_for_update()
                .filter(
                    id__in=product_ids,
                    is_active=True,
                    approval_status="approved",
                )
                .order_by("id")
            }

            locked_variants = {
                variant.id: variant
                for variant in ProductVariant.objects.select_for_update()
                .filter(
                    id__in=variant_ids,
                    is_active=True,
                )
                .order_by("id")
            } if variant_ids else {}

            if len(locked_products) != len(product_ids):
                return JsonResponse(
                    {
                        "error": (
                            "One or more products are unavailable. "
                            "Refresh your cart and try again."
                        )
                    },
                    status=400,
                )

            checked_items = []
            priced_items = []

            for item_req in requested_items:
                product = locked_products[item_req["product_id"]]
                v_id = item_req["variant_id"]
                quantity = item_req["quantity"]

                variant = None
                if v_id:
                    variant = locked_variants.get(v_id)
                    if variant is None or variant.product_id != product.id or not variant.is_active:
                        return JsonResponse(
                            {"error": f"A selected variant for {product.name} is unavailable."},
                            status=400,
                        )
                    avail_stock = variant.stock
                    price = variant.price
                else:
                    avail_stock = product.stock
                    price = product.price

                if avail_stock < quantity:
                    item_label = f"{product.name} ({variant.get_title()})" if variant else product.name
                    return JsonResponse(
                        {
                            "error": (
                                f"Insufficient stock for {item_label}. "
                                "Please update your cart."
                            )
                        },
                        status=400,
                    )

                checked_items.append((product, variant, price, quantity))
                priced_items.append((product, variant, price, quantity))

            user = request.user if request.user.is_authenticated else None

            pricing = validate_and_calculate_coupon(
                priced_items,
                raw_coupon_input,
                user=user,
                lock_for_update=True,
            )
            applied_coupon = pricing["coupon"]
            discount_amount = pricing["discount_amount"]
            tax_amount = Decimal("0.00")
            delivery_fee = Decimal("0.00")
            final_total = pricing["final_total"] + rider_tip

            order = Order.objects.create(
                user=user,
                **delivery,
                item_total=pricing["raw_subtotal"],
                tax_amount=tax_amount,
                delivery_fee=delivery_fee,
                rider_tip=rider_tip,
                idempotency_key=idempotency_key if user else "",
                total_amount=final_total,
                discount_amount=discount_amount,
                coupon=applied_coupon,
                payment_method="COD",
                status="Pending",
            )

            if building_photo_token:
                session_key = getattr(getattr(request, "session", None), "session_key", "") or ""
                attach_staged_photo_to_order(
                    order,
                    building_photo_token,
                    user=user,
                    session_key=session_key,
                )

            if applied_coupon:
                record_coupon_redemption(order, applied_coupon, user, discount_amount)

            for product, variant, price, quantity in checked_items:
                OrderItem.objects.create(
                    order=order,
                    product=product,
                    variant=variant,
                    variant_name=variant.get_title() if variant else "",
                    variant_sku=variant.sku if variant else (product.product_number or ""),
                    product_name=product.name,
                    price=price,
                    quantity=quantity,
                )

                if variant:
                    variant.stock -= quantity
                    variant.save(update_fields=["stock"])
                    sync_product_stock_from_variants(product)
                else:
                    product.stock -= quantity
                    product.is_available = product.stock > 0
                    product.save(update_fields=["stock", "is_available"])

            # Record initial order placed status in audit history
            OrderStatusHistory.objects.create(
                order=order,
                previous_status="",
                new_status=order.status,
                changed_by=user,
                remarks="Order placed successfully by customer.",
            )

            from orders.notifications import notify_low_stock_for_order, notify_order_placed

            transaction.on_commit(
                lambda o_id=order.pk: (
                    notify_order_placed(Order.objects.prefetch_related("items").get(pk=o_id)),
                    notify_low_stock_for_order(Order.objects.prefetch_related("items").get(pk=o_id)),
                )
            )

        return JsonResponse(
            _build_order_placed_payload(
                order,
                request=request,
                include_items=True,
                include_redirect=True,
                message="Your order has been received.",
            ),
            status=201,
        )

    except BuildingPhotoError as bpe:
        return JsonResponse({"error": str(bpe)}, status=400)

    except CouponValidationError as ce:
        record_coupon_abuse_attempt(
            request,
            str(raw_coupon_input) if not isinstance(raw_coupon_input, (list, dict)) else "MULTI",
            ce.abuse_reason,
            user=request.user,
        )
        return JsonResponse({"error": ce.message}, status=ce.status)

    except Exception:
        logger.exception("Guest order placement failed.")

        return JsonResponse(
            {
                "error": (
                    "We could not place your order. Please try again."
                )
            },
            status=500,
        )


def _execute_customer_order_cancel(order, user):
    """
    Shared atomic customer order cancellation helper used by both web and mobile APIs.
    Returns `(success, message, status_code)`.
    """
    if order.status not in ["Pending", "Confirmed"]:
        return False, "Sorry! This order can no longer be cancelled.", 400

    assignment = (
        DeliveryAssignment.objects.select_for_update()
        .filter(order=order)
        .first()
    )

    if assignment and assignment.status in [
        "Out for Delivery",
        "Delivered",
    ]:
        return False, "This order is already out for delivery.", 400

    old_status = order.status
    order.status = "Cancelled"
    order.save(update_fields=["status"])
    sync_coupon_redemption_for_order_status(order, "Cancelled", previous_status=old_status)
    OrderStatusHistory.objects.create(
        order=order,
        previous_status=old_status,
        new_status="Cancelled",
        changed_by=user,
        remarks="Order cancelled by customer.",
    )

    from orders.notifications import notify_order_status_change

    transaction.on_commit(
        lambda o_id=order.pk, actor=order.full_name: notify_order_status_change(
            Order.objects.get(pk=o_id),
            "Cancelled",
            actor_name=actor,
        )
    )

    for item in order.items.select_related("product").all():
        if item.variant_id:
            ProductVariant.objects.filter(id=item.variant_id).update(
                stock=F("stock") + item.quantity
            )
            if item.product:
                sync_product_stock_from_variants(item.product)
        else:
            Product.objects.filter(
                id=item.product_id
            ).update(
                stock=F("stock") + item.quantity,
                is_available=True,
            )
    from Homepage.signals import purge_homepage_cache
    transaction.on_commit(purge_homepage_cache)

    if assignment:
        assignment.status = "Cancelled"
        assignment.save(
            update_fields=["status", "updated_at"]
        )
        from delivery.tracking_service import stop_location_sharing_if_idle
        stop_location_sharing_if_idle(assignment.partner, clear_terminal_assignment=assignment)

    return True, f"Order #{order.id} cancelled successfully. Stock restored.", 200


@login_required
@require_POST
def cancel_order(request, order_id):
    with transaction.atomic():
        order = get_object_or_404(
            Order.objects.select_for_update(),
            id=order_id,
            user=request.user,
        )
        ok, msg, _ = _execute_customer_order_cancel(order, request.user)

    if ok:
        messages.success(request, msg)
    else:
        messages.error(request, msg)

    return redirect("dashboard")


@api_view(["POST"])
@authentication_classes([TokenAuthentication, SessionAuthentication])
@permission_classes([IsAuthenticated])
def cancel_order_api(request, order_id):
    with transaction.atomic():
        order = (
            Order.objects.select_for_update()
            .filter(id=order_id, user=request.user)
            .first()
        )
        if not order:
            return JsonResponse({"success": False, "error": "Order not found."}, status=404)

        ok, msg, status_code = _execute_customer_order_cancel(order, request.user)
        if not ok:
            return JsonResponse({"success": False, "error": msg}, status=status_code)

    return JsonResponse(
        {
            "success": True,
            "message": msg,
            "order_id": order.id,
            "status": order.status,
        },
        status=200,
    )


@require_GET
def search_autocomplete(request):
    """
    Real-time autocomplete search API.
    Matches active products by name, brand, category, subcategory, SKU and keywords.
    Returns top matching products with thumbnail, pricing, and availability.
    """
    query = request.GET.get("q", "").strip()
    if not query or len(query) < 2:
        return JsonResponse({"results": [], "query": query, "total": 0})

    try:
        from urllib.parse import quote
        from products.search_service import execute_smart_search

        category_slug = request.GET.get("category", "").strip().lower()
        search_out = execute_smart_search(query, category_slug=category_slug, limit=10)
        products = search_out["products"]
        did_you_mean = search_out["did_you_mean"] or search_out["matched_synonym"]

        results = []
        for p in products:
            is_var = p.is_variable
            active_variants = [v for v in p.variants.all() if v.is_active] if is_var else []
            if is_var and active_variants:
                var_prices = [v.price for v in active_variants if v.price is not None]
                min_price = min(var_prices) if var_prices else (p.price or Decimal("0.00"))
                max_price = max(var_prices) if var_prices else (p.price or Decimal("0.00"))
                p_price = min_price
                price_range_display = (
                    f"₹{min_price}" if min_price == max_price else f"₹{min_price} – ₹{max_price}"
                )
                total_stock = sum(int(v.stock or 0) for v in active_variants)
            else:
                p_price = p.price if p.price is not None else Decimal("0.00")
                price_range_display = f"₹{p_price}"
                total_stock = int(p.stock or 0)

            # Detect if query matched a specific colour
            matched_colour = None
            if is_var:
                q_lower = query.lower()
                for c in p.colours.all():
                    if not c.is_active:
                        continue
                    c_name = c.name.lower()
                    if c_name in q_lower or q_lower in c_name:
                        matched_colour = c
                        break

            cover_url = p.get_image_url()
            item_url = f"/product/{p.id}/?colour={quote(matched_colour.name)}" if matched_colour else f"/product/{p.id}/"
            item_img = (
                _prefetched_colour_primary_image_url(matched_colour, cover_url)
                if matched_colour
                else cover_url
            )

            results.append({
                "id": p.id,
                "name": p.name,
                "brand": p.brand or "",
                "category": p.category or (p.category_ref.name if p.category_ref else ""),
                "subcategory": p.subcategory or (p.subcategory_ref.name if p.subcategory_ref else ""),
                "category_id": p.category_ref_id,
                "category_slug": p.category_ref.slug if p.category_ref else "",
                "subcategory_id": p.subcategory_ref_id,
                "subcategory_slug": p.subcategory_ref.slug if p.subcategory_ref else "",
                "pack_size": p.display_pack_label,
                "price": str(p_price),
                "original_price": str(p.original_price or p.price),
                "price_range_display": price_range_display,
                "discount_percentage": p.discount_percentage,
                "is_variable": is_var,
                "matched_colour_name": matched_colour.name if matched_colour else "",
                "stock": total_stock,
                "is_available": p.is_available and total_stock > 0,
                "image_url": item_img,
                "gallery_images": _prefetched_product_gallery_urls(p, cover_url),
                "unit_type": p.unit_type,
                "unit": p.unit or "",
                "unit_value": str(p.unit_value) if p.unit_value is not None else "",
                "unit_selector_label": p.unit_selector_label,
                "url": item_url,
            })

        return JsonResponse({
            "results": results,
            "query": query,
            "did_you_mean": did_you_mean,
            "match_tier": search_out["match_tier"],
            "helpful_suggestions": search_out["helpful_suggestions"],
            "total": len(results),
        })
    except Exception as e:
        logger.exception("Error in search_autocomplete: %s", e)
        return JsonResponse({"results": [], "query": query, "error": str(e)}, status=500)


# ---------------------------------------------------------------------------
# Building / Door Photo Upload, Preview, and Authorized Retrieval
# ---------------------------------------------------------------------------
def _guess_image_content_type(file_name: str) -> str:
    lower = str(file_name or "").lower()
    if lower.endswith(".png"):
        return "image/png"
    if lower.endswith(".webp"):
        return "image/webp"
    return "image/jpeg"


@csrf_exempt
@api_view(["POST"])
@authentication_classes([TokenAuthentication, SessionAuthentication])
@permission_classes([AllowAny])
def stage_building_photo_api(request):
    """Upload or replace a staged door/building photo before order submission."""
    maybe_cleanup_expired_building_photos()
    uploaded = request.FILES.get("photo") or request.FILES.get("building_photo") or request.FILES.get("file")
    if not uploaded:
        return JsonResponse({"success": False, "error": "Please select a photo file to upload."}, status=400)

    user = request.user if request.user.is_authenticated else None
    session_key = ""
    if hasattr(request, "session"):
        if not request.session.session_key:
            request.session.save()
        session_key = request.session.session_key or ""
    replace_token = str(
        request.data.get("replace_token")
        or request.POST.get("replace_token")
        or ""
    ).strip()

    try:
        upload = stage_building_photo(
            uploaded,
            user=user,
            session_key=session_key,
            replace_token=replace_token,
        )
    except BuildingPhotoError as exc:
        return JsonResponse({"success": False, "error": str(exc)}, status=400)
    except Exception:
        logger.exception("Building photo upload failed.")
        return JsonResponse(
            {"success": False, "error": "Could not store building photo right now. Please try again."},
            status=500,
        )

    preview_path = f"/orders/api/building-photo/stage/{upload.upload_token}/preview/"
    preview_url = request.build_absolute_uri(preview_path)
    return JsonResponse(
        {
            "success": True,
            "token": str(upload.upload_token),
            "preview_url": preview_url,
            "preview_path": preview_path,
            "expires_at": upload.expires_at.isoformat(),
        },
        status=201,
    )


@api_view(["GET"])
@authentication_classes([TokenAuthentication, SessionAuthentication])
@permission_classes([AllowAny])
def staged_building_photo_preview(request, token):
    """Stream staged photo preview only to the owning user or session."""
    user = request.user if request.user.is_authenticated else None
    session_key = getattr(getattr(request, "session", None), "session_key", "") or ""
    record = get_staged_photo_record(token, user=user, session_key=session_key)
    if not record or not record.file_path:
        return HttpResponse(status=404)
    try:
        with default_storage.open(record.file_path, "rb") as fh:
            data = fh.read()
    except Exception:
        return HttpResponse(status=404)
    resp = HttpResponse(data, content_type=_guess_image_content_type(record.file_path))
    resp["Cache-Control"] = "private, no-store"
    return resp


@csrf_exempt
@api_view(["POST", "DELETE"])
@authentication_classes([TokenAuthentication, SessionAuthentication])
@permission_classes([AllowAny])
def delete_staged_building_photo_api(request, token):
    """Discard a staged door/building photo when the customer clicks Remove."""
    user = request.user if request.user.is_authenticated else None
    session_key = getattr(getattr(request, "session", None), "session_key", "") or ""
    record = get_staged_photo_record(token, user=user, session_key=session_key)
    if not record:
        return JsonResponse({"success": False, "error": "Photo not found."}, status=404)
    delete_staged_photo_record(record)
    return JsonResponse({"success": True, "message": "Photo removed."})


@api_view(["GET"])
@authentication_classes([TokenAuthentication, SessionAuthentication])
@permission_classes([IsAuthenticated])
def order_building_photo_view(request, order_id):
    """Stream an order's door/building photo strictly to owner, active assigned driver, or staff."""
    maybe_cleanup_expired_building_photos()
    order = (
        Order.objects.select_related("user", "delivery_assignment__partner__user")
        .filter(pk=order_id)
        .first()
    )
    if not order:
        return HttpResponse(status=404)
    if not is_user_authorized_for_building_photo(request.user, order):
        return HttpResponse(status=403)
    if not order.building_photo or order.building_photo_deleted_at:
        return HttpResponse(status=404)
    try:
        with default_storage.open(order.building_photo.name, "rb") as fh:
            data = fh.read()
    except Exception:
        return HttpResponse(status=404)
    resp = HttpResponse(data, content_type=_guess_image_content_type(order.building_photo.name))
    resp["Cache-Control"] = "private, no-store"
    return resp


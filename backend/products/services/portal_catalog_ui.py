import json

from django.db.models import Q

from products.models import Category, ColorMaster, Product, Subcategory
from products.search_service import execute_smart_search, normalize_query_text
from products.services.admin_search import normalize_admin_search_query, search_products_queryset


def portal_catalog_search(query: str, *, limit: int = 10) -> list[dict]:
    """
    Search the entire TipsyCart catalog (approved store items + recent pending/rejected items)
    for Staff/Vendor read-only verification of whether a product already exists.
    """
    clean_q = normalize_admin_search_query(query)
    norm_q = normalize_query_text(clean_q)
    if not clean_q or (len(clean_q) < 2 and not clean_q.isdigit()):
        return []

    seen_ids: set[int] = set()
    ordered_products: list[Product] = []

    if len(norm_q) >= 2:
        smart = execute_smart_search(norm_q, limit=limit)
        smart_ids = [p.id for p in smart.get("products", [])]
        if smart_ids:
            prefetched_map = {
                p.id: p
                for p in Product.objects.filter(id__in=smart_ids)
                .select_related("category_ref", "subcategory_ref", "vendor__shop")
                .prefetch_related("variants")
            }
            for pid in smart_ids:
                p_obj = prefetched_map.get(pid)
                if p_obj and pid not in seen_ids:
                    ordered_products.append(p_obj)
                    seen_ids.add(pid)

    if len(ordered_products) < limit:
        extra_base = (
            Product.objects.exclude(id__in=seen_ids)
            .select_related("category_ref", "subcategory_ref", "vendor__shop")
            .prefetch_related("variants")
        )
        extra_qs = search_products_queryset(
            extra_base,
            clean_q,
            allow_related_fallback=True,
            preserve_order=True,
        )[: (limit - len(ordered_products))]
        for p in extra_qs:
            if p.id not in seen_ids:
                ordered_products.append(p)
                seen_ids.add(p.id)

    status_labels = {
        "approved": "Already in Store (Live)",
        "pending": "Pending Admin Approval",
        "rejected": "Rejected Submission",
    }

    results = []
    for p in ordered_products[:limit]:
        cat_name = p.category_ref.name if p.category_ref else p.category
        sub_name = p.subcategory_ref.name if p.subcategory_ref else p.subcategory
        selling_price = p.min_price if p.is_variable else p.price
        mrp_price = p.original_price or selling_price
        results.append({
            "id": p.id,
            "name": p.name,
            "brand": p.brand or "",
            "product_number": p.product_number or "",
            "barcode": p.barcode or "",
            "pack_size": p.display_pack_label,
            "category": cat_name,
            "subcategory": sub_name,
            "price": str(selling_price),
            "original_price": str(mrp_price),
            "discount_percentage": p.discount_percentage,
            "stock": p.total_stock if p.is_variable else p.stock,
            "is_available": p.is_available,
            "product_type": p.get_product_type_display(),
            "variant_count": len(p.variants.all()) if p.is_variable else 0,
            "image_url": p.get_image_url(),
            "approval_status": p.approval_status,
            "approval_label": status_labels.get(p.approval_status, p.get_approval_status_display()),
            "owner_label": p.vendor.shop.name if p.vendor_id else "TipsyCart Store",
        })
    return results


def get_portal_taxonomy_context(*, user, vendor=None) -> dict:
    """Return active approved Categories/Subcategories plus the submitter's own pending items."""
    cat_q = Q(is_active=True, approval_status="approved")
    sub_q = Q(is_active=True, approval_status="approved")
    if vendor is not None:
        cat_q |= Q(submitted_by_vendor=vendor, approval_status="pending")
        sub_q |= Q(submitted_by_vendor=vendor, approval_status="pending")
    if user is not None:
        cat_q |= Q(submitted_by=user, approval_status="pending")
        sub_q |= Q(submitted_by=user, approval_status="pending")

    categories = list(Category.objects.filter(cat_q).order_by("display_order", "name"))
    subcategories = list(Subcategory.objects.filter(sub_q).select_related("category").order_by("display_order", "name"))
    colors_master = list(ColorMaster.objects.filter(is_active=True).order_by("display_order", "name"))
    similar_candidates = list(
        Product.objects.filter(is_active=True, approval_status="approved")
        .select_related("category_ref")
        .order_by("name")[:200]
    )

    return {
        "categories": categories,
        "subcategories": subcategories,
        "colors_master": colors_master,
        "colors_master_json": json.dumps(
            [{"id": c.id, "name": c.name, "hex_code": c.hex_code} for c in colors_master]
        ),
        "similar_candidates": similar_candidates,
    }


def get_product_editor_json_payload(product: Product | None) -> dict:
    """Serialize existing Colours, Sizes, Variants & Gallery images for full portal editing."""
    if not product or not product.pk:
        return {
            "colours_json": "[]",
            "sizes_json": "[]",
            "variants_json": "[]",
            "gallery_images": [],
            "similar_ids": [],
        }

    colours_out = []
    for col in product.colours.prefetch_related("images").order_by("display_order", "id"):
        colours_out.append({
            "client_key": f"existing_c_{col.id}",
            "id": col.id,
            "name": col.name,
            "color_master_id": col.color_master_id or "",
            "color_code": col.color_code or "#000000",
            "display_order": col.display_order,
            "is_active": col.is_active,
            "images": [
                {
                    "id": img.id,
                    "url": img.get_image_url(),
                    "is_primary": img.is_primary,
                    "display_order": img.display_order,
                }
                for img in col.images.all().order_by("-is_primary", "display_order", "id")
            ],
        })

    sizes_out = [
        {
            "client_key": f"existing_s_{s.id}",
            "id": s.id,
            "name": s.name,
            "display_order": s.display_order,
            "is_active": s.is_active,
        }
        for s in product.sizes.all().order_by("display_order", "id")
    ]

    variants_out = []
    for v in product.variants.prefetch_related("images").order_by("colour__display_order", "size__display_order", "id"):
        variants_out.append({
            "client_key": f"existing_v_{v.id}",
            "id": v.id,
            "colour_key": f"existing_c_{v.colour_id}" if v.colour_id else "",
            "size_key": f"existing_s_{v.size_id}" if v.size_id else "",
            "variant_name": v.variant_name or "",
            "sku": v.sku or "",
            "original_price": str(v.original_price or v.price),
            "price": str(v.price),
            "discount_enabled": v.discount_enabled,
            "discount_type": v.discount_type or "percentage",
            "discount_value": str(v.discount_value or "0.00"),
            "stock": v.stock,
            "is_active": v.is_active,
            "primary_cover_url": v.get_all_images()[0]["url"] if v.get_all_images() else "",
            "images": [
                {
                    "id": vi.id,
                    "url": vi.get_image_url(),
                    "is_primary": vi.is_primary,
                    "display_order": vi.display_order,
                }
                for vi in v.images.all().order_by("-is_primary", "display_order", "id")
            ],
        })

    return {
        "colours_json": json.dumps(colours_out),
        "sizes_json": json.dumps(sizes_out),
        "variants_json": json.dumps(variants_out),
        "gallery_images": list(product.gallery_images.all().order_by("-is_primary", "display_order", "id")),
        "similar_ids": list(product.similar_products.values_list("id", flat=True)),
    }


def get_submitted_taxonomy_history(*, user=None, vendor=None) -> dict:
    """Return categories and subcategories submitted by this portal user/vendor with approval status."""
    cat_q = Q()
    sub_q = Q()
    if vendor is not None:
        cat_q |= Q(submitted_by_vendor=vendor)
        sub_q |= Q(submitted_by_vendor=vendor)
    if user is not None:
        cat_q |= Q(submitted_by=user)
        sub_q |= Q(submitted_by=user)
    if not cat_q:
        return {"submitted_categories": [], "submitted_subcategories": []}
    return {
        "submitted_categories": list(Category.objects.filter(cat_q).order_by("-created_at")[:30]),
        "submitted_subcategories": list(Subcategory.objects.filter(sub_q).select_related("category").order_by("-created_at")[:40]),
    }

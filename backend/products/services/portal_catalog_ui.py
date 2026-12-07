import json

from django.db.models import Q

from products.models import Category, ColorMaster, Product, Subcategory
from products.search_service import execute_smart_search, normalize_query_text


def portal_catalog_search(query: str, *, limit: int = 10) -> list[dict]:
    """
    Search the entire TipsyCart catalog (approved store items + recent pending items)
    for Staff/Vendor read-only verification of whether a product already exists.
    """
    clean_q = (query or "").strip()
    norm_q = normalize_query_text(clean_q)
    if len(norm_q) < 2:
        return []

    seen_ids: set[int] = set()
    ordered_products: list[Product] = []

    smart = execute_smart_search(norm_q, limit=limit)
    for p in smart.get("products", []):
        if p.id not in seen_ids:
            ordered_products.append(p)
            seen_ids.add(p.id)

    if len(ordered_products) < limit:
        extra_qs = (
            Product.objects.filter(
                Q(name__icontains=clean_q)
                | Q(brand__icontains=clean_q)
                | Q(product_number__icontains=clean_q)
                | Q(barcode__icontains=clean_q)
                | Q(category__icontains=clean_q)
                | Q(subcategory__icontains=clean_q)
            )
            .exclude(id__in=seen_ids)
            .select_related("category_ref", "subcategory_ref", "vendor__shop")
            .order_by("-created_at")[: (limit - len(ordered_products))]
        )
        for p in extra_qs:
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
        results.append({
            "id": p.id,
            "name": p.name,
            "brand": p.brand or "",
            "product_number": p.product_number or "",
            "pack_size": p.display_pack_label,
            "category": cat_name,
            "subcategory": sub_name,
            "price": str(p.min_price if p.is_variable else p.price),
            "original_price": str(p.original_price or p.price),
            "stock": p.total_stock if p.is_variable else p.stock,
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

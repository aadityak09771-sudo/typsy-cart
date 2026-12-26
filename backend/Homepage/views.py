
import json
import logging
from datetime import datetime, time, timedelta
from decimal import Decimal
from django.shortcuts import render, redirect
from django.http import HttpResponse, JsonResponse
from django.contrib.auth.decorators import login_required
from django.db.models import Prefetch, Q, F, Count
from django.core.cache import cache
from django.core.paginator import Paginator
from django.utils import timezone
from django.utils.text import slugify
from django.views.decorators.cache import never_cache
from django.views.decorators.http import require_GET, require_POST
from rest_framework.authentication import SessionAuthentication, TokenAuthentication
from rest_framework.decorators import api_view, authentication_classes, permission_classes
from rest_framework.permissions import AllowAny

from products.models import Product, Category, Subcategory, ProductColour, ColorMaster
from Homepage.models import StoreSetting, HeroBanner, HeroFeatureItem, HeroPromoCard, FAQItem, DayWiseOffer, PromoBannerCard
from orders.models import Coupon, CouponRedemption
from orders.services import user_has_qualifying_order
from .signals import HOMEPAGE_CACHE_KEY, get_homepage_cache_key, purge_homepage_cache
from .context_processors import get_canonical_base_url
from .seo_utils import (
    BRAND_NAME,
    BRAND_OVERVIEW_TEXT,
    PRIMARY_CITY,
    PRIMARY_STATE,
    SUPPORT_EMAIL,
    build_product_seo,
    clean_seo_copy,
    to_json_ld,
    trim_seo_text,
)

logger = logging.getLogger(__name__)


def serialize_homepage_product(p):
    """Serialize a Product object for homepage components with full discount and variant support."""
    is_var = p.is_variable
    active_variants = [v for v in p.variants.all() if v.is_active] if is_var else []
    first_var = next((v for v in active_variants if v.is_in_stock and v.stock > 0), active_variants[0] if active_variants else None)

    current_price = (first_var.price if first_var and first_var.price is not None else p.price) or Decimal("0.00")
    orig_price = (
        first_var.original_price
        if (first_var and first_var.original_price is not None)
        else (p.original_price if p.original_price is not None else current_price)
    ) or Decimal("0.00")
    if is_var and active_variants:
        var_prices = [v.price for v in active_variants if v.price is not None]
        min_var_price = min(var_prices) if var_prices else current_price
        max_var_price = max(var_prices) if var_prices else current_price
        total_var_stock = sum(max(0, v.stock or 0) for v in active_variants)
    else:
        min_var_price = current_price
        max_var_price = current_price
        total_var_stock = p.stock or 0

    discount_pct = 0
    if first_var and getattr(first_var, "discount_percentage", None):
        discount_pct = first_var.discount_percentage
    elif getattr(p, "discount_percentage", None):
        discount_pct = p.discount_percentage
    elif orig_price and current_price and orig_price > current_price:
        try:
            discount_pct = int(round(((float(orig_price) - float(current_price)) / float(orig_price)) * 100))
        except Exception:
            discount_pct = 0

    has_discount = bool(discount_pct > 0 and orig_price > current_price)

    unit_str = ""
    if p.unit_value and p.unit:
        try:
            u_val = int(p.unit_value) if p.unit_value % 1 == 0 else p.unit_value
            unit_str = f"{u_val} {p.unit}"
        except Exception:
            unit_str = f"{p.unit_value} {p.unit}"
    elif p.unit:
        unit_str = p.unit
    elif first_var and first_var.unit:
        unit_str = first_var.unit

    in_stock = (first_var.is_in_stock and first_var.stock > 0) if first_var else (total_var_stock > 0 if is_var else p.stock > 0)

    # Format prices for clean display (e.g. ₹149 rather than ₹149.00 when whole)
    def clean_curr(val):
        try:
            v = Decimal(str(val))
            return str(int(v)) if v % 1 == 0 else str(v.quantize(Decimal("0.01")))
        except Exception:
            return str(val)

    main_img_url = p.get_image_url()

    variants_list = []
    if is_var and active_variants:
        for v in active_variants:
            v_title = v.size.name if v.size else (v.variant_name or v.get_title())
            v_imgs = [img["url"] for img in v.get_all_images()]
            v_primary = v_imgs[0] if v_imgs else (
                (v.colour.get_primary_image_url() if v.colour else "") or main_img_url
            )
            variants_list.append({
                "id": v.id,
                "title": v_title,
                "price": clean_curr(v.price),
                "original_price": clean_curr(v.original_price or v.price),
                "discount": v.discount_percentage,
                "stock": v.stock,
                "image": v_primary,
                "images": v_imgs,
            })

    # Build prefetched colour swatches & gallery image list without extra SQL queries
    colours_list = []
    gallery_images = [main_img_url] if main_img_url else []
    try:
        for gi in p.gallery_images.all():
            g_url = gi.get_image_url()
            if g_url and g_url not in gallery_images:
                gallery_images.append(g_url)
    except Exception:
        pass

    if is_var:
        for c in p.colours.all():
            if not c.is_active:
                continue
            c_imgs = list(c.images.all())
            primary_c_img = next((img for img in c_imgs if getattr(img, "is_primary", False)), c_imgs[0] if c_imgs else None)
            c_img_url = primary_c_img.get_image_url() if primary_c_img else main_img_url
            if c_img_url and c_img_url not in gallery_images:
                gallery_images.append(c_img_url)
            colours_list.append({
                "id": c.id,
                "name": c.name,
                "color_code": c.color_code,
                "image_url": c_img_url,
            })

    return {
        "id": p.id,
        "name": p.name,
        "brand": p.brand or "",
        "category": p.category,
        "category_slug": p.category_ref.slug if p.category_ref else "",
        "subcategory": p.subcategory,
        "subcategory_slug": p.subcategory_ref.slug if p.subcategory_ref else "",
        "price": clean_curr(current_price),
        "price_raw": str(current_price),
        "min_price": clean_curr(min_var_price),
        "max_price": clean_curr(max_var_price),
        "has_price_range": bool(min_var_price < max_var_price),
        "original_price": clean_curr(orig_price),
        "original_price_raw": str(orig_price),
        "has_discount": has_discount,
        "discount_percentage": discount_pct,
        "unit": p.display_pack_label or unit_str,
        "pack_size": p.display_pack_label or unit_str,
        "pieces_count": p.pieces_count,
        "unit_value": str(p.unit_value) if p.unit_value is not None else "",
        "unit_name": p.unit or "",
        "is_variable": is_var,
        "variants": variants_list,
        "colours": colours_list[:7],
        "extra_colours_count": max(0, len(colours_list) - 7),
        "selected_variant_id": first_var.id if first_var else "",
        "selected_variant_title": (first_var.size.name if first_var.size else (first_var.variant_name or first_var.get_title())) if first_var else "",
        "in_stock": in_stock,
        "image_url": main_img_url,
        "gallery_images": gallery_images,
        "gallery_images_json": json.dumps(gallery_images),
        "detail_url": f"/product/{p.id}/",
    }


def ensure_categories_exist():
    """Ensure core categories exist in DB; auto-sync from catalog if empty."""
    try:
        if not Category.objects.exists():
            from sync_initial_data import run_sync
            run_sync()
    except Exception as e:
        logger.warning("Could not auto-seed categories: %s", e)


def _get_first_order_offer_for_request(request):
    """
    Evaluate whether an active first-order welcome coupon (e.g. FIRST50) is properly
    configured with first_order_only=True, active validity, and positive benefit, and
    should be shown to this visitor without leaking shared user cache.
    """
    try:
        explicit_first50 = Coupon.objects.filter(code__iexact="FIRST50").first()
        if explicit_first50 is not None:
            coupon = explicit_first50
        else:
            coupon = Coupon.objects.filter(first_order_only=True, is_active=True).order_by("-created_at").first()

        if not coupon or not coupon.first_order_only:
            return None
        if coupon.per_user_limit is not None and coupon.per_user_limit < 1:
            return None
        if not coupon.discount_value or coupon.discount_value <= Decimal("0.00"):
            return None
        if coupon.code.upper() == "FIRST50":
            if (
                coupon.discount_type != "fixed"
                or coupon.discount_value != Decimal("50.00")
                or coupon.min_order_amount < Decimal("299.00")
                or not coupon.exclude_discounted_items
            ):
                return None

        available, _ = coupon.is_currently_available()
        if not available:
            return None

        user = getattr(request, "user", None)
        if user is not None and getattr(user, "is_authenticated", False):
            if user_has_qualifying_order(user):
                return None
            max_per_user = coupon.per_user_limit if coupon.per_user_limit is not None else 1
            if CouponRedemption.objects.filter(coupon=coupon, user=user, is_active=True).count() >= max_per_user:
                return None

        def fmt_num(val):
            d = Decimal(str(val or "0"))
            return str(int(d)) if d % 1 == 0 else str(d.quantize(Decimal("0.01")))

        return {
            "code": coupon.code,
            "discount_amount": fmt_num(coupon.discount_value),
            "discount_type": coupon.discount_type,
            "min_order_amount": fmt_num(coupon.min_order_amount),
            "first_order_only": coupon.first_order_only,
        }
    except Exception as exc:
        logger.warning("Could not evaluate first order offer: %s", exc)
        return None


def _serialize_store_setting(store_setting, now=None):
    """Serialize StoreSetting display, delivery threshold, and deals timer fields without mutating DB."""
    if not store_setting:
        return None
    deals_end_dt = getattr(store_setting, "deals_end_datetime", None)
    return {
        "store_name": store_setting.store_name,
        "tagline": store_setting.tagline,
        "contact_email": store_setting.contact_email,
        "contact_phone": store_setting.contact_phone,
        "store_address": store_setting.store_address,
        "instagram_url": store_setting.instagram_url,
        "facebook_url": store_setting.facebook_url,
        "delivery_fee": str(store_setting.delivery_fee),
        "free_delivery_threshold": str(store_setting.free_delivery_threshold),
        "is_store_open": store_setting.is_store_open,
        "operating_hours": store_setting.operating_hours,
        "announcement_text": store_setting.announcement_text,
        "deals_title": store_setting.deals_title,
        "deals_timer_mode": store_setting.deals_timer_mode,
        "deals_end_datetime": deals_end_dt.isoformat() if deals_end_dt else None,
        "is_deals_expired": bool(store_setting.is_deals_expired(now)),
    }


def _serialize_mobile_welcome_card(store_setting, now=None):
    if not store_setting:
        return {
            "visible": True,
            "badge_text": "KANPUR'S HYPERLOCAL STORE",
            "title": "Welcome to TipsyCart",
            "subtitle": "Everything you need delivered with ease.",
            "cta_text": "Shop Now",
            "cta_link": "/categories/",
            "image_url": "",
            "bg_color": "#0F2544",
            "accent_color": "#F59E0B",
        }
    return {
        "visible": bool(getattr(store_setting, "show_mobile_welcome_card", True)),
        "badge_text": getattr(store_setting, "mobile_welcome_badge", "") or "KANPUR'S HYPERLOCAL STORE",
        "title": getattr(store_setting, "mobile_welcome_title", "") or "Welcome to TipsyCart",
        "subtitle": getattr(store_setting, "mobile_welcome_subtitle", "") or "Everything you need delivered with ease.",
        "cta_text": getattr(store_setting, "mobile_welcome_cta_text", "") or "",
        "cta_link": getattr(store_setting, "mobile_welcome_cta_link", "") or "/categories/",
        "image_url": store_setting.get_mobile_welcome_image_url() if hasattr(store_setting, "get_mobile_welcome_image_url") else "",
        "bg_color": getattr(store_setting, "mobile_welcome_bg_color", "") or "#0F2544",
        "accent_color": getattr(store_setting, "mobile_welcome_accent_color", "") or "#F59E0B",
    }


def _serialize_mobile_sections(store_setting):
    default_order = [
        "welcome",
        "shop_by_category",
        "todays_deals",
        "promo_cards",
        "explore_categories",
        "category_sections",
    ]
    if not store_setting:
        return {
            "order": default_order,
            "visibility": {k: True for k in default_order},
        }
    raw_order = getattr(store_setting, "mobile_section_order", "") or ""
    parsed = [part.strip() for part in raw_order.split(",") if part.strip() in default_order]
    for key in default_order:
        if key not in parsed:
            parsed.append(key)
    return {
        "order": parsed,
        "visibility": {
            "welcome": bool(getattr(store_setting, "show_mobile_welcome_card", True)),
            "shop_by_category": bool(getattr(store_setting, "show_mobile_shop_by_category", True)),
            "todays_deals": bool(getattr(store_setting, "show_mobile_todays_deals", True)),
            "promo_cards": bool(getattr(store_setting, "show_mobile_promo_cards", True)),
            "all_categories": bool(getattr(store_setting, "show_mobile_all_categories", True)),
            "explore_categories": bool(getattr(store_setting, "show_mobile_explore_categories", True)),
            "category_sections": bool(getattr(store_setting, "show_mobile_category_sections", True)),
        },
    }


def _build_homepage_context(now=None, *, auto_seed=True):
    """Build shared homepage context reusing existing models, querysets, and business logic."""
    now = now or timezone.now()
    local_now = timezone.localtime(now)
    today_local = local_now.date()
    today_weekday = today_local.weekday()

    try:
        if auto_seed:
            ensure_categories_exist()
            if not Product.objects.exists():
                from django.core.management import call_command
                try:
                    call_command("loaddata", "initial_products.json", verbosity=0)
                except Exception as se:
                    logger.warning("Could not auto-seed initial products: %s", se)
            store_setting = StoreSetting.get_settings()
        else:
            store_setting = StoreSetting.objects.first()

        # Hero Banners: support independent desktop & mobile active banners ordered by admin
        hero_banners_qs = HeroBanner.objects.filter(is_active=True).order_by("display_order", "-created_at")
        hero_banners = list(hero_banners_qs)
        desktop_hero_banner = next((b for b in hero_banners if getattr(b, "show_on_desktop", True)), None)
        mobile_hero_banner = next((b for b in hero_banners if getattr(b, "show_on_mobile", True)), None)
        hero_banner = desktop_hero_banner or mobile_hero_banner or (hero_banners[0] if hero_banners else None)

        def _split_hero_title(full_title, highlight):
            text = (full_title or "").strip()
            hl = (highlight or "").strip()
            if hl and hl in text:
                before, after = text.split(hl, 1)
                return before, hl, after
            return text, "", ""

        def _serialize_hero_banner(banner, is_mobile=False):
            if not banner:
                return None
            raw_title = (banner.mobile_title or banner.title) if is_mobile else banner.title
            t_before, t_hl, t_after = _split_hero_title(raw_title, getattr(banner, "title_highlight", ""))
            return {
                "id": banner.id,
                "badge_text": (banner.mobile_badge_text or banner.badge_text) if is_mobile else banner.badge_text,
                "title": raw_title,
                "title_before": t_before,
                "title_highlight": t_hl,
                "title_after": t_after,
                "subtitle": (banner.mobile_subtitle or banner.subtitle) if is_mobile else banner.subtitle,
                "button_text": (banner.mobile_button_text or banner.button_text) if is_mobile else banner.button_text,
                "button_link": (banner.mobile_button_link or banner.button_link) if is_mobile else banner.button_link,
                "image_url": banner.get_mobile_image_url() if is_mobile else banner.get_image_url(),
            }

        hero_desktop = _serialize_hero_banner(desktop_hero_banner, is_mobile=False)
        hero_mobile = _serialize_hero_banner(mobile_hero_banner, is_mobile=True)

        # Top Feature Strip items (Admin-managed highlight bar on Desktop & Mobile)
        feature_items_qs = HeroFeatureItem.objects.filter(is_active=True).order_by("display_order", "id")
        desktop_feature_items = []
        mobile_feature_items = []
        for fitem in feature_items_qs:
            serialized_feat = {
                "id": fitem.id,
                "title": fitem.title,
                "subtitle": fitem.subtitle,
                "icon_key": fitem.icon_key or "truck",
                "image_url": fitem.get_image_url(),
                "target_url": (fitem.target_url or "").strip(),
            }
            if fitem.show_on_desktop:
                desktop_feature_items.append(serialized_feat)
            if fitem.show_on_mobile:
                mobile_feature_items.append(serialized_feat)

        # Independent Admin-managed Hero & Promotional Cards (Desktop 4-card row + Mobile stacked cards)
        hero_cards_qs = HeroPromoCard.objects.filter(is_active=True).select_related("category").order_by("display_order", "id")
        desktop_hero_cards = []
        mobile_hero_cards = []
        for hcard in hero_cards_qs:
            serialized_card = {
                "id": hcard.id,
                "title": hcard.title,
                "short_description": hcard.short_description,
                "badge_text": hcard.badge_text,
                "badge_tone": hcard.badge_tone or "pink",
                "theme": hcard.theme or "pink",
                "cta_text": hcard.cta_text or "→",
                "target_url": hcard.get_target_url(),
                "image_url": hcard.get_hero_image_url(),
                "mobile_image_url": hcard.get_mobile_image_url(),
            }
            if hcard.show_on_desktop:
                desktop_hero_cards.append(serialized_card)
            if hcard.show_on_mobile:
                mobile_hero_cards.append(serialized_card)

        # Fetch ALL active approved categories dynamically for Desktop & Mobile Homepage
        # Ordered by homepage_display_order, display_order, name
        categories_qs = Category.objects.filter(
            is_active=True,
            approval_status="approved",
        ).order_by("homepage_display_order", "display_order", "name")

        categories_list = list(categories_qs)

        homepage_categories = [
            {
                "id": c.id,
                "title": c.name,
                "name": c.name,
                "slug": c.slug,
                "description": c.description or f"{c.name} essentials at TipsyCart.",
                "image_url": c.get_image_url(),
                "card_size": getattr(c, "homepage_card_size", "medium"),
                "display_style": getattr(c, "homepage_display_style", "compact"),
                "is_featured": getattr(c, "is_featured", False),
                "product_count": c.product_count,
            }
            for c in categories_list
        ]
        categories_data = homepage_categories

        # Active Day-Wise Offers (Admin-managed Mon-Sun schedule)
        active_daywise_qs = (
            DayWiseOffer.objects.filter(is_active=True)
            .filter(Q(start_datetime__isnull=True) | Q(start_datetime__lte=now))
            .filter(Q(end_datetime__isnull=True) | Q(end_datetime__gt=now))
            .select_related("category")
            .prefetch_related("featured_products")
            .order_by("day_of_week", "display_order", "id")
        )
        seen_days = set()
        daywise_offers = []
        active_today_offer = None
        next_expiry_dt = (
            DayWiseOffer.objects.filter(is_active=True, start_datetime__gt=now)
            .filter(Q(end_datetime__isnull=True) | Q(end_datetime__gt=F("start_datetime")))
            .order_by("start_datetime")
            .values_list("start_datetime", flat=True)
            .first()
        )

        for offer in active_daywise_qs:
            if offer.end_datetime and (next_expiry_dt is None or offer.end_datetime < next_expiry_dt):
                next_expiry_dt = offer.end_datetime
            if offer.day_of_week in seen_days:
                continue
            seen_days.add(offer.day_of_week)
            is_today = offer.day_of_week == today_weekday
            serialized_offer = {
                "id": offer.id,
                "day_of_week": offer.day_of_week,
                "short_day": offer.short_day,
                "theme_key": offer.theme_key,
                "title": offer.title,
                "subtitle": offer.subtitle,
                "badge_text": offer.badge_text,
                "image_url": offer.get_image_url(),
                "target_url": offer.get_target_url(),
                "is_today": is_today,
            }
            daywise_offers.append(serialized_offer)
            if is_today and active_today_offer is None:
                active_today_offer = offer

        # Today's Deals: Respect fixed_datetime expiry; prioritize active weekday offer products & category deals
        deals_end_iso = ""
        deals_expired = bool(store_setting and store_setting.is_deals_expired(now))
        if store_setting and getattr(store_setting, "deals_timer_mode", "") == "fixed_datetime" and getattr(store_setting, "deals_end_datetime", None):
            deals_end_iso = store_setting.deals_end_datetime.isoformat()
            if not deals_expired and (next_expiry_dt is None or store_setting.deals_end_datetime < next_expiry_dt):
                next_expiry_dt = store_setting.deals_end_datetime

        if deals_expired:
            todays_deals = []
        else:
            prioritized_deals = []
            picked_ids = set()

            if active_today_offer is not None:
                linked_products = [p for p in active_today_offer.featured_products.all() if p.is_active and p.approval_status == "approved"]
                if linked_products:
                    linked_ids = [p.id for p in linked_products]
                    linked_qs = Product.objects.filter(id__in=linked_ids, is_active=True, approval_status="approved").select_related(
                        "category_ref", "subcategory_ref"
                    ).prefetch_related("gallery_images", "variants__size", "variants__colour", "variants__images", "colours__images", "sizes")
                    for p in linked_qs:
                        if p.id not in picked_ids:
                            prioritized_deals.append(serialize_homepage_product(p))
                            picked_ids.add(p.id)

                if active_today_offer.category_id and len(prioritized_deals) < 10:
                    cat_deals_qs = Product.objects.filter(
                        is_active=True,
                        approval_status="approved",
                    ).filter(
                        Q(category_ref=active_today_offer.category) | Q(category__iexact=active_today_offer.category.name)
                    ).filter(
                        Q(is_deal_of_the_day=True) | Q(discount_enabled=True) | Q(original_price__gt=F("price"))
                    ).exclude(
                        id__in=picked_ids
                    ).select_related("category_ref", "subcategory_ref").prefetch_related(
                        "gallery_images", "variants__size", "variants__colour", "variants__images", "colours__images", "sizes"
                    ).order_by("-is_deal_of_the_day", "-discount_value", "-created_at")[:(10 - len(prioritized_deals))]
                    for p in cat_deals_qs:
                        prioritized_deals.append(serialize_homepage_product(p))
                        picked_ids.add(p.id)

            if len(prioritized_deals) < 10:
                deals_qs = Product.objects.filter(
                    is_active=True,
                    approval_status="approved",
                ).filter(
                    Q(is_deal_of_the_day=True) | Q(discount_enabled=True) | Q(original_price__gt=F("price"))
                ).exclude(
                    id__in=picked_ids
                ).select_related("category_ref", "subcategory_ref").prefetch_related(
                    "gallery_images", "variants__size", "variants__colour", "variants__images", "colours__images", "sizes"
                ).order_by("-is_deal_of_the_day", "-discount_value", "-created_at")[:(10 - len(prioritized_deals))]

                for p in deals_qs:
                    prioritized_deals.append(serialize_homepage_product(p))
                    picked_ids.add(p.id)

            todays_deals = prioritized_deals

            # If database has fewer than 5 discounted items (and deals are not expired), pad with popular active items
            if len(todays_deals) < 5:
                existing_ids = {d["id"] for d in todays_deals}
                pad_qs = Product.objects.filter(
                    is_active=True,
                    approval_status="approved",
                ).exclude(
                    id__in=existing_ids
                ).select_related("category_ref", "subcategory_ref").prefetch_related(
                    "gallery_images", "variants__size", "variants__colour", "variants__images", "colours__images", "sizes"
                ).order_by("-is_featured", "-created_at")[:(8 - len(todays_deals))]
                for p in pad_qs:
                    todays_deals.append(serialize_homepage_product(p))

        # Explore Our Top Categories: Tabs of products grouped by category
        top_categories_tabs = []
        for cat in categories_list:
            cat_products_qs = Product.objects.filter(
                is_active=True,
                approval_status="approved",
            ).filter(
                Q(category_ref=cat) | Q(category__iexact=cat.name)
            ).select_related("category_ref", "subcategory_ref").prefetch_related(
                "gallery_images", "variants__size", "variants__colour", "variants__images", "colours__images", "sizes"
            ).order_by("-is_featured", "-created_at")[:8]

            if cat_products_qs.exists():
                top_categories_tabs.append({
                    "id": cat.id,
                    "name": cat.name,
                    "slug": cat.slug,
                    "image_url": cat.get_image_url(),
                    "products": [serialize_homepage_product(p) for p in cat_products_qs]
                })

        # Featured products (kept for compatibility with any legacy hooks)
        featured_qs = Product.objects.filter(is_active=True, approval_status="approved", is_featured=True).prefetch_related(
            "gallery_images", "variants", "colours", "sizes"
        )
        if not featured_qs.exists():
            featured_qs = Product.objects.filter(is_active=True, approval_status="approved").prefetch_related(
                "gallery_images", "variants", "colours", "sizes"
            )

        featured_products = []
        for p in featured_qs.order_by("-created_at")[:12]:
            is_var = p.is_variable
            active_variants = [v for v in p.variants.all() if v.is_active] if is_var else []
            prod_sizes = [
                {"id": s.id, "name": s.name}
                for s in p.sizes.all() if s.is_active
            ] if is_var else []
            if is_var and not prod_sizes and active_variants:
                seen_opt_names = set()
                for v in active_variants:
                    opt_title = v.variant_name or v.get_title()
                    if opt_title and opt_title not in seen_opt_names:
                        seen_opt_names.add(opt_title)
                        prod_sizes.append({"id": v.size_id or v.id, "name": opt_title})

            featured_products.append({
                "id": p.id,
                "product_number": p.product_number or "",
                "name": p.name,
                "category": p.category,
                "subcategory": p.subcategory,
                "price": str(p.min_price if is_var else p.price),
                "original_price": str(p.original_price or p.price),
                "min_price": str(p.min_price),
                "max_price": str(p.max_price),
                "price_range_display": p.price_range_display,
                "is_variable": is_var,
                "has_variants": bool(active_variants),
                "discount_enabled": bool(p.discount_enabled or (p.original_price and p.original_price > p.price)),
                "discount_type": p.discount_type,
                "discount_value": str(p.discount_value),
                "discount_percentage": p.discount_percentage,
                "savings_amount": str(p.savings_amount),
                "stock": p.total_stock if is_var else p.stock,
                "is_available": p.is_available and (p.total_stock > 0 if is_var else p.stock > 0),
                "image_url": p.get_image_url(),
                "gallery_images": [img["url"] for img in p.get_all_images()],
                "unit_type": p.unit_type,
                "unit": p.unit or "",
                "unit_value": str(p.unit_value) if p.unit_value is not None else "",
                "unit_selector_label": p.unit_selector_label,
                "sizes": prod_sizes,
                "colours": [
                    {"id": c.id, "name": c.name, "color_code": c.color_code}
                    for c in p.colours.all() if c.is_active
                ] if is_var else [],
                "variants": [
                    {
                        "id": v.id,
                        "colour_id": v.colour_id,
                        "size_id": v.size_id or v.id,
                        "colour_name": v.colour.name if v.colour else "",
                        "size_name": v.size.name if v.size else (v.variant_name or v.get_title()),
                        "variant_name": v.variant_name or "",
                        "unit": v.unit or p.unit or "",
                        "unit_value": str(v.unit_value) if v.unit_value is not None else (str(p.unit_value) if p.unit_value is not None else ""),
                        "title": v.get_title(),
                        "sku": v.sku,
                        "price": str(v.price),
                        "original_price": str(v.original_price or v.price),
                        "discount_percentage": v.discount_percentage,
                        "savings_amount": str(v.savings_amount),
                        "stock": v.stock,
                        "is_available": v.is_in_stock,
                        "image_url": v.get_image_url(),
                    }
                    for v in active_variants
                ] if is_var else [],
            })
        promo_banners = [
            {
                "id": card.id,
                "badge_text": card.badge_text,
                "title": card.title,
                "subtitle": card.subtitle,
                "button_text": card.button_text or "Shop Now →",
                "target_url": card.get_target_url(),
                "image_url": card.get_image_url(),
                "theme": card.theme or "lavender",
            }
            for card in PromoBannerCard.objects.filter(is_active=True)
            .select_related("category", "subcategory__category")
            .order_by("display_order", "id")[:4]
        ]

    except Exception as e:
        logger.exception("Error fetching homepage data: %s", e)
        featured_products = []
        hero_banner = None
        hero_banners = []
        hero_desktop = None
        hero_mobile = None
        desktop_feature_items = []
        mobile_feature_items = []
        desktop_hero_cards = []
        mobile_hero_cards = []
        categories_list = []
        categories_data = []
        homepage_categories = []
        todays_deals = []
        top_categories_tabs = []
        daywise_offers = []
        promo_banners = []
        store_setting = None
        deals_end_iso = ""
        next_expiry_dt = None

    context = {
        "featured_products": featured_products,
        "hero_banner": hero_banner,
        "hero_banners": hero_banners,
        "hero_desktop": hero_desktop,
        "hero_mobile": hero_mobile,
        "desktop_feature_items": desktop_feature_items,
        "mobile_feature_items": mobile_feature_items,
        "desktop_hero_cards": desktop_hero_cards,
        "mobile_hero_cards": mobile_hero_cards,
        "homepage_categories": homepage_categories,
        "categories_list": categories_list,
        "categories_data": categories_data,
        "todays_deals": todays_deals,
        "deals_end_iso": deals_end_iso,
        "deals_title": getattr(store_setting, "deals_title", "Today's Deals") if store_setting else "Today's Deals",
        "daywise_offers": daywise_offers,
        "promo_banners": promo_banners,
        "top_categories_tabs": top_categories_tabs,
        "store_setting": store_setting,
    }
    return context, next_expiry_dt


def home(request):
    now = timezone.now()
    local_now = timezone.localtime(now)
    today_local = local_now.date()
    cache_key = get_homepage_cache_key(today_local)

    # Check shared day-keyed cache first for instant page load
    try:
        cached_context = cache.get(cache_key)
        if cached_context and isinstance(cached_context, dict):
            live_setting = StoreSetting.get_settings()
            deals_expired = bool(live_setting and live_setting.is_deals_expired(now))
            render_context = {
                **cached_context,
                "store_setting": live_setting,
                "todays_deals": [] if deals_expired else cached_context.get("todays_deals", []),
                "first_order_offer": _get_first_order_offer_for_request(request),
            }
            return render(request, "home/index.html", render_context)
    except Exception as ce:
        logger.warning("Cache check error: %s", ce)

    context, next_expiry_dt = _build_homepage_context(now=now, auto_seed=True)

    try:
        # Expire cache cleanly at midnight or next scheduled offer expiry (max 1800s)
        tz = timezone.get_current_timezone()
        next_midnight = timezone.make_aware(datetime.combine(today_local + timedelta(days=1), time.min), tz)
        ttl_candidates = [1800, max(1, int((next_midnight - now).total_seconds()))]
        if next_expiry_dt is not None and next_expiry_dt > now:
            ttl_candidates.append(max(1, int((next_expiry_dt - now).total_seconds())))
        cache.set(cache_key, context, timeout=min(ttl_candidates))
    except Exception as ce:
        logger.warning("Could not cache homepage context: %s", ce)

    render_context = {
        **context,
        "first_order_offer": _get_first_order_offer_for_request(request),
    }
    return render(request, "home/index.html", render_context)


@never_cache
@api_view(["GET"])
@authentication_classes([TokenAuthentication, SessionAuthentication])
@permission_classes([AllowAny])
def homepage_api(request):
    """
    Public read-only JSON API exposing existing Homepage banners, promo cards,
    feature strip items, day-wise offers, promo spotlight cards, store settings,
    first-order welcome coupon, and Today's Deals with expiry metadata.
    """
    now = timezone.now()
    today_local = timezone.localtime(now).date()
    cache_key = get_homepage_cache_key(today_local)

    context = None
    try:
        cached_context = cache.get(cache_key)
        if cached_context and isinstance(cached_context, dict):
            context = cached_context
    except Exception as ce:
        logger.warning("Homepage API cache check error: %s", ce)

    if context is None:
        context, _ = _build_homepage_context(now=now, auto_seed=False)

    store_setting = context.get("store_setting")
    deals_expired = bool(store_setting and store_setting.is_deals_expired(now))
    deals_items = [] if deals_expired else context.get("todays_deals", [])

    return JsonResponse(
        {
            "hero_banner": {
                "desktop": context.get("hero_desktop"),
                "mobile": context.get("hero_mobile"),
            },
            "hero_promo_cards": {
                "desktop": context.get("desktop_hero_cards", []),
                "mobile": context.get("mobile_hero_cards", []),
            },
            "hero_feature_items": {
                "desktop": context.get("desktop_feature_items", []),
                "mobile": context.get("mobile_feature_items", []),
            },
            "daywise_offers": context.get("daywise_offers", []),
            "promo_banner_cards": context.get("promo_banners", []),
            "store_setting": _serialize_store_setting(store_setting, now=now),
            "mobile_welcome_card": _serialize_mobile_welcome_card(store_setting, now=now),
            "mobile_sections": _serialize_mobile_sections(store_setting),
            "first_order_offer": _get_first_order_offer_for_request(request),
            "todays_deals": {
                "title": context.get("deals_title", "Today's Deals"),
                "timer_mode": store_setting.deals_timer_mode if store_setting else "daily_midnight",
                "end_datetime": context.get("deals_end_iso") or None,
                "is_expired": deals_expired,
                "items": deals_items,
            },
            "top_categories_tabs": context.get("top_categories_tabs", []),
        }
    )


def categories(request):
    base_url = get_canonical_base_url()
    try:
        ensure_categories_exist()
        approved_subs_prefetch = Prefetch(
            "subcategories",
            queryset=Subcategory.objects.filter(is_active=True, approval_status="approved").order_by("display_order", "name"),
        )
        categories_list = list(
            Category.objects.filter(is_active=True, approval_status="approved")
            .annotate(active_product_count=Count("products", filter=Q(products__is_active=True, products__approval_status="approved")))
            .prefetch_related(approved_subs_prefetch)
            .order_by("display_order", "name")
        )
    except Exception as e:
        logger.exception("Error fetching categories: %s", e)
        categories_list = []

    for cat in categories_list:
        cat.clean_description = clean_seo_copy(cat.description)

    categories_drilldown_data = [
        {
            "id": cat.id,
            "name": cat.name,
            "slug": (cat.slug or "").lower(),
            "image_url": cat.get_image_url(),
            "description": cat.clean_description or "Browse available products in this category for online ordering in Kanpur.",
            "product_count": getattr(cat, "active_product_count", 0),
            "subcategories": [
                {
                    "id": sub.id,
                    "name": sub.name,
                    "slug": sub.slug or "",
                    "image_url": sub.get_image_url(),
                }
                for sub in cat.subcategories.all()
            ],
        }
        for cat in categories_list
    ]

    item_list = [
        {
            "@type": "ListItem",
            "position": idx,
            "name": cat.name,
            "url": f"{base_url}/shop/?category={cat.slug.lower()}",
        }
        for idx, cat in enumerate(categories_list, start=1)
        if cat.slug
    ]
    categories_schema = {
        "@context": "https://schema.org",
        "@graph": [
            {
                "@type": "BreadcrumbList",
                "itemListElement": [
                    {"@type": "ListItem", "position": 1, "name": "Home", "item": f"{base_url}/"},
                    {"@type": "ListItem", "position": 2, "name": "Categories", "item": f"{base_url}/categories/"},
                ],
            },
            {
                "@type": "CollectionPage",
                "name": f"Product Categories on {BRAND_NAME} in {PRIMARY_CITY}",
                "url": f"{base_url}/categories/",
                "description": (
                    f"Explore active product categories available on {BRAND_NAME} for online ordering in {PRIMARY_CITY}, {PRIMARY_STATE}."
                ),
                "mainEntity": {
                    "@type": "ItemList",
                    "numberOfItems": len(item_list),
                    "itemListElement": item_list,
                },
            },
        ],
    }

    return render(request, "home/categories.html", {
        "categories_list": categories_list,
        "categories_drilldown_data": categories_drilldown_data,
        "categories_schema_json": to_json_ld(categories_schema),
    })


ALLOWED_INDEXABLE_SHOP_PARAMS = {"category", "subcategory", "page"}
DEFAULT_MIN_INDEXABLE_SUBCATEGORY_PRODUCTS = 3
MIN_INDEXABLE_SUBCATEGORY_DESC_LEN = 40


def _is_subcategory_indexable(sub, product_count: int) -> bool:
    """
    Evaluate whether a subcategory page should be indexed and included in sitemap.xml.
    Uses MIN_INDEXABLE_SUBCATEGORY_PRODUCTS as a baseline, while preserving 1-2 product
    subcategories that carry substantive unique descriptive copy.
    """
    from django.conf import settings

    if not sub or not getattr(sub, "is_active", False):
        return False
    if getattr(sub, "approval_status", "approved") != "approved":
        return False
    if product_count <= 0:
        return False
    min_products = int(getattr(settings, "MIN_INDEXABLE_SUBCATEGORY_PRODUCTS", DEFAULT_MIN_INDEXABLE_SUBCATEGORY_PRODUCTS))
    if product_count >= min_products:
        return True
    cleaned_desc = clean_seo_copy(getattr(sub, "description", ""))
    return len(cleaned_desc) >= MIN_INDEXABLE_SUBCATEGORY_DESC_LEN


@never_cache
def shop(request):
    base_url = get_canonical_base_url()
    category_slug = request.GET.get("category", "").strip().lower()
    subcategory_slug = request.GET.get("subcategory", "").strip().lower()
    search_query = (request.GET.get("search", "") or request.GET.get("q", "")).strip()
    sort = request.GET.get("sort", "default").strip().lower()
    max_price_raw = request.GET.get("max_price", "").strip()
    max_price_val = None
    if max_price_raw:
        try:
            cand_price = Decimal(max_price_raw)
            if cand_price > Decimal("0"):
                max_price_val = cand_price
        except Exception:
            max_price_val = None
    page_param = request.GET.get("page", "1").strip()

    try:
        ensure_categories_exist()
        if not Product.objects.exists():
            from django.core.management import call_command
            try:
                call_command("loaddata", "initial_products.json", verbosity=0)
            except Exception as se:
                logger.warning("Could not auto-seed initial products: %s", se)

        approved_subs_prefetch = Prefetch(
            "subcategories",
            queryset=Subcategory.objects.filter(is_active=True, approval_status="approved").order_by("display_order", "name"),
        )
        categories_list = list(
            Category.objects.filter(is_active=True, approval_status="approved")
            .prefetch_related(approved_subs_prefetch)
            .order_by("display_order", "name")
        )

        selected_category = None
        selected_subcategory = None
        matching_subcategories = []
        if category_slug and category_slug != "all":
            selected_category = Category.objects.filter(slug__iexact=category_slug, is_active=True, approval_status="approved").first()
        if subcategory_slug and subcategory_slug != "all":
            sub_qs = Subcategory.objects.filter(
                slug__iexact=subcategory_slug,
                is_active=True,
                approval_status="approved",
                category__approval_status="approved",
            ).select_related("category")
            if selected_category:
                matching_subcategories = list(sub_qs.filter(category=selected_category)) or list(sub_qs)
            else:
                matching_subcategories = list(sub_qs)
            if matching_subcategories:
                # Prefer a matching row with descriptive copy for metadata consistency
                selected_subcategory = next(
                    (s for s in matching_subcategories if (s.description or "").strip()),
                    matching_subcategories[0],
                )
            if selected_subcategory and not selected_category and selected_subcategory.category.is_active:
                selected_category = selected_subcategory.category

        products_qs = (
            Product.objects.filter(is_active=True, approval_status="approved")
            .select_related("category_ref", "subcategory_ref")
            .prefetch_related(
                "gallery_images",
                "variants",
                "variants__size",
                "variants__colour",
                "variants__images",
                "colours",
                "colours__images",
                "sizes",
            )
        )

        if selected_category:
            cat_filter = Q(category_ref=selected_category) | Q(category__iexact=selected_category.name)
            if selected_category.slug.lower() == "period-care":
                cat_filter |= (
                    Q(subcategory__icontains="period")
                    | Q(subcategory__icontains="menstrual")
                    | Q(subcategory__icontains="sanitary")
                    | Q(name__icontains="sanitary")
                    | Q(name__icontains="menstrual")
                    | Q(name__icontains="period pad")
                )
            products_qs = products_qs.filter(cat_filter)
        elif category_slug and category_slug != "all":
            clean_cat = category_slug.replace("-", " ")
            products_qs = products_qs.filter(
                Q(category_ref__slug__iexact=category_slug) | Q(category__iexact=clean_cat)
            )

        if matching_subcategories:
            sub_filter = Q(subcategory_ref__in=matching_subcategories)
            for sub_obj in matching_subcategories:
                if sub_obj.name:
                    sub_filter |= Q(subcategory__iexact=sub_obj.name)
            products_qs = products_qs.filter(sub_filter)
        elif subcategory_slug and subcategory_slug != "all":
            clean_sub = subcategory_slug.replace("-", " ")
            products_qs = products_qs.filter(
                Q(subcategory_ref__slug__iexact=subcategory_slug) | Q(subcategory__iexact=clean_sub)
            )

        if search_query:
            from products.search_service import execute_smart_search
            smart_out = execute_smart_search(search_query)
            matched_ids = [p.id for p in smart_out["products"]]
            products_qs = products_qs.filter(id__in=matched_ids)

        if max_price_val is not None:
            products_qs = products_qs.filter(
                Q(price__lte=max_price_val)
                | Q(product_type="variable", variants__is_active=True, variants__price__lte=max_price_val)
            ).distinct()

        if sort in ("price-low", "low"):
            products_qs = products_qs.order_by("price", "-id")
        elif sort in ("price-high", "high"):
            products_qs = products_qs.order_by("-price", "-id")
        elif sort == "name":
            products_qs = products_qs.order_by("name", "-id")
        elif sort == "newest":
            products_qs = products_qs.order_by("-created_at", "-id")
        elif sort == "discount":
            products_qs = products_qs.order_by("-discount_value", "-created_at", "-id")
        else:
            products_qs = products_qs.order_by("-is_featured", "-created_at", "-id")

        paginator = Paginator(products_qs, 24)
        page_obj = paginator.get_page(page_param)
        ssr_products = [serialize_homepage_product(p) for p in page_obj.object_list]
        total_products_count = paginator.count

        subcategories_for_selected = []
        if selected_category:
            # Deduplicate subcategory pills case-insensitively by slug (keep order, prefer populated/described row)
            deduped_by_slug = {}
            for sub in selected_category.subcategories.all():
                if not sub.is_active or sub.approval_status != "approved" or not sub.slug:
                    continue
                slug_key = sub.slug.lower()
                sub.normalized_slug = slug_key
                existing = deduped_by_slug.get(slug_key)
                if existing is None:
                    deduped_by_slug[slug_key] = sub
                elif not (existing.description or "").strip() and (sub.description or "").strip():
                    deduped_by_slug[slug_key] = sub
            subcategories_for_selected = list(deduped_by_slug.values())

    except Exception as e:
        logger.exception("Error fetching products for shop page: %s", e)
        categories_list = []
        selected_category = None
        selected_subcategory = None
        subcategories_for_selected = []
        page_obj = None
        ssr_products = []
        total_products_count = 0

    # Dynamic SEO metadata, H1, intro copy, canonical (lowercase slugs), and robots rules
    has_noncanonical_param = any(k not in ALLOWED_INDEXABLE_SHOP_PARAMS for k in request.GET.keys())
    has_all_slug_param = category_slug == "all" or subcategory_slug == "all"
    total_pages = page_obj.paginator.num_pages if page_obj else 1
    page_explicitly_set = "page" in request.GET
    is_invalid_page_param = False
    if page_explicitly_set:
        if not page_param.isdigit():
            is_invalid_page_param = True
        else:
            parsed_page = int(page_param)
            if parsed_page < 1 or parsed_page > total_pages:
                is_invalid_page_param = True

    has_unresolved_filter = bool(
        (category_slug and category_slug != "all" and not selected_category)
        or (subcategory_slug and subcategory_slug != "all" and not selected_subcategory)
    )
    has_sort_or_search = bool(
        search_query
        or max_price_val is not None
        or (sort and sort != "default")
        or has_noncanonical_param
        or has_all_slug_param
        or is_invalid_page_param
        or has_unresolved_filter
    )
    is_empty_filter = bool((selected_category or selected_subcategory) and total_products_count == 0)
    is_thin_subcategory = bool(
        selected_subcategory and not _is_subcategory_indexable(selected_subcategory, total_products_count)
    )
    should_noindex = bool(has_sort_or_search or is_empty_filter or is_thin_subcategory)

    base_shop_path = "/shop/"
    query_parts = []
    if selected_category and selected_category.slug:
        cat_slug_canon = selected_category.slug.lower()
        query_parts.append(f"category={cat_slug_canon}")
        if selected_subcategory and selected_subcategory.slug:
            sub_slug_canon = selected_subcategory.slug.lower()
            query_parts.append(f"subcategory={sub_slug_canon}")
    elif selected_subcategory and selected_subcategory.slug:
        cat_slug_canon = selected_subcategory.category.slug.lower()
        sub_slug_canon = selected_subcategory.slug.lower()
        query_parts.append(f"category={cat_slug_canon}")
        query_parts.append(f"subcategory={sub_slug_canon}")

    clean_category_url = f"{base_url}{base_shop_path}" + (f"?{'&'.join(query_parts)}" if query_parts else "")
    page_num = page_obj.number if page_obj else 1
    if page_num > 1 and not should_noindex:
        sep = "&" if query_parts else "?"
        canonical_shop_url = f"{clean_category_url}{sep}page={page_num}"
    else:
        canonical_shop_url = clean_category_url

    pagination_query_prefix = "&".join(
        query_parts
        + ([f"search={search_query}"] if search_query else [])
        + ([f"max_price={max_price_raw}"] if max_price_val is not None else [])
        + ([f"sort={sort}"] if sort and sort != "default" else [])
    )

    if selected_subcategory:
        cat_label = selected_category.name if selected_category else selected_subcategory.category.name
        page_h1 = f"{selected_subcategory.name} Online in {PRIMARY_CITY}"
        seo_title = f"{selected_subcategory.name} — {cat_label} in {PRIMARY_CITY} | {BRAND_NAME}"
        cleaned_sub_desc = clean_seo_copy(selected_subcategory.description)
        if cleaned_sub_desc:
            category_intro = cleaned_sub_desc
            seo_description = trim_seo_text(
                f"Shop {selected_subcategory.name} in {PRIMARY_CITY} on {BRAND_NAME}. {cleaned_sub_desc}",
                max_len=160,
            )
        else:
            category_intro = (
                f"Browse {total_products_count} product(s) in {selected_subcategory.name} under {cat_label} "
                f"available for online ordering in {PRIMARY_CITY}, {PRIMARY_STATE} via {BRAND_NAME}."
            )
            seo_description = trim_seo_text(
                f"Order {selected_subcategory.name} online in {PRIMARY_CITY} from {cat_label} on {BRAND_NAME}. "
                f"Explore {total_products_count} available product(s) on our website.",
                max_len=160,
            )
    elif selected_category:
        page_h1 = f"{selected_category.name} Online in {PRIMARY_CITY}"
        seo_title = f"{selected_category.name} Online in {PRIMARY_CITY} | {BRAND_NAME}"
        cleaned_cat_desc = clean_seo_copy(selected_category.description)
        sub_names = [s.name for s in subcategories_for_selected[:5]]
        sub_summary = f" Explore subcategories including {', '.join(sub_names)}." if sub_names else ""
        if cleaned_cat_desc:
            category_intro = f"{cleaned_cat_desc}{sub_summary}"
            seo_description = trim_seo_text(
                f"Shop {selected_category.name} online in {PRIMARY_CITY} on {BRAND_NAME}. {cleaned_cat_desc}",
                max_len=160,
            )
        else:
            category_intro = (
                f"Browse {total_products_count} product(s) in {selected_category.name} available for online ordering "
                f"in {PRIMARY_CITY}, {PRIMARY_STATE} on {BRAND_NAME}.{sub_summary}"
            )
            seo_description = trim_seo_text(
                f"Explore and order {selected_category.name} online in {PRIMARY_CITY}, {PRIMARY_STATE} on {BRAND_NAME}. "
                f"{total_products_count} product(s) available.{sub_summary}",
                max_len=160,
            )
    else:
        page_h1 = f"Shop Products Online in {PRIMARY_CITY}"
        seo_title = f"Shop Everyday Products Online in {PRIMARY_CITY} | {BRAND_NAME}"
        cat_sample = ", ".join(c.name for c in categories_list[:6])
        category_intro = (
            f"Explore {total_products_count} available product(s) across active {BRAND_NAME} categories"
            f"{' such as ' + cat_sample if cat_sample else ''} for online ordering in {PRIMARY_CITY}, {PRIMARY_STATE}."
        )
        seo_description = trim_seo_text(
            f"Shop everyday products online in {PRIMARY_CITY}, {PRIMARY_STATE} with {BRAND_NAME}. "
            f"Browse active categories and order directly through our website.",
            max_len=160,
        )

    if page_num > 1 and not has_sort_or_search:
        seo_title = f"{seo_title} (Page {page_num})"

    # BreadcrumbList + CollectionPage + ItemList JSON-LD
    breadcrumb_items = [
        {"@type": "ListItem", "position": 1, "name": "Home", "item": f"{base_url}/"},
        {"@type": "ListItem", "position": 2, "name": "Shop", "item": f"{base_url}/shop/"},
    ]
    if selected_category and selected_category.slug:
        cat_slug_canon = selected_category.slug.lower()
        breadcrumb_items.append({
            "@type": "ListItem",
            "position": 3,
            "name": selected_category.name,
            "item": f"{base_url}/shop/?category={cat_slug_canon}",
        })
        if selected_subcategory and selected_subcategory.slug:
            sub_slug_canon = selected_subcategory.slug.lower()
            breadcrumb_items.append({
                "@type": "ListItem",
                "position": 4,
                "name": selected_subcategory.name,
                "item": f"{base_url}/shop/?category={cat_slug_canon}&subcategory={sub_slug_canon}",
            })

    shop_item_list = [
        {
            "@type": "ListItem",
            "position": idx,
            "name": item["name"],
            "url": f"{base_url}/product/{item['id']}/",
        }
        for idx, item in enumerate(ssr_products, start=1)
    ]
    shop_schema = {
        "@context": "https://schema.org",
        "@graph": [
            {"@type": "BreadcrumbList", "itemListElement": breadcrumb_items},
            {
                "@type": "CollectionPage",
                "name": page_h1,
                "url": canonical_shop_url,
                "description": seo_description,
                "mainEntity": {
                    "@type": "ItemList",
                    "numberOfItems": len(shop_item_list),
                    "itemListElement": shop_item_list,
                },
            },
        ],
    }

    return render(request, "home/shop.html", {
        "ssr_products": ssr_products,
        "page_obj": page_obj,
        "total_products_count": total_products_count,
        "categories_list": categories_list,
        "selected_category": selected_category,
        "selected_subcategory": selected_subcategory,
        "subcategories_for_selected": subcategories_for_selected,
        "search_query": search_query,
        "selected_sort": sort,
        "selected_max_price": max_price_raw if max_price_val is not None else "",
        "page_h1": page_h1,
        "seo_title": seo_title,
        "seo_description": seo_description,
        "category_intro": category_intro,
        "canonical_shop_url": canonical_shop_url,
        "clean_category_url": clean_category_url,
        "should_noindex": should_noindex,
        "pagination_query_prefix": pagination_query_prefix,
        "shop_schema_json": to_json_ld(shop_schema),
    })


def search_view(request):
    """
    Search results page displaying matching products with multilingual (English/Hindi/Hinglish),
    synonym, and constrained typo-tolerant ranking without unrelated fallback pollution.
    """
    from products.search_service import execute_smart_search

    query = request.GET.get("q", "").strip() or request.GET.get("search", "").strip()
    category_slug = request.GET.get("category", "").strip().lower()
    subcategory_slug = request.GET.get("subcategory", "").strip().lower()
    sort = request.GET.get("sort", "relevance").strip()

    search_out = execute_smart_search(
        query,
        category_slug=category_slug,
        subcategory_slug=subcategory_slug,
        sort=sort,
    )
    products_qs = search_out["queryset"]
    categories_list = Category.objects.filter(is_active=True, approval_status="approved").prefetch_related(
        Prefetch("subcategories", queryset=Subcategory.objects.filter(is_active=True, approval_status="approved"))
    ).order_by("display_order")

    return render(request, "home/search.html", {
        "products": products_qs,
        "query": query,
        "suggested_query": search_out["suggested_query"],
        "matched_synonym": search_out["matched_synonym"],
        "match_tier": search_out["match_tier"],
        "helpful_suggestions": search_out["helpful_suggestions"],
        "category_fallback": False,
        "fallback_category_name": "",
        "results_count": products_qs.count(),
        "categories_list": categories_list,
        "selected_category": category_slug,
        "selected_subcategory": subcategory_slug,
        "selected_sort": sort,
    })


def search_suggestions_api(request):
    """
    Live autocomplete search API using unified multilingual SearchService.
    """
    from products.search_service import execute_smart_search, normalize_query_text

    query = request.GET.get("q", "").strip()
    norm_q = normalize_query_text(query)
    if len(norm_q) < 2:
        return JsonResponse({"products": [], "colours": [], "categories": [], "did_you_mean": ""})

    search_out = execute_smart_search(norm_q, limit=5)
    prod_results = [
        {
            "id": p.id,
            "name": p.name,
            "brand": p.brand or "",
            "pack_size": p.display_pack_label,
            "category": p.category,
            "price": str(p.min_price if p.is_variable else p.price),
            "image_url": p.get_image_url(),
            "url": f"/product/{p.id}/",
        }
        for p in search_out["products"]
    ]

    words = norm_q.split()[:3]
    col_q = Q()
    for w in words:
        col_q &= (Q(name__icontains=w) | Q(color_master__name__icontains=w))
    colours = list(
        ProductColour.objects.filter(is_active=True, product__is_active=True, product__approval_status="approved")
        .filter(col_q)
        .select_related("product")[:5]
    )
    col_results = []
    seen_colours = set()
    for c in colours:
        key = (c.name.lower(), c.product_id)
        if key in seen_colours:
            continue
        seen_colours.add(key)
        col_results.append({
            "id": c.id,
            "name": c.name,
            "color_code": c.color_code,
            "product_name": c.product.name,
            "product_id": c.product_id,
            "image_url": c.get_primary_image_url(),
            "url": f"/product/{c.product_id}/?colour={c.name}",
        })

    cat_results = []
    for cat in Category.objects.filter(is_active=True, approval_status="approved", name__icontains=norm_q)[:3]:
        cat_results.append({
            "name": cat.name,
            "type": "Category",
            "url": f"/shop/?category={cat.slug}",
        })
    for sub in Subcategory.objects.filter(
        is_active=True,
        approval_status="approved",
        category__is_active=True,
        category__approval_status="approved",
        name__icontains=norm_q,
    ).select_related("category")[:3]:
        cat_results.append({
            "name": sub.name,
            "type": f"In {sub.category.name}",
            "url": f"/shop/?category={sub.category.slug}&subcategory={sub.slug}",
        })

    return JsonResponse({
        "products": prod_results,
        "colours": col_results,
        "categories": cat_results,
        "did_you_mean": search_out["did_you_mean"],
        "matched_synonym": search_out["matched_synonym"],
        "match_tier": search_out["match_tier"],
        "helpful_suggestions": search_out["helpful_suggestions"],
    })


def about(request):
    base_url = get_canonical_base_url()
    try:
        categories_list = list(
            Category.objects.filter(is_active=True, approval_status="approved").order_by("display_order", "name")
        )
        active_product_count = Product.objects.filter(is_active=True, approval_status="approved").count()
    except Exception as e:
        logger.warning("Error loading about page categories: %s", e)
        categories_list = []
        active_product_count = 0

    about_schema = {
        "@context": "https://schema.org",
        "@graph": [
            {
                "@type": "BreadcrumbList",
                "itemListElement": [
                    {"@type": "ListItem", "position": 1, "name": "Home", "item": f"{base_url}/"},
                    {"@type": "ListItem", "position": 2, "name": "About Us", "item": f"{base_url}/about/"},
                ],
            },
            {
                "@type": "AboutPage",
                "name": f"About {BRAND_NAME} — Online Shopping in {PRIMARY_CITY}",
                "url": f"{base_url}/about/",
                "description": BRAND_OVERVIEW_TEXT,
                "about": {"@id": f"{base_url}/#organization"},
            },
        ],
    }

    return render(request, "home/about.html", {
        "categories_list": categories_list,
        "active_product_count": active_product_count,
        "about_schema_json": to_json_ld(about_schema),
    })


ALLOWED_CONTACT_TOPICS = {
    "product": "Product enquiry",
    "order": "Order enquiry",
    "delivery": "Delivery enquiry",
    "other": "Other",
}


def _get_homepage_client_ip(request):
    x_forwarded = request.META.get("HTTP_X_FORWARDED_FOR")
    if x_forwarded:
        return x_forwarded.split(",")[0].strip()
    return request.META.get("REMOTE_ADDR") or "127.0.0.1"


def contact(request):
    from django.conf import settings
    from django.core.exceptions import ValidationError
    from django.core.validators import validate_email
    from django.http import JsonResponse
    from accounts.services.email_service import send_contact_support_email

    base_url = get_canonical_base_url()
    support_email = getattr(settings, "SUPPORT_EMAIL", SUPPORT_EMAIL) or SUPPORT_EMAIL
    contact_schema = {
        "@context": "https://schema.org",
        "@graph": [
            {
                "@type": "BreadcrumbList",
                "itemListElement": [
                    {"@type": "ListItem", "position": 1, "name": "Home", "item": f"{base_url}/"},
                    {"@type": "ListItem", "position": 2, "name": "Contact Us", "item": f"{base_url}/contact/"},
                ],
            },
            {
                "@type": "ContactPage",
                "name": f"Contact {BRAND_NAME} | Customer Support in {PRIMARY_CITY}",
                "url": f"{base_url}/contact/",
                "description": f"Contact {BRAND_NAME} customer support in {PRIMARY_CITY}, {PRIMARY_STATE} via email at {support_email}.",
                "mainEntity": {
                    "@type": "Organization",
                    "@id": f"{base_url}/#organization",
                    "name": BRAND_NAME,
                    "email": support_email,
                },
            },
        ],
    }

    form_values = {"name": "", "email": "", "subject": "", "message": ""}
    contact_feedback = None
    contact_status_code = 200

    if request.method == "POST":
        is_json = bool(request.content_type and "application/json" in request.content_type.lower())
        wants_json = is_json or request.headers.get("X-Requested-With") == "XMLHttpRequest"

        if is_json:
            try:
                payload = json.loads((request.body or b"").decode("utf-8") or "{}")
            except Exception:
                return JsonResponse({"success": False, "error": "Invalid request payload."}, status=400)
        else:
            payload = request.POST

        def _respond(ok: bool, msg: str, status_code: int = 200):
            if wants_json:
                key = "message" if ok else "error"
                return JsonResponse({"success": ok, key: msg}, status=status_code)
            nonlocal contact_feedback, contact_status_code
            contact_feedback = {"success": ok, "message": msg}
            contact_status_code = status_code
            return None

        # Honeypot spam check (hidden field should always stay blank for humans)
        honeypot = str(payload.get("website") or "").strip()
        if honeypot:
            logger.warning("Contact form honeypot triggered from IP %s", _get_homepage_client_ip(request))
            res = _respond(False, "Unable to process your request. Please refresh the page and try again.", 400)
            if res is not None:
                return res
            return render(request, "home/contact.html", {
                "contact_schema_json": to_json_ld(contact_schema),
                "form_values": form_values,
                "contact_feedback": contact_feedback,
            }, status=contact_status_code)

        # Rate limiting: max 5 contact submissions per 15 minutes per client IP
        client_ip = _get_homepage_client_ip(request)
        rate_key = f"contact_submit_rate_{client_ip}"
        attempts = cache.get(rate_key, 0)
        if attempts >= 5:
            res = _respond(
                False,
                f"Too many messages sent recently. Please wait 15 minutes or email {support_email} directly.",
                429,
            )
            if res is not None:
                return res
            return render(request, "home/contact.html", {
                "contact_schema_json": to_json_ld(contact_schema),
                "form_values": form_values,
                "contact_feedback": contact_feedback,
            }, status=contact_status_code)

        name = " ".join(str(payload.get("name") or "").split())
        email = str(payload.get("email") or "").strip().lower()
        topic = str(payload.get("subject") or "").strip()
        message_text = str(payload.get("message") or "").strip()
        form_values = {"name": name, "email": email, "subject": topic, "message": message_text}

        error_msg = None
        if len(name) < 2 or len(name) > 100:
            error_msg = "Please enter your name (2 to 100 characters)."
        elif not email or len(email) > 254:
            error_msg = "Please enter a valid email address."
        else:
            try:
                validate_email(email)
            except ValidationError:
                error_msg = "Please enter a valid email address."

        if not error_msg and topic not in ALLOWED_CONTACT_TOPICS:
            error_msg = "Please select a valid inquiry topic."
        if not error_msg and (len(message_text) < 10 or len(message_text) > 2000):
            error_msg = "Please enter a message between 10 and 2000 characters."

        if error_msg:
            res = _respond(False, error_msg, 400)
            if res is not None:
                return res
            return render(request, "home/contact.html", {
                "contact_schema_json": to_json_ld(contact_schema),
                "form_values": form_values,
                "contact_feedback": contact_feedback,
            }, status=contact_status_code)

        cache.set(rate_key, attempts + 1, 900)

        sent, info = send_contact_support_email(
            name=name,
            customer_email=email,
            topic=topic,
            topic_label=ALLOWED_CONTACT_TOPICS[topic],
            message=message_text,
        )
        if not sent:
            res = _respond(False, info, 503)
            if res is not None:
                return res
            return render(request, "home/contact.html", {
                "contact_schema_json": to_json_ld(contact_schema),
                "form_values": form_values,
                "contact_feedback": contact_feedback,
            }, status=contact_status_code)

        form_values = {"name": "", "email": "", "subject": "", "message": ""}
        success_msg = (
            f"Thank you! Your message has been sent to our support team ({support_email}). "
            "We will get back to you soon."
        )
        res = _respond(True, success_msg, 200)
        if res is not None:
            return res

    return render(request, "home/contact.html", {
        "contact_schema_json": to_json_ld(contact_schema),
        "form_values": form_values,
        "contact_feedback": contact_feedback,
    }, status=contact_status_code)


@login_required
def checkout(request):
    if hasattr(request.user, "delivery_profile"):
        return redirect("delivery:dashboard")
    return render(request, "home/checkout.html")


def help_center(request):
    return render(request, "home/help_center.html")


def track_order(request):
    from delivery.tracking_service import build_order_tracking_payload, is_user_authorized_for_order_tracking

    order_query = request.GET.get("order_id", "").strip()
    found_order = None
    search_performed = False
    error_message = None
    can_view_live_tracking = False
    live_tracking = None

    if order_query:
        search_performed = True
        clean_id = order_query.lstrip("#").strip()
        if not request.user.is_authenticated:
            error_message = "Please sign in to track your order."
        else:
            try:
                from orders.models import Order
                candidate_order = (
                    Order.objects.filter(id=int(clean_id))
                    .select_related("delivery_assignment", "delivery_assignment__partner", "delivery_assignment__partner__user")
                    .first()
                )
                assignment = getattr(candidate_order, "delivery_assignment", None) if candidate_order else None
                authorized, _ = (
                    is_user_authorized_for_order_tracking(request.user, candidate_order, assignment)
                    if candidate_order
                    else (False, "")
                )
                if not candidate_order or not authorized:
                    error_message = f"No order found with ID #{clean_id}. Please check the number and try again."
                else:
                    found_order = candidate_order
                    can_view_live_tracking = True
                    live_tracking, _ = build_order_tracking_payload(found_order, request.user)
            except ValueError:
                error_message = "Please enter a valid numeric Order ID (e.g. 1 or #1042)."

    user_orders = []
    if request.user.is_authenticated and not hasattr(request.user, "delivery_profile"):
        try:
            from orders.models import Order
            user_orders = Order.objects.filter(user=request.user).order_by("-created_at")[:5]
        except Exception as e:
            logger.warning("Error fetching user orders for track_order: %s", e)

    return render(request, "home/track_order.html", {
        "order_query": order_query,
        "found_order": found_order,
        "search_performed": search_performed,
        "error_message": error_message,
        "user_orders": user_orders,
        "can_view_live_tracking": can_view_live_tracking,
        "live_tracking": live_tracking,
    })


def returns_refunds(request):
    return render(request, "home/returns_refunds.html")


def faqs(request):
    base_url = get_canonical_base_url()
    fallback_faqs = [
        {
            "question": "What is TipsyCart?",
            "answer": BRAND_OVERVIEW_TEXT,
        },
        {
            "question": "Where does TipsyCart operate?",
            "answer": f"{BRAND_NAME} currently serves customers in {PRIMARY_CITY}, {PRIMARY_STATE}, India.",
        },
        {
            "question": "How do I browse and order products on TipsyCart?",
            "answer": (
                f"You can browse active product categories on {base_url}/categories/ or {base_url}/shop/, "
                "add items to your cart, and place an order online through our website checkout."
            ),
        },
        {
            "question": "What payment methods are accepted on TipsyCart?",
            "answer": "Available payment methods are shown during checkout, including supported online payments and Cash on Delivery (COD) where enabled.",
        },
        {
            "question": "How can I contact TipsyCart customer support?",
            "answer": f"You can reach our customer support team by email at {SUPPORT_EMAIL} or through our Contact Us page.",
        },
    ]
    try:
        faq_items = list(FAQItem.objects.filter(is_active=True).order_by("display_order", "id"))
    except Exception as e:
        logger.exception("Error fetching FAQs: %s", e)
        faq_items = []

    visible_faqs = (
        [{"question": item.question, "answer": item.answer} for item in faq_items]
        if faq_items
        else fallback_faqs
    )

    faq_schema = {
        "@context": "https://schema.org",
        "@graph": [
            {
                "@type": "BreadcrumbList",
                "itemListElement": [
                    {"@type": "ListItem", "position": 1, "name": "Home", "item": f"{base_url}/"},
                    {"@type": "ListItem", "position": 2, "name": "FAQs", "item": f"{base_url}/faqs/"},
                ],
            },
            {
                "@type": "FAQPage",
                "mainEntity": [
                    {
                        "@type": "Question",
                        "name": qa["question"],
                        "acceptedAnswer": {
                            "@type": "Answer",
                            "text": qa["answer"],
                        },
                    }
                    for qa in visible_faqs
                    if qa.get("question") and qa.get("answer")
                ],
            },
        ],
    }

    return render(request, "home/faqs.html", {
        "faq_items": faq_items,
        "fallback_faqs": fallback_faqs,
        "faq_schema_json": to_json_ld(faq_schema),
    })


def privacy_policy(request):
    return render(request, "home/privacy_policy.html")


def terms_conditions(request):
    return render(request, "home/terms_conditions.html")


def shipping_delivery(request):
    return render(request, "home/shipping_delivery.html")


@never_cache
def delete_account_page(request):
    prefill_email = ""
    if (
        request.user.is_authenticated
        and not request.user.is_staff
        and not request.user.is_superuser
        and not hasattr(request.user, "delivery_profile")
        and not hasattr(request.user, "staff_profile")
        and not hasattr(request.user, "vendor_profile")
    ):
        prefill_email = getattr(request.user, "email", "") or ""
    return render(
        request,
        "home/delete_account.html",
        {"prefill_email": prefill_email},
    )


def _parse_json_or_post(request):
    if request.content_type and "application/json" in request.content_type.lower() and request.body:
        try:
            return json.loads(request.body.decode("utf-8"))
        except Exception:
            return {}
    return request.POST


@require_POST
def delete_account_request_otp(request):
    from accounts.services.deletion_service import initiate_account_deletion_request

    data = _parse_json_or_post(request)
    email = str(data.get("email") or "").strip()
    phone = str(data.get("phone") or "").strip()
    reason = str(data.get("reason") or "").strip()
    raw_ack = data.get("acknowledged")
    acknowledged = (
        raw_ack is True
        or str(raw_ack or "").strip().lower() in ("1", "true", "yes", "on")
    )

    ok, message, extra, status_code = initiate_account_deletion_request(
        email,
        phone,
        reason=reason,
        acknowledged=acknowledged,
        request=request,
    )
    return JsonResponse(
        {
            "success": ok,
            "message": message if ok else "",
            "error": "" if ok else message,
            **extra,
        },
        status=status_code,
    )


@require_POST
def delete_account_verify(request):
    from accounts.services.deletion_service import verify_and_execute_account_deletion

    data = _parse_json_or_post(request)
    email = str(data.get("email") or "").strip()
    phone = str(data.get("phone") or "").strip()
    otp = str(data.get("otp") or "").strip()
    deletion_token = str(data.get("deletion_token") or "").strip()

    ok, message, extra, status_code = verify_and_execute_account_deletion(
        email,
        phone,
        otp,
        deletion_token=deletion_token,
        request=request,
    )
    return JsonResponse(
        {
            "success": ok,
            "message": message if ok else "",
            "error": "" if ok else message,
            **extra,
        },
        status=status_code,
    )


def cart_view(request):
    return redirect("checkout")


@login_required(login_url="/login/")
def wishlist_view(request):
    from accounts.models import WishlistItem

    if hasattr(request.user, "delivery_profile") or hasattr(request.user, "staff_profile") or hasattr(request.user, "vendor_profile"):
        return redirect("/")
    items = (
        WishlistItem.objects.filter(user=request.user)
        .select_related("product", "product__category_ref", "variant")
        .order_by("-created_at")
    )
    return render(request, "home/wishlist.html", {"wishlist_items": items})


@never_cache
def product_detail(request, pk):
    import json
    from django.shortcuts import get_object_or_404
    product = get_object_or_404(
        Product.objects.select_related("category_ref", "subcategory_ref").prefetch_related(
            "gallery_images",
            "colours",
            "colours__images",
            "sizes",
            "variants",
            "variants__colour",
            "variants__colour__images",
            "variants__size",
            "variants__images",
        ),
        pk=pk,
        is_active=True,
        approval_status="approved",
    )

    all_gallery_images = product.get_all_images()

    # -------------------------------------------------------------------------
    # SIMILAR / RELATED PRODUCTS QUERY
    # -------------------------------------------------------------------------
    similar_products = []
    try:
        base_qs = Product.objects.filter(is_active=True).exclude(pk=product.pk).select_related(
            "category_ref", "subcategory_ref"
        )
        subcat_matches = []
        if product.subcategory_ref:
            subcat_matches = list(base_qs.filter(subcategory_ref=product.subcategory_ref)[:8])
        elif product.subcategory:
            subcat_matches = list(base_qs.filter(subcategory=product.subcategory)[:8])

        cat_matches = []
        if len(subcat_matches) < 4:
            needed = 8 - len(subcat_matches)
            sub_ids = [p.id for p in subcat_matches]
            if product.category_ref:
                cat_matches = list(base_qs.filter(category_ref=product.category_ref).exclude(id__in=sub_ids)[:needed])
            elif product.category:
                cat_matches = list(base_qs.filter(category=product.category).exclude(id__in=sub_ids)[:needed])

        similar_products = (subcat_matches + cat_matches)[:8]
    except Exception as e:
        logger.warning("Error fetching similar products: %s", e)
        similar_products = []

    active_variants_list = [v for v in product.variants.all() if v.is_active]
    is_variable = bool(product.is_variable and active_variants_list)

    # -------------------------------------------------------------------------
    # LINKED SIMILAR PRODUCTS / STYLES (MEESHO / AMAZON STYLE)
    # -------------------------------------------------------------------------
    style_options = product.get_all_style_options(limit=10)

    category_slug = ""
    if product.category_ref:
        if (
            product.category_ref.is_active
            and getattr(product.category_ref, "approval_status", "approved") == "approved"
            and product.category_ref.slug
        ):
            category_slug = product.category_ref.slug
    elif product.category:
        category_slug = slugify(product.category)

    subcategory_slug = ""
    if product.subcategory_ref:
        if (
            category_slug
            and product.subcategory_ref.is_active
            and getattr(product.subcategory_ref, "approval_status", "approved") == "approved"
            and product.subcategory_ref.slug
        ):
            subcategory_slug = product.subcategory_ref.slug
    elif product.subcategory and category_slug:
        subcategory_slug = slugify(product.subcategory)

    requested_colour = (request.GET.get("colour", "") or request.GET.get("color", "")).strip()
    requested_colour_id = (request.GET.get("colour_id", "") or request.GET.get("color_id", "")).strip()

    context = {
        "product": product,
        "is_variable": is_variable,
        "gallery_images": all_gallery_images,
        "gallery_images_json": json.dumps(all_gallery_images),
        "style_options": style_options,
        "similar_products": similar_products,
        "unit_selector_label": product.unit_selector_label,
        "category_slug": category_slug,
        "subcategory_slug": subcategory_slug,
        "requested_colour": requested_colour,
        "requested_colour_id": requested_colour_id,
    }

    colours = []
    sizes = []
    variants = []

    if is_variable:
        colours = [c for c in product.colours.all() if c.is_active]
        sizes = [s for s in product.sizes.all() if s.is_active]
        variants = active_variants_list

        # Only synthesize sizes if product has NEITHER colours NOR explicit sizes (size-only variants)
        if not colours and not sizes and variants:
            seen_names = set()
            sizes = []
            for v in variants:
                opt_name = v.variant_name or v.get_title()
                if opt_name and opt_name not in seen_names:
                    seen_names.add(opt_name)
                    sizes.append({
                        "id": v.size_id or v.id,
                        "name": opt_name,
                    })

        colours_data = [
            {
                "id": c.id,
                "name": c.name,
                "display_label": c.get_display_label(),
                "color_code": c.color_code,
                "images": c.get_all_images(),
            }
            for c in colours
        ]

        variants_data = []
        for v in variants:
            v_all_imgs = [img["url"] for img in v.get_all_images()]
            variants_data.append({
                "id": v.id,
                "colour_id": v.colour_id,
                "colour_name": v.colour.name if v.colour else "",
                "size_id": v.size_id or v.id,
                "size_name": v.size.name if v.size else (v.variant_name or v.get_title()),
                "variant_name": v.variant_name or "",
                "unit": v.unit or "",
                "unit_value": str(v.unit_value) if v.unit_value else "",
                "title": v.get_title(),
                "sku": v.sku,
                "price": str(v.price),
                "original_price": str(v.original_price or v.price),
                "discount_percentage": v.discount_percentage,
                "savings_amount": str(v.savings_amount),
                "stock": v.stock,
                "is_in_stock": v.is_in_stock,
                "image_url": v.get_image_url(),
                "images": v_all_imgs,
                "has_custom_image": bool(v_all_imgs),
            })

        context.update({
            "colours": colours,
            "sizes": sizes,
            "variants": variants,
            "colours_json": json.dumps(colours_data),
            "variants_json": json.dumps(variants_data),
        })

    product_seo = build_product_seo(
        product=product,
        is_variable=is_variable,
        variants=variants,
        colours=colours,
        sizes=sizes,
        base_url=get_canonical_base_url(),
    )
    context.update(product_seo)

    return render(request, "home/product_detail.html", context)


@never_cache
@require_GET
def product_stock_api(request, pk):
    """Public live-stock endpoint so product detail pages stay synced without stale cache."""
    from django.shortcuts import get_object_or_404

    product = get_object_or_404(
        Product.objects.prefetch_related("variants"),
        pk=pk,
        is_active=True,
        approval_status="approved",
    )
    active_variants = [v for v in product.variants.all() if v.is_active]
    is_var = bool(product.is_variable and active_variants)
    total_stock = sum(max(0, v.stock) for v in active_variants) if is_var else max(0, int(product.stock or 0))
    return JsonResponse({
        "success": True,
        "product_id": product.id,
        "is_variable": is_var,
        "stock": int(product.stock or 0),
        "total_stock": total_stock,
        "is_available": bool(product.is_available and total_stock > 0),
        "price": str(product.price),
        "original_price": str(product.original_price or product.price),
        "variants": [
            {
                "id": v.id,
                "stock": int(v.stock or 0),
                "is_in_stock": bool(v.is_in_stock),
                "price": str(v.price),
                "original_price": str(v.original_price or v.price),
            }
            for v in active_variants
        ],
    })


@require_GET
def favicon_ico(request):
    """Serve /favicon.ico cleanly from the official TipsyCart logo for browsers and Google crawlers."""
    import io
    import os
    from django.conf import settings
    from PIL import Image

    logo_path = os.path.join(settings.BASE_DIR, "Homepage", "static", "home", "images", "tipsycart-logo.png")
    if not os.path.exists(logo_path):
        return HttpResponse(status=404)
    try:
        with Image.open(logo_path) as img:
            rgba = img.convert("RGBA")
            buf = io.BytesIO()
            rgba.save(buf, format="ICO", sizes=[(16, 16), (32, 32), (48, 48)])
            resp = HttpResponse(buf.getvalue(), content_type="image/x-icon")
    except Exception:
        with open(logo_path, "rb") as fh:
            resp = HttpResponse(fh.read(), content_type="image/png")
    resp["Cache-Control"] = "public, max-age=86400"
    return resp


@require_GET
def site_webmanifest(request):
    """Serve Web App Manifest with official TipsyCart icons and brand colors."""
    base_url = get_canonical_base_url()
    icon_src = f"{base_url}/static/home/images/tipsycart-logo.png"
    manifest = {
        "name": BRAND_NAME,
        "short_name": BRAND_NAME,
        "description": BRAND_OVERVIEW_TEXT,
        "start_url": "/",
        "display": "standalone",
        "background_color": "#ffffff",
        "theme_color": "#0f2544",
        "icons": [
            {"src": icon_src, "sizes": "192x192", "type": "image/png", "purpose": "any"},
            {"src": icon_src, "sizes": "512x512", "type": "image/png", "purpose": "any maskable"},
        ],
    }
    resp = HttpResponse(json.dumps(manifest), content_type="application/manifest+json; charset=utf-8")
    resp["Cache-Control"] = "public, max-age=86400"
    return resp


def subscribe_newsletter(request):
    if request.method != "POST":
        from django.http import JsonResponse
        return JsonResponse({"success": False, "message": "Method not allowed."}, status=405)

    import json
    from django.core.validators import validate_email
    from django.core.exceptions import ValidationError
    from django.http import JsonResponse

    email = ""
    if request.content_type and "application/json" in request.content_type.lower():
        try:
            data = json.loads(request.body.decode("utf-8"))
            email = str(data.get("email", "")).strip()
        except Exception:
            return JsonResponse({"success": False, "message": "Invalid JSON format."}, status=400)
    else:
        email = str(request.POST.get("email", "")).strip()

    if not email:
        return JsonResponse({"success": False, "message": "Please enter your email address."}, status=400)

    try:
        validate_email(email)
    except ValidationError:
        return JsonResponse({"success": False, "message": "Please enter a valid email address (e.g. name@example.com)."}, status=400)

    subscribers = request.session.get("newsletter_subscribers", [])
    if email.lower() not in [s.lower() for s in subscribers]:
        subscribers.append(email)
        request.session["newsletter_subscribers"] = subscribers

    logger.info("Newsletter subscriber recorded: %s", email)
    return JsonResponse({
        "success": True,
        "message": "Thank you for subscribing! You'll receive offers and updates from TipsyCart."
    })


def health_check(request):
    """
    Production health-check endpoint for Render zero-downtime deploys and uptime monitors.
    Returns 200 OK when the web service and database are operational.
    """
    from django.db import connection
    db_ok = False
    error_msg = None
    try:
        with connection.cursor() as cursor:
            cursor.execute("SELECT 1;")
            row = cursor.fetchone()
            if row and row[0] == 1:
                db_ok = True
    except Exception as exc:
        logger.error("Health check database error: %s", exc)
        error_msg = str(exc)

    status_code = 200 if db_ok else 503
    return JsonResponse(
        {
            "status": "healthy" if db_ok else "unhealthy",
            "service": "TipsyCart",
            "database": "connected" if db_ok else "disconnected",
            "database_error": error_msg if not db_ok else None,
        },
        status=status_code,
    )


def robots_txt(request):
    """
    Search engine robots directives. Allows indexing of public storefront pages
    while strictly disallowing crawling of admin, accounts, dashboard, driver/delivery portal,
    and checkout/cart endpoints.
    """
    base_url = get_canonical_base_url()

    lines = [
        "User-agent: *",
        "Allow: /",
        "Allow: /static/",
        "Allow: /favicon.ico",
        "Allow: /site.webmanifest",
        "Allow: /shop/",
        "Allow: /categories/",
        "Allow: /product/",
        "Allow: /products/",
        "Allow: /about/",
        "Allow: /contact/",
        "Allow: /contact-us/",
        "Allow: /help-center/",
        "Allow: /faqs/",
        "Allow: /returns-refunds/",
        "Allow: /return-refund-policy/",
        "Allow: /privacy-policy/",
        "Allow: /terms-conditions/",
        "Allow: /terms-and-conditions/",
        "Allow: /shipping-delivery/",
        "Allow: /shipping-delivery-policy/",
        "Allow: /delete-account/",
        "Disallow: /admin/",
        "Disallow: /accounts/",
        "Disallow: /dashboard/",
        "Disallow: /driver/",
        "Disallow: /delivery/",
        "Disallow: /staff/",
        "Disallow: /vendor/",
        "Disallow: /orders/checkout/",
        "Disallow: /orders/cart/",
        "Disallow: /checkout/",
        "Disallow: /cart/",
        "Disallow: /login/",
        "Disallow: /register/",
        "Disallow: /track-order/",
        "Disallow: /api/",
        "",
        f"Sitemap: {base_url}/sitemap.xml",
    ]
    return HttpResponse("\n".join(lines), content_type="text/plain; charset=utf-8")


SITEMAP_MAX_URLS = 50000


def _product_in_category(cat, prod_tuple):
    """Return True if an active product tuple matches a Category via FK, legacy text, or period-care fallback."""
    cat_ref_id, cat_name, _, _, prod_name, prod_sub_name = prod_tuple
    if cat_ref_id == cat.id:
        return True
    if cat_name and cat.name and cat_name.strip().lower() == cat.name.strip().lower():
        return True
    if (cat.slug or "").lower() == "period-care":
        sub_l = (prod_sub_name or "").lower()
        name_l = (prod_name or "").lower()
        if any(k in sub_l for k in ("period", "menstrual", "sanitary")) or any(
            k in name_l for k in ("sanitary", "menstrual", "period pad")
        ):
            return True
    return False


def sitemap_xml(request):
    """
    XML sitemap for Google and search engines.
    Dynamically includes active storefront pages, non-empty deduplicated
    category/subcategory landing pages (case-insensitive canonical slugs),
    and active catalog products using the canonical production base URL.
    Excludes private routes, empty category/subcategory pages, and duplicates.
    """
    from django.utils.html import escape

    base_url = get_canonical_base_url()

    static_urls = [
        {"loc": f"{base_url}/", "changefreq": "daily", "priority": "1.0"},
        {"loc": f"{base_url}/shop/", "changefreq": "daily", "priority": "0.9"},
        {"loc": f"{base_url}/categories/", "changefreq": "weekly", "priority": "0.85"},
        {"loc": f"{base_url}/about/", "changefreq": "monthly", "priority": "0.6"},
        {"loc": f"{base_url}/contact/", "changefreq": "monthly", "priority": "0.6"},
        {"loc": f"{base_url}/help-center/", "changefreq": "monthly", "priority": "0.5"},
        {"loc": f"{base_url}/faqs/", "changefreq": "monthly", "priority": "0.5"},
        {"loc": f"{base_url}/returns-refunds/", "changefreq": "monthly", "priority": "0.5"},
        {"loc": f"{base_url}/privacy-policy/", "changefreq": "monthly", "priority": "0.5"},
        {"loc": f"{base_url}/terms-conditions/", "changefreq": "monthly", "priority": "0.5"},
        {"loc": f"{base_url}/shipping-delivery/", "changefreq": "monthly", "priority": "0.5"},
    ]

    active_product_rows = []
    try:
        active_product_rows = list(
            Product.objects.filter(is_active=True, approval_status="approved")
            .values_list("category_ref_id", "category", "subcategory_ref_id", "subcategory", "name", "created_at", "id")
            .order_by("-created_at")
        )
    except Exception as e:
        logger.warning("Could not fetch product index data for sitemap: %s", e)

    category_urls = []
    seen_urls = {item["loc"] for item in static_urls}
    try:
        active_categories = Category.objects.filter(is_active=True, approval_status="approved").prefetch_related("subcategories").order_by("display_order", "id")
        # Tuple shape expected by _product_in_category: (cat_ref_id, cat_name, sub_ref_id, sub_name, prod_name, sub_name)
        prod_match_tuples = [(r[0], r[1], r[2], r[3], r[4], r[3]) for r in active_product_rows]

        for cat in active_categories:
            if not cat.slug:
                continue
            cat_slug_lower = cat.slug.strip().lower()
            cat_products = [pt for pt in prod_match_tuples if _product_in_category(cat, pt)]
            if not cat_products:
                continue

            cat_loc = f"{base_url}/shop/?category={cat_slug_lower}"
            if cat_loc not in seen_urls:
                seen_urls.add(cat_loc)
                category_urls.append({"loc": cat_loc, "changefreq": "daily", "priority": "0.85"})

            # Group subcategories sharing the same case-insensitive slug under this category
            sub_groups = {}
            for sub in cat.subcategories.filter(is_active=True, approval_status="approved").order_by("display_order", "name"):
                if not sub.slug:
                    continue
                sub_groups.setdefault(sub.slug.strip().lower(), []).append(sub)

            for sub_slug_lower, group_subs in sub_groups.items():
                group_ids = {s.id for s in group_subs}
                group_names = {(s.name or "").strip().lower() for s in group_subs if s.name}
                sub_product_count = sum(
                    1
                    for pt in cat_products
                    if (pt[2] in group_ids) or ((pt[3] or "").strip().lower() in group_names)
                )
                rep_sub = next(
                    (s for s in group_subs if len(clean_seo_copy(getattr(s, "description", ""))) >= MIN_INDEXABLE_SUBCATEGORY_DESC_LEN),
                    group_subs[0],
                )
                if not _is_subcategory_indexable(rep_sub, sub_product_count):
                    continue
                sub_loc = f"{base_url}/shop/?category={cat_slug_lower}&subcategory={sub_slug_lower}"
                if sub_loc not in seen_urls:
                    seen_urls.add(sub_loc)
                    category_urls.append({"loc": sub_loc, "changefreq": "weekly", "priority": "0.8"})
    except Exception as e:
        logger.warning("Could not fetch categories for sitemap: %s", e)

    product_entries = []
    try:
        remaining_slots = max(0, SITEMAP_MAX_URLS - len(static_urls) - len(category_urls))
        if remaining_slots > 0:
            for r in active_product_rows[:remaining_slots]:
                pid = r[6]
                created_at = r[5]
                loc = f"{base_url}/product/{pid}/"
                if loc in seen_urls:
                    continue
                seen_urls.add(loc)
                lastmod = created_at.strftime("%Y-%m-%d") if created_at else ""
                product_entries.append(
                    {
                        "loc": loc,
                        "lastmod": lastmod,
                        "changefreq": "weekly",
                        "priority": "0.8",
                    }
                )
    except Exception as e:
        logger.warning("Could not build product entries for sitemap: %s", e)

    xml_lines = [
        '<?xml version="1.0" encoding="UTF-8"?>',
        '<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">',
    ]
    for item in (static_urls + category_urls + product_entries)[:SITEMAP_MAX_URLS]:
        xml_lines.append("  <url>")
        xml_lines.append(f"    <loc>{escape(item['loc'])}</loc>")
        if item.get("lastmod"):
            xml_lines.append(f"    <lastmod>{item['lastmod']}</lastmod>")
        xml_lines.append(f"    <changefreq>{item['changefreq']}</changefreq>")
        xml_lines.append(f"    <priority>{item['priority']}</priority>")
        xml_lines.append("  </url>")
    xml_lines.append("</urlset>")

    return HttpResponse("\n".join(xml_lines), content_type="application/xml; charset=utf-8")


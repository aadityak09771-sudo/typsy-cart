from django.conf import settings
from .seo_utils import (
    BRAND_NAME,
    PRIMARY_CITY,
    PRIMARY_STATE,
    SUPPORT_EMAIL,
    build_global_schema,
    to_json_ld,
)


def get_canonical_base_url():
    """
    Returns the single canonical HTTPS base URL (default: https://tipsycart.in),
    never falling back to the internal Render hostname.
    """
    base_url = getattr(settings, "CANONICAL_BASE_URL", "https://tipsycart.in").strip().rstrip("/")
    return base_url or "https://tipsycart.in"


def seo_context(request):
    """
    Supplies canonical URLs, production domain, verified site metadata,
    and safe OnlineStore/WebSite JSON-LD consistently across all templates.
    """
    canonical_base_url = get_canonical_base_url()
    path = request.path if request else "/"
    canonical_url = f"{canonical_base_url}{path}"

    return {
        "canonical_base_url": canonical_base_url,
        "canonical_url": canonical_url,
        "custom_domain_configured": bool(getattr(settings, "CANONICAL_DOMAIN", "")),
        "site_name": BRAND_NAME,
        "support_email": getattr(settings, "SUPPORT_EMAIL", SUPPORT_EMAIL) or SUPPORT_EMAIL,
        "site_city": PRIMARY_CITY,
        "site_region": PRIMARY_STATE,
        "map_tile_url": getattr(settings, "MAP_TILE_URL", "https://{s}.tile.openstreetmap.org/{z}/{x}/{y}.png"),
        "map_attribution": getattr(settings, "MAP_ATTRIBUTION", "&copy; OpenStreetMap contributors"),
        "global_schema_json": to_json_ld(build_global_schema(canonical_base_url)),
    }

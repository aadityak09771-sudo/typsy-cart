from django.conf import settings


def get_canonical_base_url():
    """
    Returns the single canonical HTTPS base URL (default: https://tipsycart.in),
    never falling back to the internal Render hostname.
    """
    base_url = getattr(settings, "CANONICAL_BASE_URL", "https://tipsycart.in").strip().rstrip("/")
    return base_url or "https://tipsycart.in"


def seo_context(request):
    """
    Supplies canonical URLs, production domain, and site metadata
    consistently across all templates.
    """
    canonical_base_url = get_canonical_base_url()
    path = request.path if request else "/"
    canonical_url = f"{canonical_base_url}{path}"

    return {
        "canonical_base_url": canonical_base_url,
        "canonical_url": canonical_url,
        "custom_domain_configured": bool(getattr(settings, "CANONICAL_DOMAIN", "")),
        "site_name": "TipsyCart",
        "site_phone": "+91 80000 00000",
        "site_city": "Kanpur",
        "site_region": "Uttar Pradesh",
    }

import json
import re
from decimal import Decimal
from django.conf import settings
from django.utils.safestring import mark_safe

BRAND_NAME = "TipsyCart"
SUPPORT_EMAIL = getattr(settings, "SUPPORT_EMAIL", "support@tipsycart.in") or "support@tipsycart.in"
PRIMARY_CITY = "Kanpur"
PRIMARY_STATE = "Uttar Pradesh"
PRIMARY_COUNTRY = "IN"
INSTAGRAM_URL = "https://www.instagram.com/tipsycart7/"

BRAND_OVERVIEW_TEXT = (
    "TipsyCart is an online e-commerce platform serving Kanpur, Uttar Pradesh, "
    "offering everyday products across multiple active categories through its website."
)


def to_json_ld(schema_dict):
    """
    Serialize a JSON-LD dictionary safely without HTML-entity corruption
    (e.g. preserving '&' as '&' rather than '&amp;') while escaping '</'.
    """
    payload = json.dumps(schema_dict, ensure_ascii=False)
    return mark_safe(payload.replace("</", "<\\/"))


def trim_seo_text(text, max_len=155):
    """Trim SEO copy on a word boundary so meta descriptions never break mid-word."""
    cleaned = " ".join((text or "").split())
    if len(cleaned) <= max_len:
        return cleaned
    cutoff = cleaned[: max_len - 3].rsplit(" ", 1)[0].rstrip(" .,;:-")
    if not cutoff or len(cutoff) < max_len // 2:
        cutoff = cleaned[: max_len - 3].rstrip(" .,;:-")
    return f"{cutoff}..."


def clean_seo_copy(text):
    """
    Sanitize DB-sourced category/subcategory/product descriptions at render time
    without modifying any database records:
    - removes raw Markdown tokens and leading 'Description:' labels
    - strips stray leading punctuation and unbalanced wrapping quotes
    - replaces unverified delivery-time/temperature promises with verified website phrasing
    """
    s = " ".join((text or "").split())
    if not s:
        return ""

    # Strip outer wrapping straight double-quotes or stray leading/trailing quotes
    if len(s) >= 2 and s[0] == '"' and s[-1] == '"':
        s = s[1:-1].strip()
    elif s.startswith('"') and s.count('"') == 1:
        s = s[1:].strip()
    elif s.endswith('"') and s.count('"') == 1:
        s = s[:-1].strip()

    # Strip Markdown bold/italic/headings and leading "Description:" prefixes
    s = re.sub(r"\*\*(.*?)\*\*", r"\1", s)
    s = re.sub(r"__(.*?)__", r"\1", s)
    s = s.replace("**", "").replace("__", "")
    s = re.sub(r"^\s*Description\s*:\s*", "", s, flags=re.IGNORECASE)

    # Replace unverified delivery-time / cold-chain claims
    s = re.sub(
        r"chilled\s+at\s+\d+\s*[–\-]\s*\d+\s*°?\s*C\s+and\s+delivered\s+in\s+\d+\s*(?:min|mins|minutes)\.?",
        "prepared for online ordering.",
        s,
        flags=re.IGNORECASE,
    )
    s = re.sub(
        r"\bdelivered\s+chilled\s+in\s+\d+\s*(?:min|mins|minutes)\.?",
        "chilled and available for online ordering.",
        s,
        flags=re.IGNORECASE,
    )
    s = re.sub(
        r"\bdelivered\s+in\s+\d+\s*(?:min|mins|minutes)\.?",
        "available for online ordering.",
        s,
        flags=re.IGNORECASE,
    )

    # Strip stray leading punctuation (: ; - • *) left after cleanup
    s = re.sub(r"^[\s:;•\*]+", "", s).strip()
    if s.startswith("- "):
        s = s[2:].strip()

    # Uppercase first alphabetic character if stripping left a lowercase start
    if s and s[0].islower():
        s = s[0].upper() + s[1:]

    return " ".join(s.split())


def format_inr(value):
    """Format Decimal/number cleanly for UI prices (no trailing .00 on integers)."""
    try:
        dec = Decimal(str(value))
        if dec % 1 == 0:
            return str(int(dec))
        return str(dec.quantize(Decimal("0.01")))
    except Exception:
        return str(value)


def format_unit_label(unit_value, unit):
    """Build clean unit string such as '250 g' or '1 piece' from model attributes."""
    if not unit_value and not unit:
        return ""
    val_str = ""
    if unit_value is not None and str(unit_value).strip():
        try:
            num = Decimal(str(unit_value))
            val_str = str(int(num)) if num % 1 == 0 else str(num.normalize())
        except Exception:
            val_str = str(unit_value).strip()
    unit_str = (unit or "").strip()
    return " ".join(part for part in (val_str, unit_str) if part)


def build_global_schema(base_url):
    """Build OnlineStore + WebSite JSON-LD using verified TipsyCart business facts only."""
    return {
        "@context": "https://schema.org",
        "@graph": [
            {
                "@type": "OnlineStore",
                "@id": f"{base_url}/#organization",
                "name": BRAND_NAME,
                "url": f"{base_url}/",
                "logo": f"{base_url}/static/home/images/tipsycart-logo.png",
                "email": SUPPORT_EMAIL,
                "description": BRAND_OVERVIEW_TEXT,
                "areaServed": {
                    "@type": "City",
                    "name": PRIMARY_CITY,
                    "containedInPlace": {
                        "@type": "State",
                        "name": PRIMARY_STATE,
                        "containedInPlace": {
                            "@type": "Country",
                            "name": PRIMARY_COUNTRY,
                        },
                    },
                },
                "contactPoint": {
                    "@type": "ContactPoint",
                    "contactType": "customer support",
                    "email": SUPPORT_EMAIL,
                    "availableLanguage": ["English", "Hindi"],
                },
                "sameAs": [INSTAGRAM_URL],
            },
            {
                "@type": "WebSite",
                "@id": f"{base_url}/#website",
                "url": f"{base_url}/",
                "name": BRAND_NAME,
                "publisher": {"@id": f"{base_url}/#organization"},
                "potentialAction": {
                    "@type": "SearchAction",
                    "target": f"{base_url}/shop/?search={{search_term_string}}",
                    "query-input": "required name=search_term_string",
                },
            },
        ],
    }


def build_product_seo(product, is_variable, variants=None, colours=None, sizes=None, base_url="https://tipsycart.in"):
    """
    Generate unique attribute-based SEO title, meta description, conservative factual fallback copy,
    and accurate Product + Offer / AggregateOffer JSON-LD from verified database fields only.
    """
    variants = variants or []
    colours = colours or []
    sizes = sizes or []

    unit_label = format_unit_label(product.unit_value, product.unit)
    brand_clean = (product.brand or "").strip()
    cat_name = (product.category_ref.name if product.category_ref else product.category) or "Products"
    sub_name = (product.subcategory_ref.name if product.subcategory_ref else product.subcategory) or ""

    # Unique, natural SEO title using real product attributes
    title_parts = [product.name.strip()]
    if brand_clean and brand_clean.lower() not in product.name.lower() and brand_clean.lower() != "tipsycart":
        title_parts.append(f"by {brand_clean}")
    if unit_label and unit_label.lower() not in product.name.lower():
        title_parts.append(f"({unit_label})")
    seo_title = f"{' '.join(title_parts)} | Buy Online in {PRIMARY_CITY} | {BRAND_NAME}"

    # Effective pricing & availability (accounting for variable products and variants)
    if is_variable and variants:
        prices = [v.price for v in variants if v.price is not None]
        min_price = min(prices) if prices else product.min_price
        max_price = max(prices) if prices else product.max_price
        effective_stock = sum(max(0, v.stock) for v in variants if getattr(v, "is_in_stock", True))
        in_stock = bool(effective_stock > 0)
    else:
        min_price = product.price
        max_price = product.price
        effective_stock = max(0, product.stock)
        in_stock = bool(product.is_available and effective_stock > 0)

    price_display = (
        f"₹{format_inr(min_price)}–₹{format_inr(max_price)}"
        if min_price < max_price
        else f"₹{format_inr(min_price)}"
    )

    # Conservative factual fallback description strictly from verified DB attributes
    cleaned_raw_desc = clean_seo_copy(product.description)
    is_substantive_desc = len(cleaned_raw_desc) >= 20
    if is_substantive_desc:
        body_description = cleaned_raw_desc
    else:
        desc_bits = [f"{product.name.strip()}"]
        if brand_clean:
            desc_bits.append(f"by {brand_clean}")
        if unit_label:
            desc_bits.append(f"({unit_label})")
        cat_phrase = f"{sub_name} under {cat_name}" if sub_name and sub_name.lower() != cat_name.lower() else cat_name
        sentence = f"{' '.join(desc_bits)} in {cat_phrase}."
        option_notes = []
        if colours:
            colour_names = ", ".join(c.name for c in colours[:5] if c.name)
            if colour_names:
                option_notes.append(f"Available colour options: {colour_names}")
        if sizes:
            size_names = ", ".join(
                (s.name if hasattr(s, "name") else s.get("name", ""))
                for s in sizes[:5]
                if (s.name if hasattr(s, "name") else s.get("name", ""))
            )
            if size_names:
                option_notes.append(f"Available options: {size_names}")
        option_clause = (" " + ". ".join(option_notes) + ".") if option_notes else ""
        body_description = (
            f"{sentence}{option_clause} Available to explore and order online through {BRAND_NAME} in {PRIMARY_CITY}, {PRIMARY_STATE}."
        )

    stock_label = "In Stock" if in_stock else "Currently Out of Stock"
    if is_substantive_desc:
        trimmed_desc = trim_seo_text(cleaned_raw_desc, 110)
        seo_description = trim_seo_text(
            f"Buy {product.name.strip()} online in {PRIMARY_CITY} at {price_display} ({stock_label}). {trimmed_desc}",
            max_len=165,
        )
    else:
        seo_description = trim_seo_text(
            f"Buy {product.name.strip()}"
            f"{' by ' + brand_clean if brand_clean and brand_clean.lower() not in product.name.lower() else ''} "
            f"online in {PRIMARY_CITY} at {price_display} ({stock_label}) in {cat_name} on {BRAND_NAME}.",
            max_len=165,
        )

    # Image URL & descriptive alt
    img_url = product.get_image_url()
    full_img_url = img_url if img_url.startswith("http") else f"{base_url}{img_url}"
    canonical_product_url = f"{base_url}/product/{product.id}/"

    # BreadcrumbList JSON-LD (canonical lowercase slugs)
    breadcrumb_items = [
        {"@type": "ListItem", "position": 1, "name": "Home", "item": f"{base_url}/"},
        {"@type": "ListItem", "position": 2, "name": "Shop", "item": f"{base_url}/shop/"},
    ]
    pos = 3
    if product.category_ref and product.category_ref.slug:
        cat_slug_lower = product.category_ref.slug.lower()
        breadcrumb_items.append({
            "@type": "ListItem",
            "position": pos,
            "name": cat_name,
            "item": f"{base_url}/shop/?category={cat_slug_lower}",
        })
        pos += 1
        if product.subcategory_ref and product.subcategory_ref.slug:
            sub_slug_lower = product.subcategory_ref.slug.lower()
            breadcrumb_items.append({
                "@type": "ListItem",
                "position": pos,
                "name": sub_name or product.subcategory_ref.name,
                "item": f"{base_url}/shop/?category={cat_slug_lower}&subcategory={sub_slug_lower}",
            })
            pos += 1
    breadcrumb_items.append({
        "@type": "ListItem",
        "position": pos,
        "name": product.name.strip(),
        "item": canonical_product_url,
    })

    availability_url = "https://schema.org/InStock" if in_stock else "https://schema.org/OutOfStock"
    if is_variable and variants and min_price < max_price:
        offer_schema = {
            "@type": "AggregateOffer",
            "url": canonical_product_url,
            "priceCurrency": "INR",
            "lowPrice": f"{Decimal(str(min_price)):.2f}",
            "highPrice": f"{Decimal(str(max_price)):.2f}",
            "offerCount": len(variants),
            "availability": availability_url,
            "seller": {"@type": "Organization", "name": BRAND_NAME},
        }
    else:
        offer_schema = {
            "@type": "Offer",
            "url": canonical_product_url,
            "priceCurrency": "INR",
            "price": f"{Decimal(str(min_price)):.2f}",
            "itemCondition": "https://schema.org/NewCondition",
            "availability": availability_url,
            "seller": {"@type": "Organization", "name": BRAND_NAME},
        }

    product_schema = {
        "@type": "Product",
        "name": product.name.strip(),
        "image": [full_img_url],
        "description": body_description,
        "sku": str(product.product_number or product.id),
        "category": cat_name,
        "brand": {"@type": "Brand", "name": brand_clean or BRAND_NAME},
        "offers": offer_schema,
    }

    structured_data = {
        "@context": "https://schema.org",
        "@graph": [
            {"@type": "BreadcrumbList", "itemListElement": breadcrumb_items},
            product_schema,
        ],
    }

    return {
        "seo_title": seo_title,
        "seo_description": seo_description,
        "body_description": body_description,
        "effective_in_stock": in_stock,
        "effective_stock": effective_stock,
        "min_price": min_price,
        "max_price": max_price,
        "structured_data_json": to_json_ld(structured_data),
    }

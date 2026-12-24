import unicodedata

from django.db.models import Case, Exists, IntegerField, OuterRef, Q, Value, When

from products.models import Product, ProductColour, ProductSize, ProductVariant
from products.search_service import get_synonym_lookup

ADMIN_SEARCH_STOPWORDS = frozenset({
    "a", "an", "and", "by", "for", "in", "of", "on", "or", "the", "to", "with", "ka", "ki", "ke",
})
MAX_PG_INT32 = 2_147_483_647


def normalize_admin_search_query(raw_query: str) -> str:
    """Normalize Unicode, collapse extra whitespace, and strip outer spaces."""
    norm = unicodedata.normalize("NFKC", str(raw_query or ""))
    return " ".join(norm.strip().split())


def _extract_numeric_id_token(token: str) -> int | None:
    """Parse `#123`, `TC-PRD-123`, or plain positive 32-bit integers safely."""
    clean = (token or "").strip()
    if not clean:
        return None
    if clean.startswith("#"):
        clean = clean[1:].strip()
    upper = clean.upper()
    if upper.startswith("TC-PRD-"):
        clean = clean[7:].strip()
    if not clean.isdigit():
        return None
    val = int(clean)
    if 1 <= val <= MAX_PG_INT32:
        return val
    return None


def build_admin_term_q(term: str, *, include_secondary: bool = True) -> Q:
    """
    Build a case-insensitive Q filter matching Product fields and related
    Category/Subcategory/Variant/Colour/Size records without multi-valued JOINs.
    """
    q = (
        Q(name__icontains=term)
        | Q(product_number__icontains=term)
        | Q(barcode__icontains=term)
        | Q(brand__icontains=term)
        | Q(category__icontains=term)
        | Q(subcategory__icontains=term)
        | Q(category_ref__name__icontains=term)
        | Q(subcategory_ref__name__icontains=term)
        | Q(pack_size__icontains=term)
        | Exists(
            ProductVariant.objects.filter(product_id=OuterRef("pk")).filter(
                Q(sku__icontains=term)
                | Q(barcode__icontains=term)
                | Q(variant_name__icontains=term)
            )
        )
        | Exists(
            ProductColour.objects.filter(product_id=OuterRef("pk")).filter(
                Q(name__icontains=term) | Q(color_master__name__icontains=term)
            )
        )
        | Exists(
            ProductSize.objects.filter(product_id=OuterRef("pk"), name__icontains=term)
        )
    )
    if include_secondary:
        q |= Q(description__icontains=term) | Q(ingredients__icontains=term)
    pk_val = _extract_numeric_id_token(term)
    if pk_val is not None:
        q |= Q(pk=pk_val)
    return q


def _rank_matched_product_ids(matched_ids: list[int], cleaned_query: str, words: list[str]) -> list[int]:
    """Rank matched product IDs in Python using un-annotated columns (PostgreSQL GROUP BY safe)."""
    if len(matched_ids) <= 1:
        return list(matched_ids)

    q_lower = cleaned_query.lower()
    lower_words = [w.lower() for w in words[:8] if w]
    pk_hint = _extract_numeric_id_token(cleaned_query)

    rows = list(
        Product.objects.filter(id__in=matched_ids).values_list(
            "id",
            "name",
            "product_number",
            "barcode",
            "brand",
            "category",
            "category_ref__name",
            "subcategory",
            "subcategory_ref__name",
            "created_at",
        )
    )

    scored = []
    for (
        pid,
        name,
        sku,
        barcode,
        brand,
        cat,
        cat_ref_name,
        subcat,
        subcat_ref_name,
        created_at,
    ) in rows:
        name_l = (name or "").lower()
        sku_l = (sku or "").lower()
        barcode_l = (barcode or "").lower()
        brand_l = (brand or "").lower()
        cat_l = f"{cat or ''} {cat_ref_name or ''}".lower()
        sub_l = f"{subcat or ''} {subcat_ref_name or ''}".lower()

        if (pk_hint is not None and pid == pk_hint) or name_l == q_lower or sku_l == q_lower or barcode_l == q_lower:
            exact_tier = 0
        elif name_l.startswith(q_lower) or sku_l.startswith(q_lower):
            exact_tier = 1
        elif q_lower in name_l or q_lower in brand_l:
            exact_tier = 2
        else:
            exact_tier = 3

        score = 0
        for w in lower_words:
            if w in name_l:
                score += 4
            if w in sku_l or w in barcode_l:
                score += 4
            if w in brand_l:
                score += 3
            if w in cat_l or w in sub_l:
                score += 2

        ts = created_at.timestamp() if created_at else 0.0
        scored.append((exact_tier, -score, -ts, pid))

    scored.sort()
    return [row[3] for row in scored]


def filter_admin_products(
    queryset,
    raw_query: str,
    *,
    allow_related_fallback: bool = True,
    preserve_order: bool = True,
):
    """
    Filter a Product queryset cleanly for Admin, Inventory, Staff, and Vendor panels.

    Supports uppercase/lowercase, extra spaces, partial names, multi-word queries,
    SKU/product_number, barcode, brand, category/subcategory, variant SKU/name,
    colours, sizes, numeric IDs, and multilingual synonyms without N+1 joins or
    PostgreSQL GROUP BY conflicts.

    Returns `(filtered_queryset, use_distinct=False)`.
    """
    cleaned = normalize_admin_search_query(raw_query)
    if not cleaned:
        return queryset, False

    words = [w for w in cleaned.split() if w][:8]
    if not words:
        return queryset, False

    # Tier 1: All search words match case-insensitively (across any supported field/relation)
    and_q = Q()
    for w in words:
        and_q &= build_admin_term_q(w, include_secondary=True)

    matched_ids = list(queryset.filter(and_q).order_by().values_list("id", flat=True))

    # Tier 2: Synonym-expanded AND (e.g. pyaaz -> onion, dudh -> milk)
    if not matched_ids:
        sig_words = [
            w for w in words
            if (len(w) >= 2 or w.isdigit()) and w.lower() not in ADMIN_SEARCH_STOPWORDS
        ] or words
        syn_map = get_synonym_lookup()

        syn_and_q = Q()
        has_syn = False
        for w in sig_words[:6]:
            alts = syn_map.get(w.lower(), [])
            if alts:
                has_syn = True
                w_q = Q()
                for alt in alts:
                    w_q |= build_admin_term_q(alt, include_secondary=True)
                syn_and_q &= w_q
            else:
                syn_and_q &= build_admin_term_q(w, include_secondary=True)

        if has_syn:
            matched_ids = list(queryset.filter(syn_and_q).order_by().values_list("id", flat=True))

        # Tier 3: Related multi-word OR fallback (e.g. "Britannia Choco Bakes" -> Britannia items)
        if not matched_ids and allow_related_fallback:
            or_q = Q()
            for w in sig_words[:6]:
                alts = syn_map.get(w.lower(), [w])
                for alt in alts:
                    or_q |= build_admin_term_q(alt, include_secondary=True)
            matched_ids = list(queryset.filter(or_q).order_by().values_list("id", flat=True))

    if not matched_ids:
        return queryset.none(), False

    # Preserve unique IDs cleanly in case any upstream filter introduced duplicates
    unique_ids = list(dict.fromkeys(matched_ids))

    if not preserve_order:
        return queryset.filter(id__in=unique_ids), False

    ranked_ids = _rank_matched_product_ids(unique_ids, cleaned, words)
    whens = [When(pk=pid, then=Value(idx)) for idx, pid in enumerate(ranked_ids[:100])]
    if whens:
        score_case = Case(*whens, default=Value(1000 + len(whens)), output_field=IntegerField())
        return (
            queryset.filter(id__in=unique_ids)
            .annotate(_admin_rel_score=score_case)
            .order_by("_admin_rel_score", "-created_at"),
            False,
        )
    return queryset.filter(id__in=unique_ids), False


def search_products_queryset(queryset, raw_query: str, *, allow_related_fallback: bool = True, preserve_order: bool = True):
    """Convenience wrapper returning only the filtered Product queryset."""
    qs, _ = filter_admin_products(
        queryset,
        raw_query,
        allow_related_fallback=allow_related_fallback,
        preserve_order=preserve_order,
    )
    return qs

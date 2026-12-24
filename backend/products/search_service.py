import difflib
import re
import unicodedata

from django.core.cache import cache
from django.db.models import Case, IntegerField, Q, Value, When

from products.models import Category, ColorMaster, Product, ProductColour, SearchSynonym, Subcategory

SYNONYM_CACHE_KEY = "tipsycart_search_synonyms_v2"

DEFAULT_SYNONYM_GROUPS = [
    ("onion", ["onion", "onions", "pyaaz", "pyaz", "piaz", "kanda", "प्याज"]),
    ("potato", ["potato", "potatoes", "aloo", "aalu", "alu", "आलू"]),
    ("tomato", ["tomato", "tomatoes", "tamatar", "tamaatar", "टमाटर"]),
    ("milk", ["milk", "doodh", "dudh", "दूध"]),
    ("rice", ["rice", "chawal", "chaawal", "basmati", "चावल"]),
    ("sugar", ["sugar", "chini", "cheeni", "चीनी"]),
    ("flour", ["flour", "atta", "aata", "गेहूं आटा", "आटा"]),
    ("oil", ["oil", "cooking oil", "tel", "तेल"]),
    ("salt", ["salt", "namak", "नमक"]),
    ("butter", ["butter", "makhan", "makkhan", "मक्खन"]),
    ("lentils", ["lentils", "dal", "daal", "दाल"]),
    ("tea", ["tea", "chai", "चाई", "चाय"]),
    ("garlic", ["garlic", "lahsun", "lehsun", "लहसुन"]),
    ("ginger", ["ginger", "adrak", "अदरक"]),
    ("chilli", ["chilli", "chili", "mirch", "mirchi", "मिर्च"]),
    ("coriander", ["coriander", "dhania", "dhaniya", "धनिया"]),
]


def normalize_query_text(raw: str) -> str:
    """Normalize Unicode (NFKC for Devanagari/ASCII), strip, collapse whitespace, lowercase."""
    norm = unicodedata.normalize("NFKC", str(raw or ""))
    return " ".join(norm.strip().lower().split())


def get_synonym_lookup() -> dict[str, list[str]]:
    """
    Build normalized term -> list of equivalent search terms combining
    Admin-managed SearchSynonym records and core multilingual defaults.
    """
    cached = cache.get(SYNONYM_CACHE_KEY)
    if isinstance(cached, dict):
        return cached

    lookup: dict[str, set[str]] = {}

    def _register_group(terms: list[str]):
        cleaned = [normalize_query_text(t) for t in terms if normalize_query_text(t)]
        if len(cleaned) < 2:
            return
        for t in cleaned:
            ordered = lookup.setdefault(t, [])
            for item in cleaned:
                if item not in ordered:
                    ordered.append(item)

    for canonical, aliases in DEFAULT_SYNONYM_GROUPS:
        _register_group([canonical, *aliases])

    try:
        for row in SearchSynonym.objects.filter(is_active=True):
            _register_group(row.get_all_terms())
    except Exception:
        pass

    final_map = dict(lookup)
    cache.set(SYNONYM_CACHE_KEY, final_map, timeout=300)
    return final_map


def _word_match_q(term: str, include_secondary_fields: bool = True) -> Q:
    q = (
        Q(name__icontains=term)
        | Q(brand__icontains=term)
        | Q(product_number__icontains=term)
        | Q(barcode__icontains=term)
        | Q(category__icontains=term)
        | Q(subcategory__icontains=term)
        | Q(category_ref__name__icontains=term)
        | Q(subcategory_ref__name__icontains=term)
        | Q(variants__sku__icontains=term)
        | Q(variants__variant_name__icontains=term)
        | Q(colours__name__icontains=term)
        | Q(colours__color_master__name__icontains=term)
    )
    if include_secondary_fields:
        q |= Q(description__icontains=term) | Q(ingredients__icontains=term)
    return q


def _base_approved_queryset(category_slug: str = "", subcategory_slug: str = ""):
    qs = (
        Product.objects.filter(is_active=True, approval_status="approved")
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
            "variants",
            "variants__size",
            "colours",
            "colours__images",
        )
    )
    if category_slug and category_slug != "all":
        qs = qs.filter(Q(category_ref__slug__iexact=category_slug) | Q(category__iexact=category_slug))
    if subcategory_slug and subcategory_slug != "all":
        qs = qs.filter(Q(subcategory_ref__slug__iexact=subcategory_slug) | Q(subcategory__iexact=subcategory_slug))
    return qs


def _product_matches_any_synonym_word(product: Product, synonym_terms: list[str]) -> bool:
    """
    Verify that a Tier-2 synonym candidate matches at least one expanded term cleanly
    on word boundaries (preventing short aliases like 'alu' from matching 'aluminium' or 'value').
    """
    fields = [
        product.name,
        product.brand,
        product.category,
        product.subcategory,
        getattr(product.category_ref, "name", "") if product.category_ref_id else "",
        getattr(product.subcategory_ref, "name", "") if product.subcategory_ref_id else "",
        product.description,
        product.ingredients,
    ]
    haystack = normalize_query_text(" ".join(str(f or "") for f in fields))
    if not haystack:
        return False
    for alt in synonym_terms:
        norm_alt = normalize_query_text(alt)
        if not norm_alt:
            continue
        pattern = rf"(?<!\w){re.escape(norm_alt)}(?!\w)"
        if re.search(pattern, haystack, flags=re.UNICODE):
            return True
    return False


def execute_smart_search(
    raw_query: str,
    *,
    category_slug: str = "",
    subcategory_slug: str = "",
    sort: str = "featured",
    limit: int | None = None,
) -> dict:
    """
    Multilingual, PostgreSQL & SQLite portable catalog search with strict 3-tier priority:
      1. Exact / direct match (title prefix > name > secondary fields)
      2. Multilingual Hindi / Hinglish / Admin-synonym expansion
      3. Constrained typo tolerance (cutoff >= 0.72), never returning unrelated fallback products.
    """
    norm_query = normalize_query_text(raw_query)
    base_qs = _base_approved_queryset(category_slug=category_slug, subcategory_slug=subcategory_slug)

    if not norm_query:
        ordered = _apply_sort(base_qs, sort)
        if limit is not None:
            ordered = ordered[:limit]
        return {
            "products": list(ordered),
            "queryset": ordered,
            "match_tier": "all",
            "matched_synonym": "",
            "suggested_query": "",
            "did_you_mean": "",
            "helpful_suggestions": [],
        }

    words = [w for w in norm_query.split() if w][:5]
    exact_q = Q()
    for w in words:
        exact_q &= _word_match_q(w, include_secondary_fields=True)

    tier1_qs = base_qs.filter(exact_q).annotate(
        _exact_rank=Case(
            When(name__iexact=norm_query, then=Value(0)),
            When(name__istartswith=norm_query, then=Value(1)),
            When(name__icontains=norm_query, then=Value(2)),
            default=Value(3),
            output_field=IntegerField(),
        )
    ).distinct()

    if tier1_qs.exists():
        ordered = _apply_sort(tier1_qs, sort, prioritize_exact=True)
        products = list(ordered[:limit] if limit is not None else ordered)
        return {
            "products": products,
            "queryset": ordered,
            "match_tier": "exact",
            "matched_synonym": "",
            "suggested_query": "",
            "did_you_mean": "",
            "helpful_suggestions": [],
        }

    # Tier 2: Normalized / Hindi / Hinglish / Admin-Synonym Expansion
    syn_map = get_synonym_lookup()
    synonym_filter = Q()
    expanded_terms_used = []
    has_synonym_hit = False

    # First check full phrase synonym
    phrase_syns = syn_map.get(norm_query, [])
    if phrase_syns:
        has_synonym_hit = True
        expanded_terms_used.extend(phrase_syns)
        phrase_q = Q()
        for alt in phrase_syns:
            phrase_q |= _word_match_q(alt, include_secondary_fields=True)
        synonym_filter = phrase_q
    else:
        for w in words:
            syns = syn_map.get(w, [])
            if syns:
                has_synonym_hit = True
                expanded_terms_used.extend(syns)
                w_q = Q()
                for alt in syns:
                    w_q |= _word_match_q(alt, include_secondary_fields=True)
                synonym_filter &= w_q
            else:
                synonym_filter &= _word_match_q(w, include_secondary_fields=True)

    if has_synonym_hit:
        tier2_qs = base_qs.filter(synonym_filter).distinct()
        if tier2_qs.exists():
            ordered = _apply_sort(tier2_qs, sort)
            raw_candidates = list(ordered)
            filtered_candidates = [
                p for p in raw_candidates if _product_matches_any_synonym_word(p, expanded_terms_used)
            ]
            if filtered_candidates:
                matched_ids = [p.id for p in filtered_candidates]
                refined_qs = _apply_sort(base_qs.filter(id__in=matched_ids), sort)
                products = list(refined_qs[:limit] if limit is not None else refined_qs)
                display_label = next((t for t in expanded_terms_used if t != norm_query and t.isascii()), "")
                return {
                    "products": products,
                    "queryset": refined_qs,
                    "match_tier": "synonym",
                    "matched_synonym": display_label or norm_query,
                    "suggested_query": "",
                    "did_you_mean": "",
                    "helpful_suggestions": [],
                }

    # Tier 3: Constrained Typo Tolerance against Catalog + Synonym Vocabulary (NO unrelated fallback)
    vocab_tokens = set(syn_map.keys())
    for row in base_qs.values_list("name", "brand", "category", "subcategory")[:300]:
        for field_val in row:
            if field_val:
                for tok in normalize_query_text(field_val).split():
                    if len(tok) >= 3:
                        vocab_tokens.add(tok)
    for cname in Category.objects.filter(is_active=True, approval_status="approved").values_list("name", flat=True):
        for tok in normalize_query_text(cname).split():
            if len(tok) >= 3:
                vocab_tokens.add(tok)
    for sname in Subcategory.objects.filter(is_active=True, approval_status="approved").values_list("name", flat=True):
        for tok in normalize_query_text(sname).split():
            if len(tok) >= 3:
                vocab_tokens.add(tok)
    for col_name in ColorMaster.objects.filter(is_active=True).values_list("name", flat=True):
        for tok in normalize_query_text(col_name).split():
            if len(tok) >= 3:
                vocab_tokens.add(tok)
    for pcol in ProductColour.objects.filter(is_active=True).values_list("name", flat=True):
        for tok in normalize_query_text(pcol).split():
            if len(tok) >= 3:
                vocab_tokens.add(tok)

    corrected = []
    has_typo_fix = False
    for w in words:
        if len(w) < 3:
            corrected.append(w)
            continue
        matches = difflib.get_close_matches(w, vocab_tokens, n=1, cutoff=0.72)
        if matches and matches[0] != w:
            corrected.append(matches[0])
            has_typo_fix = True
        else:
            corrected.append(w)

    if has_typo_fix and corrected:
        typo_q = Q()
        for cw in corrected:
            alt_terms = syn_map.get(cw, [cw])
            cw_q = Q()
            for alt in alt_terms:
                cw_q |= _word_match_q(alt, include_secondary_fields=False)
            typo_q &= cw_q

        tier3_qs = base_qs.filter(typo_q).distinct()
        if tier3_qs.exists():
            ordered = _apply_sort(tier3_qs, sort)
            products = list(ordered[:limit] if limit is not None else ordered)
            suggested = " ".join(corrected)
            return {
                "products": products,
                "queryset": ordered,
                "match_tier": "typo",
                "matched_synonym": "",
                "suggested_query": suggested,
                "did_you_mean": suggested,
                "helpful_suggestions": [],
            }

    # Tier 4: Related / Partial Multi-Word Match (e.g. "Britannia Choco Bakes" -> all Britannia products)
    stopwords = {"a", "an", "and", "by", "for", "in", "of", "on", "or", "the", "to", "with", "ka", "ki", "ke"}
    sig_words = [w for w in words if len(w) >= 2 and w not in stopwords] or words
    if len(sig_words) >= 2 or (len(sig_words) == 1 and len(sig_words[0]) >= 3):
        related_q = Q()
        for w in sig_words:
            related_q |= _word_match_q(w, include_secondary_fields=True)
            for alt in syn_map.get(w, []):
                if alt != w:
                    related_q |= _word_match_q(alt, include_secondary_fields=True)

        candidate_ids = list(base_qs.filter(related_q).values_list("id", flat=True).distinct())
        if candidate_ids:
            score_expr = Value(0, output_field=IntegerField())
            for w in sig_words:
                direct_w_q = (
                    Q(name__icontains=w)
                    | Q(brand__icontains=w)
                    | Q(category__icontains=w)
                    | Q(subcategory__icontains=w)
                )
                secondary_w_q = (
                    Q(description__icontains=w)
                    | Q(ingredients__icontains=w)
                    | Q(product_number__icontains=w)
                    | Q(barcode__icontains=w)
                )
                score_expr = score_expr + Case(
                    When(Q(brand__icontains=w) | Q(name__icontains=w), then=Value(3)),
                    When(direct_w_q, then=Value(2)),
                    When(secondary_w_q, then=Value(1)),
                    default=Value(0),
                    output_field=IntegerField(),
                )

            tier4_qs = base_qs.filter(id__in=candidate_ids).annotate(_rel_score=score_expr)
            if sort in ("featured", "relevance", ""):
                ordered = tier4_qs.order_by("-_rel_score", "-is_featured", "-created_at")
            else:
                ordered = _apply_sort(tier4_qs, sort)
            products = list(ordered[:limit] if limit is not None else ordered)
            return {
                "products": products,
                "queryset": ordered,
                "match_tier": "related",
                "matched_synonym": "",
                "suggested_query": "",
                "did_you_mean": "",
                "helpful_suggestions": [],
            }

    # No unrelated fallback results — instead provide helpful clickable query/category hints
    popular_terms = list(
        Product.objects.filter(is_active=True, approval_status="approved")
        .order_by("-is_featured", "-created_at")
        .values_list("name", flat=True)[:5]
    )
    return {
        "products": [],
        "queryset": base_qs.none(),
        "match_tier": "none",
        "matched_synonym": "",
        "suggested_query": "",
        "did_you_mean": "",
        "helpful_suggestions": popular_terms,
    }


def _apply_sort(qs, sort: str, prioritize_exact: bool = False):
    prefix = ("_exact_rank",) if prioritize_exact else ()
    if sort == "price-low":
        return qs.order_by(*prefix, "price")
    if sort == "price-high":
        return qs.order_by(*prefix, "-price")
    if sort == "newest":
        return qs.order_by(*prefix, "-created_at")
    if sort == "discount":
        return qs.order_by(*prefix, "-discount_value")
    return qs.order_by(*prefix, "-is_featured", "-created_at")

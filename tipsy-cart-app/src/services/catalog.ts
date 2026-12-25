import { API_BASE_URL, apiClient } from './api';

export type Subcategory = {
  id: number;
  name: string;
  slug: string;
  description: string;
  image_url: string;
  display_order: number;
};

export type Category = {
  id: number;
  name: string;
  slug: string;
  description: string;
  image_url: string;
  display_order: number;
  subcategories: Subcategory[];
};

export type ProductColour = {
  id: number;
  name: string;
  color_code: string;
  image_url: string;
};

export type ProductSize = {
  id: number;
  name: string;
};

export type ProductVariant = {
  id: number;
  colour_id: number | null;
  size_id: number | null;
  colour_name: string;
  size_name: string;
  variant_name: string;
  unit: string;
  unit_value: string;
  title: string;
  sku: string;
  price: number;
  original_price: number;
  discount_percentage: number;
  savings_amount: number;
  stock: number;
  is_available: boolean;
  image_url: string;
  images: string[];
};

export type ProductFoodInfo = {
  has_data: boolean;
  is_food_item: boolean;
  dietary_preference: string;
  dietary_label: string;
  ingredients: string;
  allergen_info: string;
  storage_instructions: string;
  manufacture_date: string;
  best_before_info: string;
  manufacturer_packer_details: string;
  fssai_license_number: string;
};

export type CatalogProduct = {
  id: number;
  product_number: string;
  barcode: string;
  product_type: string;
  is_variable: boolean;
  name: string;
  description: string;
  category: string;
  subcategory: string;
  category_id: number | null;
  category_slug: string;
  subcategory_id: number | null;
  subcategory_slug: string;
  brand: string;
  image_url: string;
  gallery_images: string[];
  unit_type: string;
  unit: string;
  unit_value: string;
  pack_size: string;
  pieces_count: number | null;
  unit_selector_label: string;
  price: number;
  original_price: number;
  min_price: number;
  max_price: number;
  price_range_display: string;
  discount_enabled: boolean;
  discount_type: string;
  discount_value: number;
  discount_percentage: number;
  savings_amount: number;
  is_featured: boolean;
  is_available: boolean;
  stock: number;
  food_info: ProductFoodInfo | null;
  colours: ProductColour[];
  sizes: ProductSize[];
  variants: ProductVariant[];
};

export type SearchResponse = {
  results: CatalogProduct[];
  query: string;
  did_you_mean: string;
  match_tier: string;
  helpful_suggestions: string[];
  total: number;
};

export type SearchSuggestionProduct = {
  id: number;
  name: string;
  brand: string;
  pack_size: string;
  category: string;
  price: string;
  image_url: string;
  url: string;
};

export type SearchSuggestionColour = {
  id: number;
  name: string;
  color_code: string;
  product_name: string;
  product_id: number;
  image_url: string;
  url: string;
};

export type SearchSuggestionCategory = {
  name: string;
  type: string;
  url: string;
};

export type SearchSuggestionsResponse = {
  products: SearchSuggestionProduct[];
  colours: SearchSuggestionColour[];
  categories: SearchSuggestionCategory[];
  did_you_mean: string;
  matched_synonym?: string;
  match_tier?: string;
  helpful_suggestions?: string[];
};

const CLOUDINARY_UPLOAD_RE =
  /^(https:\/\/res\.cloudinary\.com\/[^/]+\/image\/upload\/)(.*)$/i;

function applyCloudinaryOptimization(url: string, width?: number): string {
  const match = CLOUDINARY_UPLOAD_RE.exec(url);
  if (!match) {
    return url;
  }
  const [, prefix, rest] = match;
  const targetTransform = width
    ? `f_auto,q_auto,c_limit,w_${Math.max(80, Math.round(width))}`
    : 'f_auto,q_auto';

  if (rest.startsWith('f_auto,q_auto/')) {
    return width ? `${prefix}${targetTransform}/${rest.slice('f_auto,q_auto/'.length)}` : url;
  }
  const firstSlash = rest.indexOf('/');
  const firstSeg = firstSlash >= 0 ? rest.slice(0, firstSlash) : '';
  const hasExplicitTransform =
    firstSeg.length > 0 &&
    !/^v\d+$/i.test(firstSeg) &&
    /(?:^|,)(?:w_|h_|c_|f_|q_|ar_|g_|e_)/.test(firstSeg);
  if (hasExplicitTransform) {
    return url;
  }
  return `${prefix}${targetTransform}/${rest}`;
}

export function resolveMediaUrl(rawUrl?: string | null, width?: number): string {
  const value = String(rawUrl ?? '').trim();
  if (!value) {
    return '';
  }
  if (/^https:\/\//i.test(value)) {
    return applyCloudinaryOptimization(value, width);
  }
  if (/^http:\/\/((www\.)?tipsycart\.in|res\.cloudinary\.com)(\/|$)/i.test(value)) {
    return applyCloudinaryOptimization(value.replace(/^http:\/\//i, 'https://'), width);
  }
  if (/^http:\/\//i.test(value)) {
    return value;
  }
  const path = value.startsWith('/') ? value : `/${value}`;
  return `${API_BASE_URL}${path}`;
}

export function optimizeThumbnailUrl(rawUrl?: string | null, width = 360): string {
  return resolveMediaUrl(rawUrl, width);
}

export function formatINR(amount: number): string {
  return `₹${Number(amount || 0).toLocaleString('en-IN', {
    maximumFractionDigits: 2,
  })}`;
}

function toSafeNumber(value: unknown, fallback = 0): number {
  const parsed = Number(value);
  return Number.isFinite(parsed) ? parsed : fallback;
}

export function normalizeCategory(raw: any): Category | null {
  const id = Number(raw?.id);
  if (!Number.isInteger(id) || id <= 0 || typeof raw?.name !== 'string') {
    return null;
  }

  const rawSubs = Array.isArray(raw?.subcategories) ? raw.subcategories : [];
  const subcategories: Subcategory[] = rawSubs
    .filter((sub: any) => Number.isInteger(Number(sub?.id)) && typeof sub?.name === 'string')
    .map((sub: any) => ({
      id: Number(sub.id),
      name: String(sub.name),
      slug: String(sub.slug ?? ''),
      description: String(sub.description ?? ''),
      image_url: resolveMediaUrl(sub.image_url),
      display_order: toSafeNumber(sub.display_order, 0),
    }));

  return {
    id,
    name: raw.name,
    slug: String(raw.slug ?? ''),
    description: String(raw.description ?? ''),
    image_url: resolveMediaUrl(raw.image_url),
    display_order: toSafeNumber(raw.display_order, 0),
    subcategories,
  };
}

export function normalizeVariant(raw: any): ProductVariant | null {
  const id = Number(raw?.id);
  const price = toSafeNumber(raw?.price, NaN);
  if (!Number.isInteger(id) || id <= 0 || !Number.isFinite(price) || price < 0) {
    return null;
  }

  const rawImages = Array.isArray(raw?.images) ? raw.images : [];
  const images = rawImages
    .map((url: unknown) => resolveMediaUrl(typeof url === 'string' ? url : ''))
    .filter(Boolean);

  return {
    id,
    colour_id: raw?.colour_id != null ? Number(raw.colour_id) : null,
    size_id: raw?.size_id != null ? Number(raw.size_id) : null,
    colour_name: String(raw?.colour_name ?? ''),
    size_name: String(raw?.size_name ?? ''),
    variant_name: String(raw?.variant_name ?? ''),
    unit: String(raw?.unit ?? ''),
    unit_value: String(raw?.unit_value ?? ''),
    title: String(raw?.title ?? raw?.variant_name ?? 'Standard'),
    sku: String(raw?.sku ?? ''),
    price,
    original_price: Math.max(price, toSafeNumber(raw?.original_price, price)),
    discount_percentage: Math.max(0, Math.round(toSafeNumber(raw?.discount_percentage, 0))),
    savings_amount: Math.max(0, toSafeNumber(raw?.savings_amount, 0)),
    stock: Math.max(0, Math.floor(toSafeNumber(raw?.stock, 0))),
    is_available: Boolean(raw?.is_available),
    image_url: resolveMediaUrl(raw?.image_url),
    images,
  };
}

function isPlainRecord(value: unknown): value is Record<string, unknown> {
  return typeof value === 'object' && value !== null && !Array.isArray(value);
}

export function normalizeProductFoodInfo(raw: unknown): ProductFoodInfo | null {
  if (!isPlainRecord(raw) || !raw.has_data) {
    return null;
  }
  return {
    has_data: true,
    is_food_item: Boolean(raw.is_food_item),
    dietary_preference: String(raw.dietary_preference ?? ''),
    dietary_label: String(raw.dietary_label ?? ''),
    ingredients: String(raw.ingredients ?? ''),
    allergen_info: String(raw.allergen_info ?? ''),
    storage_instructions: String(raw.storage_instructions ?? ''),
    manufacture_date: String(raw.manufacture_date ?? ''),
    best_before_info: String(raw.best_before_info ?? ''),
    manufacturer_packer_details: String(raw.manufacturer_packer_details ?? ''),
    fssai_license_number: String(raw.fssai_license_number ?? ''),
  };
}

export type CatalogProductAdapterInput = Partial<CatalogProduct> &
  Pick<CatalogProduct, 'id' | 'name' | 'price'>;

export function createCatalogProductAdapter(
  fields: CatalogProductAdapterInput
): CatalogProduct {
  const price = toSafeNumber(fields.price, 0);
  const original_price = Math.max(
    price,
    toSafeNumber(fields.original_price, price)
  );
  const stock = Math.max(0, Math.floor(toSafeNumber(fields.stock, 0)));

  return {
    id: fields.id,
    product_number: fields.product_number ?? '',
    barcode: fields.barcode ?? '',
    product_type:
      fields.product_type ?? (fields.is_variable ? 'variable' : 'simple'),
    is_variable: Boolean(fields.is_variable),
    name: fields.name,
    description: fields.description ?? '',
    category: fields.category ?? '',
    subcategory: fields.subcategory ?? '',
    category_id: fields.category_id ?? null,
    category_slug: fields.category_slug ?? '',
    subcategory_id: fields.subcategory_id ?? null,
    subcategory_slug: fields.subcategory_slug ?? '',
    brand: fields.brand ?? '',
    image_url: fields.image_url ?? '',
    gallery_images: fields.gallery_images ?? [],
    unit_type: fields.unit_type ?? 'none',
    unit: fields.unit ?? '',
    unit_value: fields.unit_value ?? '',
    pack_size: fields.pack_size ?? '',
    pieces_count: fields.pieces_count ?? null,
    unit_selector_label: fields.unit_selector_label ?? 'Select Option',
    price,
    original_price,
    min_price: toSafeNumber(fields.min_price, price),
    max_price: toSafeNumber(fields.max_price, price),
    price_range_display: fields.price_range_display ?? formatINR(price),
    discount_enabled: fields.discount_enabled ?? original_price > price,
    discount_type: fields.discount_type ?? 'percentage',
    discount_value: toSafeNumber(fields.discount_value, 0),
    discount_percentage: Math.max(
      0,
      Math.round(toSafeNumber(fields.discount_percentage, 0))
    ),
    savings_amount: Math.max(
      0,
      toSafeNumber(fields.savings_amount, Math.max(0, original_price - price))
    ),
    is_featured: Boolean(fields.is_featured),
    is_available: fields.is_available ?? stock > 0,
    stock,
    food_info: normalizeProductFoodInfo(fields.food_info),
    colours: fields.colours ?? [],
    sizes: fields.sizes ?? [],
    variants: fields.variants ?? [],
  };
}

export function normalizeCatalogProduct(raw: any): CatalogProduct | null {
  const id = Number(raw?.id);
  const price = toSafeNumber(raw?.price, NaN);
  if (
    !Number.isInteger(id) ||
    id <= 0 ||
    typeof raw?.name !== 'string' ||
    !Number.isFinite(price) ||
    price < 0
  ) {
    return null;
  }

  const rawGallery = Array.isArray(raw?.gallery_images) ? raw.gallery_images : [];
  const gallery_images = rawGallery
    .map((url: unknown) => resolveMediaUrl(typeof url === 'string' ? url : ''))
    .filter(Boolean);

  const rawColours = Array.isArray(raw?.colours) ? raw.colours : [];
  const colours: ProductColour[] = rawColours
    .filter((c: any) => Number.isInteger(Number(c?.id)) && typeof c?.name === 'string')
    .map((c: any) => ({
      id: Number(c.id),
      name: String(c.name),
      color_code: String(c.color_code || '#000000'),
      image_url: resolveMediaUrl(c.image_url),
    }));

  const rawSizes = Array.isArray(raw?.sizes) ? raw.sizes : [];
  const sizes: ProductSize[] = rawSizes
    .filter((s: any) => Number.isInteger(Number(s?.id)) && typeof s?.name === 'string')
    .map((s: any) => ({
      id: Number(s.id),
      name: String(s.name),
    }));

  const rawVariants = Array.isArray(raw?.variants) ? raw.variants : [];
  const variants = rawVariants
    .map(normalizeVariant)
    .filter((v: ProductVariant | null): v is ProductVariant => v !== null);

  const stock = Math.max(0, Math.floor(toSafeNumber(raw?.stock, 0)));
  const original_price = Math.max(price, toSafeNumber(raw?.original_price, price));
  const food_info = normalizeProductFoodInfo(raw?.food_info);

  return {
    id,
    product_number: String(raw?.product_number ?? ''),
    barcode: String(raw?.barcode ?? ''),
    product_type: String(raw?.product_type ?? 'simple'),
    is_variable: Boolean(raw?.is_variable),
    name: raw.name,
    description: String(raw?.description ?? ''),
    category: String(raw?.category ?? ''),
    subcategory: String(raw?.subcategory ?? ''),
    category_id: raw?.category_id != null ? Number(raw.category_id) : null,
    category_slug: String(raw?.category_slug ?? ''),
    subcategory_id: raw?.subcategory_id != null ? Number(raw.subcategory_id) : null,
    subcategory_slug: String(raw?.subcategory_slug ?? ''),
    brand: String(raw?.brand ?? ''),
    image_url: resolveMediaUrl(raw?.image_url),
    gallery_images,
    unit_type: String(raw?.unit_type ?? 'none'),
    unit: String(raw?.unit ?? ''),
    unit_value: String(raw?.unit_value ?? ''),
    pack_size: String(raw?.pack_size ?? ''),
    pieces_count:
      raw?.pieces_count != null && Number.isFinite(Number(raw.pieces_count))
        ? Number(raw.pieces_count)
        : null,
    unit_selector_label: String(raw?.unit_selector_label ?? 'Select Option'),
    price,
    original_price,
    min_price: toSafeNumber(raw?.min_price, price),
    max_price: toSafeNumber(raw?.max_price, price),
    price_range_display: String(raw?.price_range_display ?? formatINR(price)),
    discount_enabled: Boolean(raw?.discount_enabled),
    discount_type: String(raw?.discount_type ?? ''),
    discount_value: toSafeNumber(raw?.discount_value, 0),
    discount_percentage: Math.max(0, Math.round(toSafeNumber(raw?.discount_percentage, 0))),
    savings_amount: Math.max(0, toSafeNumber(raw?.savings_amount, 0)),
    is_featured: Boolean(raw?.is_featured),
    is_available:
      typeof raw?.is_available === 'boolean' ? raw.is_available : stock > 0,
    stock,
    food_info,
    colours,
    sizes,
    variants,
  };
}

export function normalizeCatalogLabel(value: string): string {
  return value
    .trim()
    .toLowerCase()
    .replace(/['’`]/g, '')
    .replace(/\s+/g, ' ');
}

export async function fetchCategories(): Promise<Category[]> {
  const response = await apiClient.get<{ categories?: unknown[] }>(
    '/orders/api/categories/'
  );
  const rawList = Array.isArray(response.data?.categories)
    ? response.data.categories
    : [];
  return rawList
    .map(normalizeCategory)
    .filter((c): c is Category => c !== null);
}

export async function fetchProducts(): Promise<CatalogProduct[]> {
  const response = await apiClient.get<{ products?: unknown[] }>(
    '/orders/api/products/',
    { timeout: 30000 }
  );
  const rawList = Array.isArray(response.data?.products)
    ? response.data.products
    : [];
  return rawList
    .map(normalizeCatalogProduct)
    .filter(
      (p): p is CatalogProduct =>
        p !== null &&
        Boolean(p.category_id || p.category_slug.trim() || p.category.trim())
    );
}

export async function searchProducts(
  query: string,
  categorySlug = ''
): Promise<SearchResponse> {
  const params: Record<string, string> = { q: query.trim() };
  if (categorySlug.trim()) {
    params.category = categorySlug.trim().toLowerCase();
  }

  const response = await apiClient.get<{
    results?: unknown[];
    query?: string;
    did_you_mean?: string;
    match_tier?: string;
    helpful_suggestions?: string[];
    total?: number;
  }>('/orders/api/search/', { params });

  const rawResults = Array.isArray(response.data?.results)
    ? response.data.results
    : [];
  const results = rawResults
    .map(normalizeCatalogProduct)
    .filter((p): p is CatalogProduct => p !== null);

  return {
    results,
    query: String(response.data?.query ?? query),
    did_you_mean: String(response.data?.did_you_mean ?? ''),
    match_tier: String(response.data?.match_tier ?? ''),
    helpful_suggestions: Array.isArray(response.data?.helpful_suggestions)
      ? response.data.helpful_suggestions.map(String)
      : [],
    total: toSafeNumber(response.data?.total, results.length),
  };
}

export async function fetchSearchSuggestions(
  query: string
): Promise<SearchSuggestionsResponse> {
  const response = await apiClient.get<SearchSuggestionsResponse>(
    '/api/search/suggestions/',
    { params: { q: query.trim() } }
  );

  const data = response.data || {};
  return {
    products: Array.isArray(data.products)
      ? data.products.map((p) => ({
          ...p,
          image_url: resolveMediaUrl(p.image_url),
        }))
      : [],
    colours: Array.isArray(data.colours)
      ? data.colours.map((c) => ({
          ...c,
          image_url: resolveMediaUrl(c.image_url),
        }))
      : [],
    categories: Array.isArray(data.categories) ? data.categories : [],
    did_you_mean: String(data.did_you_mean ?? ''),
    matched_synonym: data.matched_synonym ? String(data.matched_synonym) : undefined,
    match_tier: data.match_tier ? String(data.match_tier) : undefined,
    helpful_suggestions: Array.isArray(data.helpful_suggestions)
      ? data.helpful_suggestions.map(String)
      : [],
  };
}

export function findMatchingVariant(
  product: CatalogProduct,
  colourId: number | null,
  sizeId: number | null
): ProductVariant | null {
  if (!product.is_variable || product.variants.length === 0) {
    return null;
  }

  const exact = product.variants.find((v) => {
    const colourMatch = colourId === null || v.colour_id === colourId;
    const sizeMatch = sizeId === null || v.size_id === sizeId;
    return colourMatch && sizeMatch;
  });
  if (exact) {
    return exact;
  }

  if (colourId !== null) {
    const byColour = product.variants.find((v) => v.colour_id === colourId);
    if (byColour) {
      return byColour;
    }
  }

  if (sizeId !== null) {
    const bySize = product.variants.find((v) => v.size_id === sizeId);
    if (bySize) {
      return bySize;
    }
  }

  return (
    product.variants.find((v) => v.is_available && v.stock > 0) ??
    product.variants[0] ??
    null
  );
}

export function getProductGalleryImages(
  product: CatalogProduct,
  selectedVariant?: ProductVariant | null
): string[] {
  const candidates: string[] = [];

  if (selectedVariant?.image_url) {
    candidates.push(selectedVariant.image_url);
  }
  if (selectedVariant?.images?.length) {
    candidates.push(...selectedVariant.images);
  }
  if (product.image_url) {
    candidates.push(product.image_url);
  }
  if (product.gallery_images?.length) {
    candidates.push(...product.gallery_images);
  }
  for (const c of product.colours ?? []) {
    if (c.image_url) {
      candidates.push(c.image_url);
    }
  }
  if (!selectedVariant) {
    for (const v of product.variants ?? []) {
      if (v.image_url) {
        candidates.push(v.image_url);
      }
      if (v.images?.length) {
        candidates.push(...v.images);
      }
    }
  }

  const unique: string[] = [];
  const seen = new Set<string>();
  for (const raw of candidates) {
    const resolved = resolveMediaUrl(raw);
    if (resolved && !seen.has(resolved)) {
      seen.add(resolved);
      unique.push(resolved);
    }
  }
  return unique;
}

const SIMILAR_CACHE_TTL_MS = 2 * 60 * 1000;
const similarProductsCache = new Map<
  number,
  { items: CatalogProduct[]; fetchedAt: number }
>();
const similarProductsInFlight = new Map<number, Promise<CatalogProduct[]>>();
const catalogProductMemoryCache = new Map<number, CatalogProduct>();

export function rememberCatalogProducts(items: CatalogProduct[]): void {
  for (const item of items) {
    if (item && Number.isInteger(item.id) && item.id > 0) {
      catalogProductMemoryCache.set(item.id, item);
    }
  }
}

export function getRememberedCatalogProduct(
  productId: number
): CatalogProduct | null {
  return catalogProductMemoryCache.get(productId) ?? null;
}

export function getCachedSimilarProducts(
  productId: number
): CatalogProduct[] | null {
  const entry = similarProductsCache.get(productId);
  if (!entry) {
    return null;
  }
  if (Date.now() - entry.fetchedAt > SIMILAR_CACHE_TTL_MS) {
    return null;
  }
  return entry.items;
}

export async function fetchSimilarProducts(
  productId: number,
  options?: { force?: boolean; limit?: number }
): Promise<CatalogProduct[]> {
  if (!Number.isInteger(productId) || productId <= 0) {
    return [];
  }

  const force = Boolean(options?.force);
  const limit = Math.max(1, Math.min(20, Number(options?.limit ?? 8) || 8));

  if (!force) {
    const cached = getCachedSimilarProducts(productId);
    if (cached !== null) {
      return cached;
    }
    const pending = similarProductsInFlight.get(productId);
    if (pending) {
      return pending;
    }
  }

  const req = apiClient
    .get<{
      success?: boolean;
      product_id?: number;
      total?: number;
      products?: unknown[];
    }>(`/orders/api/products/${productId}/similar/`, {
      params: { limit },
      timeout: 12000,
    })
    .then((response) => {
      const rawList = Array.isArray(response.data?.products)
        ? response.data.products
        : [];
      const normalized = rawList
        .map(normalizeCatalogProduct)
        .filter((p): p is CatalogProduct => p !== null && p.id !== productId);
      rememberCatalogProducts(normalized);
      similarProductsCache.set(productId, {
        items: normalized,
        fetchedAt: Date.now(),
      });
      return normalized;
    })
    .finally(() => {
      if (similarProductsInFlight.get(productId) === req) {
        similarProductsInFlight.delete(productId);
      }
    });

  similarProductsInFlight.set(productId, req);
  return req;
}

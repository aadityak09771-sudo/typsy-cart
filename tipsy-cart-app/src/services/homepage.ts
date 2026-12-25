import { apiClient } from './api';
import {
  CatalogProduct,
  createCatalogProductAdapter,
  formatINR,
  normalizeProductFoodInfo,
  ProductFoodInfo,
  resolveMediaUrl,
} from './catalog';

export type HeroBannerData = {
  id: number;
  badge_text: string;
  title: string;
  title_before: string;
  title_highlight: string;
  title_after: string;
  subtitle: string;
  button_text: string;
  button_link: string;
  image_url: string;
};

export type HeroPromoCardData = {
  id: number;
  title: string;
  short_description: string;
  badge_text: string;
  badge_tone: 'green' | 'pink' | 'blue' | 'orange' | 'amber' | string;
  theme: 'mint' | 'pink' | 'blue' | 'amber' | string;
  cta_text: string;
  target_url: string;
  image_url: string;
  mobile_image_url: string;
};

export type HeroFeatureItemData = {
  id: number;
  title: string;
  subtitle: string;
  icon_key: 'truck' | 'bolt' | 'badge' | 'tag' | 'shield' | 'star' | string;
  image_url: string;
  target_url: string;
};

export type DayWiseOfferData = {
  id: number;
  day_of_week: number;
  short_day: string;
  theme_key: 'mon' | 'tue' | 'wed' | 'thu' | 'fri' | 'sat' | 'sun' | string;
  title: string;
  subtitle: string;
  badge_text: string;
  image_url: string;
  target_url: string;
  is_today: boolean;
};

export type PromoBannerCardData = {
  id: number;
  badge_text: string;
  title: string;
  subtitle: string;
  button_text: string;
  target_url: string;
  image_url: string;
  theme: 'lavender' | 'amber' | 'mint' | 'sky' | string;
};

export type StoreSettingData = {
  store_name: string;
  tagline: string;
  contact_email: string;
  contact_phone: string;
  store_address: string;
  instagram_url: string;
  facebook_url: string;
  delivery_fee: string;
  free_delivery_threshold: string;
  is_store_open: boolean;
  operating_hours: string;
  announcement_text: string;
  deals_title: string;
  deals_timer_mode: 'daily_midnight' | 'fixed_datetime' | string;
  deals_end_datetime: string | null;
  is_deals_expired: boolean;
};

export type FirstOrderOfferData = {
  code: string;
  discount_amount: string;
  discount_type: string;
  min_order_amount: string;
  first_order_only: boolean;
};

export type HomepageDealProduct = {
  id: number;
  name: string;
  brand: string;
  category: string;
  category_slug: string;
  subcategory: string;
  subcategory_slug: string;
  price: string;
  price_raw: string;
  min_price: string;
  max_price: string;
  has_price_range: boolean;
  original_price: string;
  original_price_raw: string;
  has_discount: boolean;
  discount_percentage: number;
  unit: string;
  pack_size: string;
  pieces_count: number | null;
  is_variable: boolean;
  selected_variant_id: number | '' | null;
  selected_variant_title: string;
  colours: {
    id: number;
    name: string;
    color_code: string;
    image_url: string;
  }[];
  extra_colours_count: number;
  in_stock: boolean;
  image_url: string;
  gallery_images: string[];
  barcode?: string;
  food_info?: ProductFoodInfo | null;
  detail_url: string;
};

export type TopCategoryTabData = {
  id: number;
  name: string;
  slug: string;
  image_url: string;
  products: HomepageDealProduct[];
};

export type TodaysDealsData = {
  title: string;
  timer_mode: 'daily_midnight' | 'fixed_datetime' | string;
  end_datetime: string | null;
  is_expired: boolean;
  items: HomepageDealProduct[];
};

export type MobileWelcomeCardData = {
  visible: boolean;
  badge_text: string;
  title: string;
  subtitle: string;
  cta_text: string;
  cta_link: string;
  image_url: string;
  bg_color: string;
  accent_color: string;
};

export type MobileSectionsConfig = {
  order: string[];
  visibility: Record<string, boolean>;
};

export type HomepagePayload = {
  hero_banner: {
    desktop: HeroBannerData | null;
    mobile: HeroBannerData | null;
  };
  hero_promo_cards: {
    desktop: HeroPromoCardData[];
    mobile: HeroPromoCardData[];
  };
  hero_feature_items: {
    desktop: HeroFeatureItemData[];
    mobile: HeroFeatureItemData[];
  };
  daywise_offers: DayWiseOfferData[];
  promo_banner_cards: PromoBannerCardData[];
  store_setting: StoreSettingData | null;
  mobile_welcome_card: MobileWelcomeCardData;
  mobile_sections: MobileSectionsConfig;
  first_order_offer: FirstOrderOfferData | null;
  todays_deals: TodaysDealsData;
  top_categories_tabs: TopCategoryTabData[];
};

type HomepageApiResponse = {
  hero_banner?: {
    desktop?: unknown;
    mobile?: unknown;
  } | null;
  hero_promo_cards?: {
    desktop?: unknown[];
    mobile?: unknown[];
  } | null;
  hero_feature_items?: {
    desktop?: unknown[];
    mobile?: unknown[];
  } | null;
  daywise_offers?: unknown[];
  promo_banner_cards?: unknown[];
  store_setting?: Record<string, unknown> | null;
  mobile_welcome_card?: Record<string, unknown> | null;
  mobile_sections?: {
    order?: unknown[];
    visibility?: Record<string, unknown>;
  } | null;
  first_order_offer?: Record<string, unknown> | null;
  todays_deals?: {
    title?: unknown;
    timer_mode?: unknown;
    end_datetime?: unknown;
    is_expired?: unknown;
    items?: unknown[];
  } | null;
  top_categories_tabs?: unknown[];
};

function isRecord(value: unknown): value is Record<string, unknown> {
  return typeof value === 'object' && value !== null && !Array.isArray(value);
}

function asMediaString(value: unknown): string {
  return typeof value === 'string' ? value : '';
}

function normalizeBanner(raw: unknown): HeroBannerData | null {
  if (!isRecord(raw)) {
    return null;
  }
  return {
    id: Number(raw.id) || 0,
    badge_text: String(raw.badge_text ?? ''),
    title: String(raw.title ?? ''),
    title_before: String(raw.title_before ?? raw.title ?? ''),
    title_highlight: String(raw.title_highlight ?? ''),
    title_after: String(raw.title_after ?? ''),
    subtitle: String(raw.subtitle ?? ''),
    button_text: String(raw.button_text ?? ''),
    button_link: String(raw.button_link ?? ''),
    image_url: resolveMediaUrl(asMediaString(raw.image_url)),
  };
}

function normalizePromoCard(raw: unknown): HeroPromoCardData | null {
  if (!isRecord(raw) || typeof raw.title !== 'string') {
    return null;
  }
  return {
    id: Number(raw.id) || 0,
    title: raw.title,
    short_description: String(raw.short_description ?? ''),
    badge_text: String(raw.badge_text ?? ''),
    badge_tone: String(raw.badge_tone ?? 'pink'),
    theme: String(raw.theme ?? 'pink'),
    cta_text: String(raw.cta_text ?? '→'),
    target_url: String(raw.target_url ?? '/shop/'),
    image_url: resolveMediaUrl(asMediaString(raw.image_url)),
    mobile_image_url: resolveMediaUrl(
      asMediaString(raw.mobile_image_url) || asMediaString(raw.image_url)
    ),
  };
}

function normalizeFeatureItem(raw: unknown): HeroFeatureItemData | null {
  if (!isRecord(raw) || typeof raw.title !== 'string') {
    return null;
  }
  return {
    id: Number(raw.id) || 0,
    title: raw.title,
    subtitle: String(raw.subtitle ?? ''),
    icon_key: String(raw.icon_key ?? 'truck'),
    image_url: resolveMediaUrl(asMediaString(raw.image_url)),
    target_url: String(raw.target_url ?? ''),
  };
}

function normalizeDayWiseOffer(raw: unknown): DayWiseOfferData | null {
  if (!isRecord(raw) || typeof raw.title !== 'string') {
    return null;
  }
  return {
    id: Number(raw.id) || 0,
    day_of_week: Number(raw.day_of_week ?? 0),
    short_day: String(raw.short_day ?? ''),
    theme_key: String(raw.theme_key ?? 'mon'),
    title: raw.title,
    subtitle: String(raw.subtitle ?? ''),
    badge_text: String(raw.badge_text ?? ''),
    image_url: resolveMediaUrl(asMediaString(raw.image_url)),
    target_url: String(raw.target_url ?? '/shop/?sort=discount'),
    is_today: Boolean(raw.is_today),
  };
}

function normalizePromoBannerCard(raw: unknown): PromoBannerCardData | null {
  if (!isRecord(raw) || typeof raw.title !== 'string') {
    return null;
  }
  return {
    id: Number(raw.id) || 0,
    badge_text: String(raw.badge_text ?? ''),
    title: raw.title,
    subtitle: String(raw.subtitle ?? ''),
    button_text: String(raw.button_text ?? 'Shop Now →'),
    target_url: String(raw.target_url ?? '/shop/'),
    image_url: resolveMediaUrl(asMediaString(raw.image_url)),
    theme: String(raw.theme ?? 'lavender'),
  };
}

function normalizeDealProduct(raw: unknown): HomepageDealProduct | null {
  if (!isRecord(raw)) {
    return null;
  }
  const id = Number(raw.id);
  if (!Number.isInteger(id) || id <= 0 || typeof raw.name !== 'string') {
    return null;
  }
  const gallery = Array.isArray(raw.gallery_images)
    ? raw.gallery_images
        .map((u: unknown) => resolveMediaUrl(String(u ?? '')))
        .filter((url: string): url is string => Boolean(url))
    : [];

  const colours = Array.isArray(raw.colours)
    ? raw.colours
        .filter((c: unknown): c is Record<string, unknown> => isRecord(c) && typeof c.name === 'string')
        .map((c) => ({
          id: Number(c.id) || 0,
          name: String(c.name ?? ''),
          color_code: String(c.color_code ?? '#000000'),
          image_url: resolveMediaUrl(asMediaString(c.image_url)),
        }))
    : [];

  return {
    id,
    name: raw.name,
    brand: String(raw.brand ?? ''),
    category: String(raw.category ?? ''),
    category_slug: String(raw.category_slug ?? ''),
    subcategory: String(raw.subcategory ?? ''),
    subcategory_slug: String(raw.subcategory_slug ?? ''),
    price: String(raw.price ?? '0'),
    price_raw: String(raw.price_raw ?? raw.price ?? '0'),
    min_price: String(raw.min_price ?? raw.price ?? '0'),
    max_price: String(raw.max_price ?? raw.price ?? '0'),
    has_price_range: Boolean(raw.has_price_range),
    original_price: String(raw.original_price ?? raw.price ?? '0'),
    original_price_raw: String(
      raw.original_price_raw ?? raw.original_price ?? raw.price ?? '0'
    ),
    has_discount: Boolean(raw.has_discount),
    discount_percentage: Math.max(0, Number(raw.discount_percentage) || 0),
    unit: String(raw.unit ?? ''),
    pack_size: String(raw.pack_size ?? ''),
    pieces_count:
      raw.pieces_count != null && Number.isFinite(Number(raw.pieces_count))
        ? Number(raw.pieces_count)
        : null,
    is_variable: Boolean(raw.is_variable),
    selected_variant_id:
      raw.selected_variant_id != null && raw.selected_variant_id !== ''
        ? Number(raw.selected_variant_id)
        : null,
    selected_variant_title: String(raw.selected_variant_title ?? ''),
    colours,
    extra_colours_count: Math.max(0, Number(raw.extra_colours_count) || 0),
    in_stock: Boolean(raw.in_stock),
    image_url: resolveMediaUrl(asMediaString(raw.image_url)),
    gallery_images: gallery,
    barcode: raw.barcode != null ? String(raw.barcode) : '',
    food_info: normalizeProductFoodInfo(raw.food_info),
    detail_url: String(raw.detail_url ?? `/product/${id}/`),
  };
}

export function buildCatalogProductFromDeal(
  deal: HomepageDealProduct,
  existingProducts: CatalogProduct[] = []
): CatalogProduct {
  const existing = existingProducts.find((p) => p.id === deal.id);
  if (existing) {
    return existing;
  }
  const priceNum = Number(deal.price_raw || deal.price || 0);
  const origNum = Math.max(
    priceNum,
    Number(deal.original_price_raw || deal.original_price || priceNum)
  );
  return createCatalogProductAdapter({
    id: deal.id,
    barcode: deal.barcode ?? '',
    product_type: deal.is_variable ? 'variable' : 'simple',
    is_variable: deal.is_variable,
    name: deal.name,
    category: deal.category,
    subcategory: deal.subcategory,
    category_slug: deal.category_slug,
    subcategory_slug: deal.subcategory_slug,
    brand: deal.brand,
    image_url: deal.image_url,
    gallery_images: deal.gallery_images,
    unit: deal.unit,
    unit_value: deal.unit,
    pack_size: deal.pack_size,
    pieces_count: deal.pieces_count,
    price: priceNum,
    original_price: origNum,
    min_price: Number(deal.min_price || priceNum),
    max_price: Number(deal.max_price || priceNum),
    price_range_display: deal.has_price_range
      ? `₹${deal.min_price} – ₹${deal.max_price}`
      : formatINR(priceNum),
    discount_enabled: deal.has_discount,
    discount_type: 'percentage',
    discount_value: deal.discount_percentage,
    discount_percentage: deal.discount_percentage,
    savings_amount: Math.max(0, origNum - priceNum),
    is_available: deal.in_stock,
    stock: deal.in_stock ? 99 : 0,
    food_info: deal.food_info ?? null,
  });
}

function normalizeTopCategoryTab(raw: unknown): TopCategoryTabData | null {
  if (!isRecord(raw) || typeof raw.name !== 'string') {
    return null;
  }
  const id = Number(raw.id) || 0;
  const products = Array.isArray(raw.products)
    ? raw.products
        .map((item: unknown) => normalizeDealProduct(item))
        .filter((x: HomepageDealProduct | null): x is HomepageDealProduct => x !== null)
    : [];
  if (products.length === 0) {
    return null;
  }
  return {
    id,
    name: raw.name,
    slug: String(raw.slug ?? ''),
    image_url: resolveMediaUrl(asMediaString(raw.image_url)),
    products,
  };
}

export async function fetchHomepageData(): Promise<HomepagePayload> {
  const response = await apiClient.get<HomepageApiResponse>('/api/homepage/', {
    timeout: 20000,
  });
  const data: HomepageApiResponse = response.data || {};

  const rawBanner = data.hero_banner ?? {};
  const rawPromoCards = data.hero_promo_cards ?? {};
  const rawFeatures = data.hero_feature_items ?? {};
  const rawDeals = data.todays_deals ?? {};
  const rawStoreSetting = isRecord(data.store_setting) ? data.store_setting : null;
  const rawFirstOrderOffer = isRecord(data.first_order_offer)
    ? data.first_order_offer
    : null;

  return {
    hero_banner: {
      desktop: normalizeBanner(rawBanner.desktop),
      mobile: normalizeBanner(rawBanner.mobile),
    },
    hero_promo_cards: {
      desktop: Array.isArray(rawPromoCards.desktop)
        ? rawPromoCards.desktop
            .map((item: unknown) => normalizePromoCard(item))
            .filter((x: HeroPromoCardData | null): x is HeroPromoCardData => x !== null)
        : [],
      mobile: Array.isArray(rawPromoCards.mobile)
        ? rawPromoCards.mobile
            .map((item: unknown) => normalizePromoCard(item))
            .filter((x: HeroPromoCardData | null): x is HeroPromoCardData => x !== null)
        : [],
    },
    hero_feature_items: {
      desktop: Array.isArray(rawFeatures.desktop)
        ? rawFeatures.desktop
            .map((item: unknown) => normalizeFeatureItem(item))
            .filter((x: HeroFeatureItemData | null): x is HeroFeatureItemData => x !== null)
        : [],
      mobile: Array.isArray(rawFeatures.mobile)
        ? rawFeatures.mobile
            .map((item: unknown) => normalizeFeatureItem(item))
            .filter((x: HeroFeatureItemData | null): x is HeroFeatureItemData => x !== null)
        : [],
    },
    daywise_offers: Array.isArray(data.daywise_offers)
      ? data.daywise_offers
          .map((item: unknown) => normalizeDayWiseOffer(item))
          .filter((x: DayWiseOfferData | null): x is DayWiseOfferData => x !== null)
      : [],
    promo_banner_cards: Array.isArray(data.promo_banner_cards)
      ? data.promo_banner_cards
          .map((item: unknown) => normalizePromoBannerCard(item))
          .filter((x: PromoBannerCardData | null): x is PromoBannerCardData => x !== null)
      : [],
    store_setting: rawStoreSetting
      ? {
          store_name: String(rawStoreSetting.store_name ?? ''),
          tagline: String(rawStoreSetting.tagline ?? ''),
          contact_email: String(rawStoreSetting.contact_email ?? ''),
          contact_phone: String(rawStoreSetting.contact_phone ?? ''),
          store_address: String(rawStoreSetting.store_address ?? ''),
          instagram_url: String(rawStoreSetting.instagram_url ?? ''),
          facebook_url: String(rawStoreSetting.facebook_url ?? ''),
          delivery_fee: String(rawStoreSetting.delivery_fee ?? '0'),
          free_delivery_threshold: String(
            rawStoreSetting.free_delivery_threshold ?? '89'
          ),
          is_store_open: Boolean(rawStoreSetting.is_store_open),
          operating_hours: String(rawStoreSetting.operating_hours ?? ''),
          announcement_text: String(rawStoreSetting.announcement_text ?? ''),
          deals_title: String(rawStoreSetting.deals_title ?? "Today's Deals"),
          deals_timer_mode: String(
            rawStoreSetting.deals_timer_mode ?? 'daily_midnight'
          ),
          deals_end_datetime: rawStoreSetting.deals_end_datetime
            ? String(rawStoreSetting.deals_end_datetime)
            : null,
          is_deals_expired: Boolean(rawStoreSetting.is_deals_expired),
        }
      : null,
    mobile_welcome_card: (() => {
      const rawWc = data.mobile_welcome_card;
      const storeName = rawStoreSetting?.store_name
        ? String(rawStoreSetting.store_name)
        : 'TipsyCart';
      return {
        visible:
          rawWc && typeof rawWc.visible === 'boolean' ? rawWc.visible : true,
        badge_text:
          rawWc && rawWc.badge_text
            ? String(rawWc.badge_text)
            : "KANPUR'S HYPERLOCAL STORE",
        title:
          rawWc && rawWc.title
            ? String(rawWc.title)
            : `Welcome to ${storeName}`,
        subtitle:
          rawWc && rawWc.subtitle
            ? String(rawWc.subtitle)
            : 'Everything you need delivered with ease.',
        cta_text:
          rawWc && rawWc.cta_text != null ? String(rawWc.cta_text) : 'Shop Now',
        cta_link:
          rawWc && rawWc.cta_link ? String(rawWc.cta_link) : '/categories/',
        image_url:
          rawWc && rawWc.image_url
            ? resolveMediaUrl(String(rawWc.image_url))
            : '',
        bg_color:
          rawWc && rawWc.bg_color ? String(rawWc.bg_color) : '#0F2544',
        accent_color:
          rawWc && rawWc.accent_color ? String(rawWc.accent_color) : '#F59E0B',
      };
    })(),
    mobile_sections: (() => {
      const defaultOrder = [
        'welcome',
        'shop_by_category',
        'todays_deals',
        'promo_cards',
        'explore_categories',
        'category_sections',
      ];
      const rawSec = data.mobile_sections;
      const order =
        rawSec && Array.isArray(rawSec.order) && rawSec.order.length > 0
          ? rawSec.order.map(String)
          : defaultOrder;
      const rawVis = rawSec?.visibility ?? {};
      const visibility: Record<string, boolean> = {};
      for (const k of defaultOrder) {
        visibility[k] = typeof rawVis[k] === 'boolean' ? rawVis[k] : true;
      }
      return { order, visibility };
    })(),
    first_order_offer: rawFirstOrderOffer
      ? {
          code: String(rawFirstOrderOffer.code ?? ''),
          discount_amount: String(rawFirstOrderOffer.discount_amount ?? '0'),
          discount_type: String(rawFirstOrderOffer.discount_type ?? 'fixed'),
          min_order_amount: String(rawFirstOrderOffer.min_order_amount ?? '0'),
          first_order_only: Boolean(rawFirstOrderOffer.first_order_only),
        }
      : null,
    todays_deals: {
      title: String(rawDeals.title ?? "Today's Deals"),
      timer_mode: String(rawDeals.timer_mode ?? 'daily_midnight'),
      end_datetime: rawDeals.end_datetime ? String(rawDeals.end_datetime) : null,
      is_expired: Boolean(rawDeals.is_expired),
      items: Array.isArray(rawDeals.items)
        ? rawDeals.items
            .map((item: unknown) => normalizeDealProduct(item))
            .filter(
              (x: HomepageDealProduct | null): x is HomepageDealProduct =>
                x !== null
            )
        : [],
    },
    top_categories_tabs: Array.isArray(data.top_categories_tabs)
      ? data.top_categories_tabs
          .map((item: unknown) => normalizeTopCategoryTab(item))
          .filter(
            (x: TopCategoryTabData | null): x is TopCategoryTabData => x !== null
          )
      : [],
  };
}

export type ParsedStoreTarget =
  | { type: 'categories' }
  | { type: 'wishlist' }
  | { type: 'orders' }
  | { type: 'product'; productId: number }
  | {
      type: 'shop';
      categorySlug?: string;
      subcategory?: string;
      sort?: 'discount' | 'newest' | 'default';
      maxPrice?: number;
      searchQuery?: string;
    };

export function parseStoreTargetUrl(rawTarget?: string | null): ParsedStoreTarget {
  const value = String(rawTarget ?? '').trim();
  if (!value) {
    return { type: 'shop', sort: 'default' };
  }

  const normalized = value.replace(/^https?:\/\/[^/]+/i, '');
  const [rawPath, rawQuery = ''] = normalized.split('?');
  const pathLower = rawPath.toLowerCase();

  if (pathLower.startsWith('/categories')) {
    return { type: 'categories' };
  }
  if (pathLower.startsWith('/wishlist')) {
    return { type: 'wishlist' };
  }
  if (pathLower.startsWith('/orders') && !pathLower.includes('checkout')) {
    return { type: 'orders' };
  }

  const productMatch = pathLower.match(/^\/products?\/(\d+)/);
  if (productMatch) {
    return { type: 'product', productId: Number(productMatch[1]) };
  }

  const queryParams: Record<string, string> = {};
  if (rawQuery) {
    for (const part of rawQuery.split('&')) {
      const [k, v = ''] = part.split('=');
      if (k) {
        queryParams[decodeURIComponent(k).toLowerCase()] = decodeURIComponent(
          v.replace(/\+/g, ' ')
        );
      }
    }
  }

  const maxPriceNum = queryParams.max_price ? Number(queryParams.max_price) : undefined;
  const sortRaw = (queryParams.sort || '').toLowerCase();
  const sort: 'discount' | 'newest' | 'default' =
    sortRaw === 'discount' ? 'discount' : sortRaw === 'newest' ? 'newest' : 'default';

  return {
    type: 'shop',
    categorySlug: queryParams.category || undefined,
    subcategory: queryParams.subcategory || undefined,
    sort,
    maxPrice: maxPriceNum && Number.isFinite(maxPriceNum) && maxPriceNum > 0 ? maxPriceNum : undefined,
    searchQuery: queryParams.search || queryParams.q || undefined,
  };
}

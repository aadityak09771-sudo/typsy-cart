import React, { useEffect, useState } from 'react';
import {
  ActivityIndicator,
  Alert,
  Image,
  Pressable,
  ScrollView,
  StyleSheet,
  Text,
  View,
} from 'react-native';

import { CatalogProduct, Category, formatINR } from '@/services/catalog';
import {
  DayWiseOfferData,
  HeroPromoCardData,
  HomepageDealProduct,
  HomepagePayload,
  PromoBannerCardData,
  TopCategoryTabData,
} from '@/services/homepage';

type HomepageSectionsProps = {
  homepage: HomepagePayload | null;
  homepageLoading: boolean;
  homepageError: string;
  onRetryHomepage: () => void;
  categories: Category[];
  categoriesLoading: boolean;
  categoriesError: string;
  selectedCategorySlug: string;
  onSelectCategory: (slug: string) => void;
  onViewAllCategories: () => void;
  onNavigateTarget: (targetUrl: string) => void;
  onOpenProduct: (productId: number, variantId?: number | null) => void;
  onQuickAddDeal: (deal: HomepageDealProduct) => void;
  onToggleDealWishlist: (deal: HomepageDealProduct) => void;
  isWishlisted: (productId: number) => boolean;
  wishlistTogglingIds: Record<number, boolean>;
  storeProducts: CatalogProduct[];
  onOpenInfoRoute: (
    route: '/about' | '/contact' | '/faqs' | '/help' | '/track-order'
  ) => void;
};

const FEATURE_ICON_MAP: Record<string, string> = {
  truck: '🚚',
  bolt: '⚡',
  badge: '🏷️',
  tag: '🔖',
  shield: '🛡️',
  star: '⭐',
};

const PROMO_CARD_THEMES: Record<string, { bg: string; border: string }> = {
  mint: { bg: '#ECFDF5', border: '#A7F3D0' },
  pink: { bg: '#FDF2F8', border: '#FBCFE8' },
  blue: { bg: '#EFF6FF', border: '#BFDBFE' },
  amber: { bg: '#FEFCE8', border: '#FDE68A' },
  orange: { bg: '#FFF7ED', border: '#FED7AA' },
  lavender: { bg: '#FAF5FF', border: '#E9D5FF' },
};

const BADGE_TONES: Record<string, string> = {
  green: '#16A34A',
  pink: '#BE185D',
  blue: '#2563EB',
  orange: '#EA580C',
  amber: '#D97706',
};

const DAYWISE_TAG_COLORS: Record<string, { bg: string; text: string }> = {
  mon: { bg: '#DCFCE7', text: '#166534' },
  tue: { bg: '#FEF9C3', text: '#854D0E' },
  wed: { bg: '#F3E8FF', text: '#6B21A8' },
  thu: { bg: '#FCE7F3', text: '#9D174D' },
  fri: { bg: '#FFEDD5', text: '#9A3412' },
  sat: { bg: '#E0F2FE', text: '#075985' },
  sun: { bg: '#FFE4E6', text: '#9F1239' },
};

const SPOTLIGHT_THEMES: Record<string, { bg: string; border: string }> = {
  lavender: { bg: '#FDF2F8', border: '#F3E8FF' },
  amber: { bg: '#FFFBEB', border: '#FEF3C7' },
  mint: { bg: '#ECFDF5', border: '#A7F3D0' },
  sky: { bg: '#EFF6FF', border: '#BFDBFE' },
};

const EXPLORE_PANEL_THEMES: { bg: string; border: string }[] = [
  { bg: '#FFF5F9', border: '#FBCFE8' },
  { bg: '#FFFAF3', border: '#FED7AA' },
  { bg: '#F3FCF6', border: '#BBF7D0' },
  { bg: '#F2FAFF', border: '#BAE6FD' },
  { bg: '#FBF7FF', border: '#E9D5FF' },
  { bg: '#FEFDF2', border: '#FDE047' },
];

function computeCountdownLabel(
  timerMode: string,
  endDatetime: string | null
): string {
  const now = new Date();
  let targetMs: number;

  if (timerMode === 'fixed_datetime' && endDatetime) {
    const parsed = Date.parse(endDatetime);
    if (!Number.isNaN(parsed)) {
      targetMs = parsed;
    } else {
      const midnight = new Date(now);
      midnight.setHours(23, 59, 59, 999);
      targetMs = midnight.getTime();
    }
  } else {
    const midnight = new Date(now);
    midnight.setHours(23, 59, 59, 999);
    targetMs = midnight.getTime();
  }

  const diffSec = Math.max(0, Math.floor((targetMs - now.getTime()) / 1000));
  const hrs = Math.floor(diffSec / 3600);
  const mins = Math.floor((diffSec % 3600) / 60);
  const secs = diffSec % 60;
  const pad = (n: number) => String(n).padStart(2, '0');
  return `${pad(hrs)} : ${pad(mins)} : ${pad(secs)}`;
}

export function HomepageSections({
  homepage,
  homepageLoading,
  homepageError,
  onRetryHomepage,
  categories,
  categoriesLoading,
  categoriesError,
  selectedCategorySlug,
  onSelectCategory,
  onViewAllCategories,
  onNavigateTarget,
  onOpenProduct,
  onQuickAddDeal,
  onToggleDealWishlist,
  isWishlisted,
  wishlistTogglingIds,
  onOpenInfoRoute,
}: HomepageSectionsProps) {
  const [copiedCode, setCopiedCode] = useState(false);

  const timerMode = homepage?.todays_deals?.timer_mode ?? 'daily_midnight';
  const timerEndIso = homepage?.todays_deals?.end_datetime ?? null;
  const [countdown, setCountdown] = useState(() =>
    computeCountdownLabel(timerMode, timerEndIso)
  );

  useEffect(() => {
    const immediate = setTimeout(() => {
      setCountdown(computeCountdownLabel(timerMode, timerEndIso));
    }, 0);
    const interval = setInterval(() => {
      setCountdown(computeCountdownLabel(timerMode, timerEndIso));
    }, 1000);
    return () => {
      clearTimeout(immediate);
      clearInterval(interval);
    };
  }, [timerMode, timerEndIso]);

  const activeBanner =
    homepage?.hero_banner?.mobile ?? homepage?.hero_banner?.desktop ?? null;

  const featureItems =
    homepage?.hero_feature_items?.mobile?.length
      ? homepage.hero_feature_items.mobile
      : (homepage?.hero_feature_items?.desktop ?? []);

  const heroPromoCards: HeroPromoCardData[] =
    homepage?.hero_promo_cards?.mobile?.length
      ? homepage.hero_promo_cards.mobile
      : (homepage?.hero_promo_cards?.desktop ?? []);

  const daywiseOffers: DayWiseOfferData[] = homepage?.daywise_offers ?? [];
  const promoBanners: PromoBannerCardData[] = homepage?.promo_banner_cards ?? [];
  const topCategoryTabs: TopCategoryTabData[] =
    homepage?.top_categories_tabs ?? [];
  const storeSetting = homepage?.store_setting ?? null;
  const firstOrderOffer = homepage?.first_order_offer ?? null;
  const todaysDeals = homepage?.todays_deals;
  const showDeals =
    Boolean(todaysDeals) &&
    !todaysDeals?.is_expired &&
    (todaysDeals?.items?.length ?? 0) > 0;

  const renderHomepageProductCard = (deal: HomepageDealProduct) => {
    const wishlisted = isWishlisted(deal.id);
    const busyWishlist = Boolean(wishlistTogglingIds[deal.id]);
    const variantIdNum =
      typeof deal.selected_variant_id === 'number'
        ? deal.selected_variant_id
        : null;

    return (
      <Pressable
        key={deal.id}
        style={styles.dealCard}
        onPress={() => onOpenProduct(deal.id, variantIdNum)}
      >
        <View style={styles.dealImgBox}>
          {deal.image_url ? (
            <Image
              source={{ uri: deal.image_url }}
              style={styles.dealImg}
              resizeMode="contain"
            />
          ) : (
            <Text style={styles.dealEmoji}>🛍️</Text>
          )}

          {deal.has_discount && deal.discount_percentage > 0 ? (
            <View style={styles.dealDiscountBadge}>
              <Text style={styles.dealDiscountText}>
                {Math.round(deal.discount_percentage)}% OFF
              </Text>
            </View>
          ) : null}

          <Pressable
            style={[
              styles.dealWishlistBtn,
              wishlisted && styles.dealWishlistBtnActive,
            ]}
            disabled={busyWishlist}
            hitSlop={8}
            onPress={(e) => {
              e.stopPropagation();
              onToggleDealWishlist(deal);
            }}
          >
            <Text
              style={[
                styles.dealWishlistIcon,
                wishlisted && styles.dealWishlistIconActive,
              ]}
            >
              {wishlisted ? '♥' : '♡'}
            </Text>
          </Pressable>
        </View>

        <View style={styles.dealBody}>
          {deal.brand ? (
            <Text style={styles.dealBrand} numberOfLines={1}>
              {deal.brand}
            </Text>
          ) : null}
          <Text style={styles.dealName} numberOfLines={2}>
            {deal.name}
          </Text>
          {deal.pack_size ? (
            <View style={styles.dealUnitPill}>
              <Text style={styles.dealUnit} numberOfLines={1}>
                {deal.pack_size}
              </Text>
            </View>
          ) : null}

          {deal.is_variable && deal.colours.length > 0 ? (
            <View style={styles.swatchRow}>
              {deal.colours.slice(0, 6).map((c) => (
                <View
                  key={c.id}
                  style={[
                    styles.swatchDot,
                    { backgroundColor: c.color_code || '#000000' },
                  ]}
                />
              ))}
              {deal.extra_colours_count > 0 || deal.colours.length > 6 ? (
                <Text style={styles.swatchMore}>
                  +{deal.extra_colours_count || deal.colours.length - 6}
                </Text>
              ) : null}
            </View>
          ) : null}

          <View
            style={[
              styles.stockBadge,
              deal.in_stock ? styles.stockBadgeIn : styles.stockBadgeOut,
            ]}
          >
            <Text
              style={[
                styles.stockBadgeText,
                deal.in_stock
                  ? styles.stockBadgeTextIn
                  : styles.stockBadgeTextOut,
              ]}
            >
              {deal.in_stock ? 'IN STOCK' : 'OUT OF STOCK'}
            </Text>
          </View>

          <View style={styles.dealPriceRow}>
            <Text style={styles.dealPrice}>
              {deal.has_price_range
                ? `₹${deal.min_price}–₹${deal.max_price}`
                : `₹${deal.price}`}
            </Text>
            {deal.has_discount ? (
              <Text style={styles.dealOrigPrice}>₹{deal.original_price}</Text>
            ) : null}
          </View>

          <Pressable
            style={[
              styles.dealAddBtn,
              !deal.in_stock && styles.dealAddBtnDisabled,
            ]}
            disabled={!deal.in_stock}
            onPress={(e) => {
              e.stopPropagation();
              if (deal.is_variable) {
                onOpenProduct(deal.id, variantIdNum);
              } else {
                onQuickAddDeal(deal);
              }
            }}
          >
            <Text style={styles.dealAddText}>
              {!deal.in_stock
                ? 'Out of Stock'
                : deal.is_variable
                  ? 'Select Options'
                  : 'Add to Cart 🛒'}
            </Text>
          </Pressable>
        </View>
      </Pressable>
    );
  };

  const handleFirstOrderCodePress = (code: string) => {
    setCopiedCode(true);
    Alert.alert(
      `Welcome Code: ${code}`,
      `Checkout mein "${code}" apply karke apna first-order discount paayein.`
    );
    setTimeout(() => setCopiedCode(false), 3000);
  };

  return (
    <View style={styles.container}>
      {/* Store Announcement & Operating Status from StoreSetting */}
      {storeSetting && (storeSetting.announcement_text || !storeSetting.is_store_open) ? (
        <View
          style={[
            styles.announcementBar,
            !storeSetting.is_store_open && styles.announcementBarClosed,
          ]}
        >
          <Text style={styles.announcementText} numberOfLines={2}>
            {storeSetting.is_store_open
              ? storeSetting.announcement_text
              : `Store abhi closed hai${storeSetting.operating_hours ? ` • Hours: ${storeSetting.operating_hours}` : ''}`}
          </Text>
          {storeSetting.free_delivery_threshold ? (
            <Text style={styles.deliveryMetaText}>
              Free delivery above {formatINR(Number(storeSetting.free_delivery_threshold))}
              {storeSetting.operating_hours ? ` • ${storeSetting.operating_hours}` : ''}
            </Text>
          ) : null}
        </View>
      ) : null}

      {/* Loading / Error State for /api/homepage/ */}
      {homepageLoading && !homepage ? (
        <View style={styles.homepageStateCard}>
          <ActivityIndicator size="small" color="#BE185D" />
          <Text style={styles.homepageStateText}>
            Loading store highlights & offers...
          </Text>
        </View>
      ) : null}

      {!homepageLoading && homepageError && !homepage ? (
        <View style={styles.homepageErrorCard}>
          <View style={styles.homepageErrorCopy}>
            <Text style={styles.homepageErrorTitle}>
              Homepage highlights unavailable
            </Text>
            <Text style={styles.homepageErrorSub}>{homepageError}</Text>
          </View>
          <Pressable style={styles.retryPillBtn} onPress={onRetryHomepage}>
            <Text style={styles.retryPillText}>Retry</Text>
          </Pressable>
        </View>
      ) : null}

      {/* 1. Dynamic HeroBanner (shown cleanly when mobile promo cards are absent) */}
      {activeBanner && heroPromoCards.length === 0 ? (
        <View style={styles.heroCard}>
          <View style={styles.heroCopyCol}>
            {activeBanner.badge_text ? (
              <View style={styles.heroBadgePill}>
                <Text style={styles.heroBadgeText}>{activeBanner.badge_text}</Text>
              </View>
            ) : null}

            <Text style={styles.heroTitle}>
              {activeBanner.title_before}
              {activeBanner.title_highlight ? (
                <Text style={styles.heroTitleHighlight}>
                  {activeBanner.title_highlight}
                </Text>
              ) : null}
              {activeBanner.title_after}
            </Text>

            {activeBanner.subtitle ? (
              <Text style={styles.heroSubtitle}>{activeBanner.subtitle}</Text>
            ) : null}

            {activeBanner.button_text ? (
              <Pressable
                style={styles.heroCtaBtn}
                onPress={() => onNavigateTarget(activeBanner.button_link || '/categories/')}
              >
                <Text style={styles.heroCtaText}>
                  {activeBanner.button_text} →
                </Text>
              </Pressable>
            ) : null}
          </View>

          {activeBanner.image_url ? (
            <Image
              source={{ uri: activeBanner.image_url }}
              style={styles.heroImage}
              resizeMode="contain"
            />
          ) : null}
        </View>
      ) : null}

      {/* 2. Dynamic HeroFeatureItem Strip */}
      {featureItems.length > 0 ? (
        <View style={styles.featureStrip}>
          {featureItems.slice(0, 4).map((item, idx) => (
            <Pressable
              key={item.id || idx}
              style={[
                styles.featureCell,
                idx < Math.min(featureItems.length, 4) - 1 && styles.featureCellDivider,
              ]}
              onPress={() => {
                if (item.target_url) {
                  onNavigateTarget(item.target_url);
                }
              }}
            >
              <View style={styles.featureIconWrap}>
                {item.image_url ? (
                  <Image
                    source={{ uri: item.image_url }}
                    style={styles.featureIconImg}
                    resizeMode="contain"
                  />
                ) : (
                  <Text style={styles.featureIconGlyph}>
                    {FEATURE_ICON_MAP[item.icon_key] ?? '✨'}
                  </Text>
                )}
              </View>
              <Text style={styles.featureTitle} numberOfLines={2}>
                {item.title}
              </Text>
              {item.subtitle ? (
                <Text style={styles.featureSub} numberOfLines={1}>
                  {item.subtitle}
                </Text>
              ) : null}
            </Pressable>
          ))}
        </View>
      ) : null}

      {/* 3. Dynamic HeroPromoCard Stacked Mobile Cards */}
      {heroPromoCards.length > 0 ? (
        <View style={styles.promoStripList}>
          {heroPromoCards.map((card) => {
            const themeStyle =
              PROMO_CARD_THEMES[card.theme] ?? PROMO_CARD_THEMES.pink;
            const badgeBg = BADGE_TONES[card.badge_tone] ?? BADGE_TONES.pink;
            const mediaUri = card.mobile_image_url || card.image_url;

            return (
              <Pressable
                key={card.id}
                style={[
                  styles.mobilePromoCard,
                  {
                    backgroundColor: themeStyle.bg,
                    borderColor: themeStyle.border,
                  },
                ]}
                onPress={() => onNavigateTarget(card.target_url)}
              >
                <View style={styles.mobilePromoCopy}>
                  {card.badge_text ? (
                    <View
                      style={[styles.mobilePromoBadge, { backgroundColor: badgeBg }]}
                    >
                      <Text style={styles.mobilePromoBadgeText} numberOfLines={1}>
                        {card.badge_text}
                      </Text>
                    </View>
                  ) : null}
                  <Text style={styles.mobilePromoTitle} numberOfLines={2}>
                    {card.title}
                  </Text>
                  {card.short_description ? (
                    <Text style={styles.mobilePromoSub} numberOfLines={2}>
                      {card.short_description}
                    </Text>
                  ) : null}
                </View>

                <View style={styles.mobilePromoRight}>
                  {mediaUri ? (
                    <View style={styles.mobilePromoMedia}>
                      <Image
                        source={{ uri: mediaUri }}
                        style={styles.mobilePromoImg}
                        resizeMode="contain"
                      />
                    </View>
                  ) : null}
                  <View style={styles.mobilePromoArrowCircle}>
                    <Text style={styles.mobilePromoArrowText}>
                      {card.cta_text || '→'}
                    </Text>
                  </View>
                </View>
              </Pressable>
            );
          })}
        </View>
      ) : null}

      {/* 4. All Categories 4-Column Visual Grid (matching Website Mobile All Categories) */}
      <View style={styles.sectionBlock}>
        <View style={styles.sectionHeaderRow}>
          <View style={styles.sectionTitleAccentWrap}>
            <View style={styles.sectionAccentBar} />
            <Text style={styles.sectionHeadingText}>All Categories</Text>
          </View>
          {categoriesLoading ? (
            <ActivityIndicator size="small" color="#BE185D" />
          ) : (
            <Pressable onPress={onViewAllCategories}>
              <Text style={styles.viewAllLink}>View All →</Text>
            </Pressable>
          )}
        </View>

        {categoriesError && categories.length === 0 ? (
          <Text style={styles.emptyNoticeText}>{categoriesError}</Text>
        ) : categories.length > 0 ? (
          <View style={styles.catVisualGrid}>
            {categories.map((cat) => {
              const active =
                selectedCategorySlug.toLowerCase() === cat.slug.toLowerCase();
              return (
                <Pressable
                  key={cat.id}
                  style={[
                    styles.catVisualCard,
                    active && styles.catVisualCardActive,
                  ]}
                  onPress={() => onSelectCategory(active ? 'all' : cat.slug)}
                >
                  <View style={styles.catVisualImgBox}>
                    {cat.image_url ? (
                      <Image
                        source={{ uri: cat.image_url }}
                        style={styles.catVisualImg}
                        resizeMode="contain"
                      />
                    ) : (
                      <Text style={styles.catVisualEmoji}>🛍️</Text>
                    )}
                  </View>
                  <Text
                    style={[
                      styles.catVisualName,
                      active && styles.catVisualNameActive,
                    ]}
                    numberOfLines={2}
                  >
                    {cat.name}
                  </Text>
                </Pressable>
              );
            })}
          </View>
        ) : null}
      </View>

      {/* 5. TipsyCart Offers & Deals (First-Order Coupon + DayWiseOffer Schedule) */}
      {(firstOrderOffer || daywiseOffers.length > 0) ? (
        <View style={styles.offersOuterCard}>
          <View style={styles.offersHeaderRow}>
            <View style={styles.offersTitleWrap}>
              <View style={styles.offersGiftIcon}>
                <Text style={styles.offersGiftEmoji}>🎁</Text>
              </View>
              <Text style={styles.offersHeadingText}>
                <Text style={styles.offersHeadingBrand}>TipsyCart </Text>
                Offers & Deals
              </Text>
            </View>
            <Pressable onPress={() => onNavigateTarget('/shop/?sort=discount')}>
              <Text style={styles.viewAllLink}>View All Offers →</Text>
            </Pressable>
          </View>

          {firstOrderOffer ? (
            <View style={styles.welcomeOfferCard}>
              <View style={styles.welcomeGiftCircle}>
                <Text style={styles.welcomeGiftEmoji}>🎀</Text>
              </View>
              <View style={styles.welcomeOfferCopy}>
                <Text style={styles.welcomeEyebrow}>NEW HERE?</Text>
                <Text style={styles.welcomeTitle}>
                  Get{' '}
                  <Text style={styles.welcomeAmount}>
                    {firstOrderOffer.discount_type === 'percentage'
                      ? `${firstOrderOffer.discount_amount}% OFF`
                      : `₹${firstOrderOffer.discount_amount} OFF`}
                  </Text>{' '}
                  on Your First Order
                </Text>

                <Pressable
                  style={[
                    styles.offerCodeBtn,
                    copiedCode && styles.offerCodeBtnCopied,
                  ]}
                  onPress={() => handleFirstOrderCodePress(firstOrderOffer.code)}
                >
                  <Text style={styles.offerCodePrefix}>Use Code:</Text>
                  <Text style={styles.offerCodeValue}>{firstOrderOffer.code}</Text>
                </Pressable>

                <Text style={styles.welcomeTerms}>
                  Minimum Order: ₹{firstOrderOffer.min_order_amount} • Only for New Customers • COD
                </Text>
              </View>
            </View>
          ) : null}

          {daywiseOffers.length > 0 ? (
            <View style={styles.daywisePanel}>
              <View style={styles.daywisePill}>
                <Text style={styles.daywisePillText}>
                  📅 Day-Wise Special Offers
                </Text>
              </View>

              <ScrollView
                horizontal
                showsHorizontalScrollIndicator={false}
                contentContainerStyle={styles.daywiseRail}
              >
                {daywiseOffers.map((offer) => {
                  const tagColors =
                    DAYWISE_TAG_COLORS[offer.theme_key] ?? DAYWISE_TAG_COLORS.mon;
                  return (
                    <Pressable
                      key={offer.id}
                      style={[
                        styles.daywiseCard,
                        offer.is_today && styles.daywiseCardToday,
                      ]}
                      onPress={() => onNavigateTarget(offer.target_url)}
                    >
                      <View
                        style={[
                          styles.daywiseDayTag,
                          { backgroundColor: tagColors.bg },
                        ]}
                      >
                        <Text
                          style={[
                            styles.daywiseDayText,
                            { color: tagColors.text },
                          ]}
                        >
                          {offer.short_day}
                        </Text>
                        {offer.is_today ? (
                          <View style={styles.daywiseTodayPill}>
                            <Text style={styles.daywiseTodayText}>TODAY</Text>
                          </View>
                        ) : null}
                      </View>

                      <View style={styles.daywiseTextBody}>
                        <Text style={styles.daywiseTitle} numberOfLines={2}>
                          {offer.title}
                        </Text>
                        {offer.subtitle ? (
                          <Text style={styles.daywiseSub} numberOfLines={2}>
                            {offer.subtitle}
                          </Text>
                        ) : null}
                        {offer.badge_text ? (
                          <View style={styles.daywiseBadgePill}>
                            <Text style={styles.daywiseBadgeText} numberOfLines={1}>
                              {offer.badge_text}
                            </Text>
                          </View>
                        ) : null}
                      </View>

                      {offer.image_url ? (
                        <View style={styles.daywiseThumbBox}>
                          <Image
                            source={{ uri: offer.image_url }}
                            style={styles.daywiseThumbImg}
                            resizeMode="contain"
                          />
                        </View>
                      ) : null}
                    </Pressable>
                  );
                })}
              </ScrollView>
            </View>
          ) : null}
        </View>
      ) : null}

      {/* 6. Dynamic Today's Deals Carousel */}
      {showDeals && todaysDeals ? (
        <View style={styles.sectionBlock}>
          <View style={styles.dealsHeaderRow}>
            <View style={styles.dealsTitleWrap}>
              <Text style={styles.sectionHeadingText}>
                ⚡ {todaysDeals.title || "Today's Deals"}
              </Text>
              <View style={styles.countdownBadge}>
                <Text style={styles.countdownText}>Ends in {countdown}</Text>
              </View>
            </View>
            <Pressable onPress={() => onNavigateTarget('/shop/?sort=discount')}>
              <Text style={styles.viewAllLink}>View All →</Text>
            </Pressable>
          </View>

          <ScrollView
            horizontal
            showsHorizontalScrollIndicator={false}
            contentContainerStyle={styles.dealsRail}
          >
            {todaysDeals.items.map(renderHomepageProductCard)}
          </ScrollView>
        </View>
      ) : null}

      {/* 7. Dynamic PromoBannerCard Spotlights */}
      {promoBanners.length > 0 ? (
        <View style={styles.spotlightsList}>
          {promoBanners.map((card) => {
            const themeStyle =
              SPOTLIGHT_THEMES[card.theme] ?? SPOTLIGHT_THEMES.lavender;
            return (
              <Pressable
                key={card.id}
                style={[
                  styles.spotlightCard,
                  {
                    backgroundColor: themeStyle.bg,
                    borderColor: themeStyle.border,
                  },
                ]}
                onPress={() => onNavigateTarget(card.target_url)}
              >
                <View style={styles.spotlightCopy}>
                  {card.badge_text ? (
                    <View style={styles.spotlightBadge}>
                      <Text style={styles.spotlightBadgeText}>
                        {card.badge_text}
                      </Text>
                    </View>
                  ) : null}
                  <Text style={styles.spotlightTitle}>{card.title}</Text>
                  {card.subtitle ? (
                    <Text style={styles.spotlightSub}>{card.subtitle}</Text>
                  ) : null}
                  <View style={styles.spotlightBtn}>
                    <Text style={styles.spotlightBtnText}>
                      {card.button_text || 'Shop Now →'}
                    </Text>
                  </View>
                </View>

                {card.image_url ? (
                  <Image
                    source={{ uri: card.image_url }}
                    style={styles.spotlightImg}
                    resizeMode="contain"
                  />
                ) : null}
              </Pressable>
            );
          })}
        </View>
      ) : null}

      {/* 8. Explore Our Top Categories (matching Website Category-Wise Product Panels) */}
      {topCategoryTabs.length > 0 ? (
        <View style={styles.sectionBlock}>
          <View style={styles.sectionHeaderRow}>
            <View style={styles.sectionTitleAccentWrap}>
              <View style={styles.sectionAccentBar} />
              <Text style={styles.sectionHeadingText}>
                Explore Our Top Categories
              </Text>
            </View>
            <Pressable onPress={onViewAllCategories}>
              <Text style={styles.viewAllLink}>View All →</Text>
            </Pressable>
          </View>

          <View style={styles.exploreRowsList}>
            {topCategoryTabs.map((tab, idx) => {
              const panelTheme =
                EXPLORE_PANEL_THEMES[idx % EXPLORE_PANEL_THEMES.length];
              return (
                <View key={tab.id || tab.slug} style={styles.explorePanel}>
                  <Pressable
                    style={[
                      styles.exploreBannerRow,
                      {
                        backgroundColor: panelTheme.bg,
                        borderColor: panelTheme.border,
                      },
                    ]}
                    onPress={() => onSelectCategory(tab.slug)}
                  >
                    <View style={styles.exploreCatVisual}>
                      {tab.image_url ? (
                        <Image
                          source={{ uri: tab.image_url }}
                          style={styles.exploreCatImg}
                          resizeMode="contain"
                        />
                      ) : (
                        <Text style={styles.catVisualEmoji}>🛍️</Text>
                      )}
                    </View>
                    <View style={styles.exploreCatMeta}>
                      <Text style={styles.exploreCatName} numberOfLines={2}>
                        {tab.name}
                      </Text>
                      <View style={styles.exploreViewAllPill}>
                        <Text style={styles.exploreViewAllPillText}>
                          View All →
                        </Text>
                      </View>
                    </View>
                  </Pressable>

                  <ScrollView
                    horizontal
                    showsHorizontalScrollIndicator={false}
                    contentContainerStyle={styles.dealsRail}
                  >
                    {tab.products.map(renderHomepageProductCard)}
                  </ScrollView>
                </View>
              );
            })}
          </View>
        </View>
      ) : null}

      {/* 9. Website Kanpur Overview & Quick Answers Card */}
      <View style={styles.geoAeoCard}>
        <Text style={styles.geoAeoTitle}>
          TipsyCart Online Shopping in Kanpur, Uttar Pradesh
        </Text>
        <Text style={styles.geoAeoDesc}>
          Explore and order groceries, fresh cuts, daily essentials, personal
          care, beauty, fashion, and household products across Kanpur.
        </Text>
        <View style={styles.geoMiniGrid}>
          <View style={styles.geoMiniCard}>
            <Text style={styles.geoMiniHeading}>Where does TipsyCart serve?</Text>
            <Text style={styles.geoMiniText}>
              Serving Kanpur, Uttar Pradesh. Pin your delivery location to
              verify availability within 10 km.
            </Text>
          </View>
          <View style={styles.geoMiniCard}>
            <Text style={styles.geoMiniHeading}>How do I place an order?</Text>
            <Text style={styles.geoMiniText}>
              Browse categories, add items to your cart, and place your order
              with Cash on Delivery or online UPI payment.
            </Text>
          </View>
        </View>
        <View style={styles.geoLinksRow}>
          <Pressable onPress={onViewAllCategories}>
            <Text style={styles.geoLinkText}>Browse Categories →</Text>
          </Pressable>
          <Pressable onPress={() => onOpenInfoRoute('/about')}>
            <Text style={styles.geoLinkText}>About Us</Text>
          </Pressable>
          <Pressable onPress={() => onOpenInfoRoute('/contact')}>
            <Text style={styles.geoLinkText}>Contact Support</Text>
          </Pressable>
          <Pressable onPress={() => onOpenInfoRoute('/faqs')}>
            <Text style={styles.geoLinkText}>FAQs</Text>
          </Pressable>
        </View>
      </View>
    </View>
  );
}

const styles = StyleSheet.create({
  container: {
    gap: 10,
    marginBottom: 8,
  },
  announcementBar: {
    backgroundColor: '#FFF0F6',
    borderWidth: 1,
    borderColor: '#FBCFE8',
    borderRadius: 12,
    paddingHorizontal: 12,
    paddingVertical: 9,
    gap: 3,
  },
  announcementBarClosed: {
    backgroundColor: '#FEF2F2',
    borderColor: '#FECACA',
  },
  announcementText: {
    fontSize: 12,
    fontWeight: '700',
    color: '#9D174D',
    lineHeight: 17,
  },
  deliveryMetaText: {
    fontSize: 11,
    fontWeight: '600',
    color: '#64748B',
  },
  homepageStateCard: {
    flexDirection: 'row',
    alignItems: 'center',
    justifyContent: 'center',
    gap: 10,
    backgroundColor: '#FFFFFF',
    borderWidth: 1,
    borderColor: '#FBCFE8',
    borderRadius: 16,
    padding: 16,
  },
  homepageStateText: {
    fontSize: 13,
    fontWeight: '600',
    color: '#64748B',
  },
  homepageErrorCard: {
    flexDirection: 'row',
    alignItems: 'center',
    justifyContent: 'space-between',
    gap: 12,
    backgroundColor: '#FFF5F7',
    borderWidth: 1,
    borderColor: '#FECDD3',
    borderRadius: 14,
    padding: 12,
  },
  homepageErrorCopy: {
    flex: 1,
    gap: 2,
  },
  homepageErrorTitle: {
    fontSize: 13,
    fontWeight: '800',
    color: '#9F1239',
  },
  homepageErrorSub: {
    fontSize: 11.5,
    color: '#64748B',
  },
  retryPillBtn: {
    backgroundColor: '#BE185D',
    paddingHorizontal: 14,
    paddingVertical: 8,
    borderRadius: 999,
  },
  retryPillText: {
    color: '#FFFFFF',
    fontSize: 12,
    fontWeight: '800',
  },
  heroCard: {
    backgroundColor: '#FFF0F6',
    borderWidth: 1,
    borderColor: '#F7D6E6',
    borderRadius: 22,
    padding: 16,
    flexDirection: 'row',
    alignItems: 'center',
    gap: 12,
    elevation: 2,
    shadowColor: '#BE185D',
    shadowOpacity: 0.08,
    shadowRadius: 12,
  },
  heroCopyCol: {
    flex: 1,
    alignItems: 'flex-start',
    gap: 8,
  },
  heroBadgePill: {
    backgroundColor: '#FFFFFF',
    borderWidth: 1,
    borderColor: '#FBCFE8',
    paddingHorizontal: 10,
    paddingVertical: 4,
    borderRadius: 999,
  },
  heroBadgeText: {
    fontSize: 9.5,
    fontWeight: '800',
    letterSpacing: 0.8,
    color: '#BE185D',
    textTransform: 'uppercase',
  },
  heroTitle: {
    fontSize: 21,
    lineHeight: 26,
    fontWeight: '900',
    color: '#0F172A',
  },
  heroTitleHighlight: {
    color: '#BE185D',
  },
  heroSubtitle: {
    fontSize: 12.5,
    lineHeight: 18,
    color: '#475569',
    fontWeight: '500',
  },
  heroCtaBtn: {
    marginTop: 2,
    backgroundColor: '#BE185D',
    paddingHorizontal: 16,
    paddingVertical: 10,
    borderRadius: 999,
  },
  heroCtaText: {
    color: '#FFFFFF',
    fontSize: 12.5,
    fontWeight: '800',
  },
  heroImage: {
    width: 96,
    height: 112,
    borderRadius: 14,
  },
  featureStrip: {
    flexDirection: 'row',
    alignItems: 'center',
    backgroundColor: '#FFF6F9',
    borderWidth: 1,
    borderColor: '#F5DCE8',
    borderRadius: 13,
    paddingVertical: 6,
    paddingHorizontal: 2,
  },
  featureCell: {
    flex: 1,
    alignItems: 'center',
    paddingHorizontal: 3,
    gap: 2,
  },
  featureCellDivider: {
    borderRightWidth: 1,
    borderRightColor: '#F5DCE8',
  },
  featureIconWrap: {
    width: 24,
    height: 24,
    borderRadius: 7,
    backgroundColor: '#FFF0F6',
    borderWidth: 1,
    borderColor: '#FBCFE8',
    alignItems: 'center',
    justifyContent: 'center',
  },
  featureIconImg: {
    width: 15,
    height: 15,
  },
  featureIconGlyph: {
    fontSize: 12,
  },
  featureTitle: {
    fontSize: 9.5,
    fontWeight: '800',
    color: '#0F172A',
    textAlign: 'center',
    lineHeight: 11.5,
  },
  featureSub: {
    fontSize: 8.5,
    fontWeight: '500',
    color: '#64748B',
    textAlign: 'center',
    lineHeight: 10.5,
  },
  promoStripList: {
    gap: 8,
  },
  mobilePromoCard: {
    flexDirection: 'row',
    alignItems: 'center',
    justifyContent: 'space-between',
    gap: 8,
    paddingHorizontal: 11,
    paddingVertical: 8,
    borderRadius: 14,
    borderWidth: 1.5,
    minHeight: 74,
  },
  mobilePromoCopy: {
    flex: 1,
    minWidth: 0,
    alignItems: 'flex-start',
    gap: 2.5,
  },
  mobilePromoBadge: {
    paddingHorizontal: 8,
    paddingVertical: 2,
    borderRadius: 999,
  },
  mobilePromoBadgeText: {
    fontSize: 9,
    fontWeight: '800',
    color: '#FFFFFF',
    lineHeight: 11,
  },
  mobilePromoTitle: {
    fontSize: 13.5,
    fontWeight: '800',
    color: '#0F172A',
    lineHeight: 17,
  },
  mobilePromoSub: {
    fontSize: 10.5,
    color: '#475569',
    lineHeight: 13.5,
    fontWeight: '500',
  },
  mobilePromoRight: {
    flexDirection: 'row',
    alignItems: 'center',
    gap: 6,
    flexShrink: 0,
  },
  mobilePromoMedia: {
    width: 78,
    height: 58,
    borderRadius: 10,
    backgroundColor: '#FFFFFF',
    borderWidth: 1,
    borderColor: 'rgba(15, 23, 42, 0.06)',
    alignItems: 'center',
    justifyContent: 'center',
    overflow: 'hidden',
    padding: 3,
  },
  mobilePromoImg: {
    width: '100%',
    height: '100%',
  },
  mobilePromoArrowCircle: {
    width: 24,
    height: 24,
    borderRadius: 12,
    backgroundColor: '#FFFFFF',
    borderWidth: 1,
    borderColor: '#F1DCE6',
    alignItems: 'center',
    justifyContent: 'center',
  },
  mobilePromoArrowText: {
    fontSize: 12,
    fontWeight: '800',
    color: '#BE185D',
  },
  sectionBlock: {
    gap: 10,
  },
  sectionHeaderRow: {
    flexDirection: 'row',
    alignItems: 'center',
    justifyContent: 'space-between',
    gap: 8,
  },
  sectionTitleAccentWrap: {
    flexDirection: 'row',
    alignItems: 'center',
    gap: 8,
  },
  sectionAccentBar: {
    width: 4,
    height: 20,
    borderRadius: 999,
    backgroundColor: '#BE185D',
  },
  sectionHeadingText: {
    fontSize: 18,
    fontWeight: '900',
    color: '#0F172A',
  },
  viewAllLink: {
    fontSize: 12.5,
    fontWeight: '800',
    color: '#BE185D',
  },
  emptyNoticeText: {
    fontSize: 12.5,
    color: '#64748B',
  },
  catVisualGrid: {
    flexDirection: 'row',
    flexWrap: 'wrap',
    justifyContent: 'space-between',
    rowGap: 10,
  },
  catVisualCard: {
    width: '23.4%',
    backgroundColor: '#FFFFFF',
    borderWidth: 1,
    borderColor: '#F1E6EE',
    borderRadius: 14,
    padding: 6,
    alignItems: 'center',
    gap: 5,
    shadowColor: '#0F172A',
    shadowOpacity: 0.04,
    shadowRadius: 6,
    elevation: 1,
  },
  catVisualCardActive: {
    borderColor: '#BE185D',
    backgroundColor: '#FDF2F8',
    borderWidth: 1.5,
  },
  catVisualImgBox: {
    width: '100%',
    aspectRatio: 1,
    borderRadius: 10,
    backgroundColor: '#F8FAFC',
    borderWidth: 1,
    borderColor: '#F1F5F9',
    alignItems: 'center',
    justifyContent: 'center',
    padding: 4,
    overflow: 'hidden',
  },
  catVisualImg: {
    width: '100%',
    height: '100%',
  },
  catVisualEmoji: {
    fontSize: 28,
  },
  catVisualName: {
    fontSize: 11,
    fontWeight: '700',
    color: '#0F172A',
    textAlign: 'center',
    lineHeight: 14,
  },
  catVisualNameActive: {
    color: '#BE185D',
    fontWeight: '800',
  },
  offersOuterCard: {
    backgroundColor: '#FFFFFF',
    borderWidth: 1.5,
    borderColor: '#FBCFE8',
    borderRadius: 18,
    padding: 13,
    gap: 12,
  },
  offersHeaderRow: {
    flexDirection: 'row',
    alignItems: 'center',
    justifyContent: 'space-between',
    gap: 8,
  },
  offersTitleWrap: {
    flexDirection: 'row',
    alignItems: 'center',
    gap: 8,
    flex: 1,
  },
  offersGiftIcon: {
    width: 30,
    height: 30,
    borderRadius: 9,
    backgroundColor: '#FDF2F8',
    borderWidth: 1,
    borderColor: '#FBCFE8',
    alignItems: 'center',
    justifyContent: 'center',
  },
  offersGiftEmoji: {
    fontSize: 15,
  },
  offersHeadingText: {
    fontSize: 16,
    fontWeight: '900',
    color: '#0F172A',
  },
  offersHeadingBrand: {
    color: '#BE185D',
  },
  welcomeOfferCard: {
    flexDirection: 'row',
    alignItems: 'center',
    gap: 12,
    padding: 12,
    borderRadius: 14,
    backgroundColor: '#FCE7F3',
    borderWidth: 1,
    borderColor: '#F9A8D4',
  },
  welcomeGiftCircle: {
    width: 54,
    height: 54,
    borderRadius: 27,
    backgroundColor: '#FFFFFFCC',
    alignItems: 'center',
    justifyContent: 'center',
  },
  welcomeGiftEmoji: {
    fontSize: 26,
  },
  welcomeOfferCopy: {
    flex: 1,
    alignItems: 'flex-start',
    gap: 4,
  },
  welcomeEyebrow: {
    fontSize: 10.5,
    fontWeight: '900',
    color: '#1E293B',
    letterSpacing: 0.4,
  },
  welcomeTitle: {
    fontSize: 13.5,
    fontWeight: '800',
    color: '#1E293B',
    lineHeight: 19,
  },
  welcomeAmount: {
    fontSize: 17,
    fontWeight: '900',
    color: '#BE185D',
  },
  offerCodeBtn: {
    flexDirection: 'row',
    alignItems: 'center',
    gap: 6,
    backgroundColor: '#9D174D',
    borderRadius: 999,
    paddingHorizontal: 12,
    paddingVertical: 6,
    marginTop: 2,
  },
  offerCodeBtnCopied: {
    backgroundColor: '#15803D',
  },
  offerCodePrefix: {
    fontSize: 11,
    fontWeight: '600',
    color: '#FFFFFF',
    opacity: 0.92,
  },
  offerCodeValue: {
    fontSize: 11.5,
    fontWeight: '900',
    color: '#FFFFFF',
    letterSpacing: 0.5,
  },
  welcomeTerms: {
    fontSize: 10,
    fontWeight: '600',
    color: '#475569',
    marginTop: 2,
  },
  daywisePanel: {
    gap: 8,
  },
  daywisePill: {
    alignSelf: 'flex-start',
    backgroundColor: '#9D174D',
    paddingHorizontal: 12,
    paddingVertical: 5,
    borderRadius: 999,
  },
  daywisePillText: {
    fontSize: 11,
    fontWeight: '800',
    color: '#FFFFFF',
  },
  daywiseRail: {
    gap: 8,
    paddingVertical: 2,
  },
  daywiseCard: {
    width: 106,
    backgroundColor: '#FFFAFB',
    borderWidth: 1,
    borderColor: '#F1E4EB',
    borderRadius: 12,
    overflow: 'hidden',
    paddingBottom: 8,
    justifyContent: 'space-between',
  },
  daywiseCardToday: {
    borderWidth: 2,
    borderColor: '#BE185D',
    backgroundColor: '#FFF5F9',
  },
  daywiseDayTag: {
    flexDirection: 'row',
    alignItems: 'center',
    justifyContent: 'center',
    gap: 4,
    paddingVertical: 4,
    paddingHorizontal: 6,
  },
  daywiseDayText: {
    fontSize: 10.5,
    fontWeight: '800',
  },
  daywiseTodayPill: {
    backgroundColor: '#BE185D',
    paddingHorizontal: 5,
    paddingVertical: 1,
    borderRadius: 999,
  },
  daywiseTodayText: {
    fontSize: 8,
    fontWeight: '900',
    color: '#FFFFFF',
  },
  daywiseTextBody: {
    paddingHorizontal: 6,
    paddingTop: 6,
    paddingBottom: 4,
    alignItems: 'center',
    gap: 3,
  },
  daywiseTitle: {
    fontSize: 11,
    fontWeight: '800',
    color: '#1E293B',
    textAlign: 'center',
    lineHeight: 14,
  },
  daywiseSub: {
    fontSize: 9.5,
    color: '#64748B',
    textAlign: 'center',
    lineHeight: 12,
  },
  daywiseBadgePill: {
    backgroundColor: '#FDF2F8',
    borderWidth: 1,
    borderColor: '#FBCFE8',
    paddingHorizontal: 6,
    paddingVertical: 1.5,
    borderRadius: 999,
    marginTop: 2,
  },
  daywiseBadgeText: {
    fontSize: 9,
    fontWeight: '800',
    color: '#BE185D',
  },
  daywiseThumbBox: {
    width: 66,
    height: 46,
    alignSelf: 'center',
    backgroundColor: '#FFFFFF',
    borderWidth: 1,
    borderColor: '#F1F5F9',
    borderRadius: 8,
    padding: 3,
    overflow: 'hidden',
  },
  daywiseThumbImg: {
    width: '100%',
    height: '100%',
  },
  dealsHeaderRow: {
    flexDirection: 'row',
    alignItems: 'center',
    justifyContent: 'space-between',
    gap: 8,
  },
  dealsTitleWrap: {
    flexDirection: 'row',
    alignItems: 'center',
    flexWrap: 'wrap',
    gap: 8,
    flex: 1,
  },
  countdownBadge: {
    backgroundColor: '#BE185D',
    borderRadius: 999,
    paddingHorizontal: 10,
    paddingVertical: 3.5,
  },
  countdownText: {
    color: '#FFFFFF',
    fontSize: 10.5,
    fontWeight: '800',
  },
  dealsRail: {
    gap: 10,
    paddingVertical: 2,
  },
  dealCard: {
    width: 152,
    backgroundColor: '#FFFFFF',
    borderWidth: 1,
    borderColor: '#ECEFF4',
    borderRadius: 14,
    overflow: 'hidden',
  },
  dealImgBox: {
    height: 112,
    backgroundColor: '#FAFBFD',
    borderBottomWidth: 1,
    borderBottomColor: '#F1F5F9',
    alignItems: 'center',
    justifyContent: 'center',
    padding: 6,
    position: 'relative',
  },
  dealImg: {
    width: '100%',
    height: '100%',
  },
  dealEmoji: {
    fontSize: 34,
  },
  dealDiscountBadge: {
    position: 'absolute',
    top: 6,
    left: 6,
    backgroundColor: '#DC2626',
    borderRadius: 5,
    paddingHorizontal: 6,
    paddingVertical: 2,
  },
  dealDiscountText: {
    color: '#FFFFFF',
    fontSize: 9.5,
    fontWeight: '800',
  },
  dealWishlistBtn: {
    position: 'absolute',
    top: 6,
    right: 6,
    width: 28,
    height: 28,
    borderRadius: 14,
    backgroundColor: '#FFFFFFEB',
    borderWidth: 1,
    borderColor: '#EED6E2',
    alignItems: 'center',
    justifyContent: 'center',
  },
  dealWishlistBtnActive: {
    backgroundColor: '#FFF0F6',
    borderColor: '#D63384',
  },
  dealWishlistIcon: {
    fontSize: 14,
    color: '#8A6D7E',
    lineHeight: 16,
  },
  dealWishlistIconActive: {
    color: '#D63384',
  },
  dealBody: {
    padding: 9,
    gap: 3,
    flex: 1,
  },
  dealBrand: {
    fontSize: 9.5,
    fontWeight: '800',
    color: '#A51655',
    textTransform: 'uppercase',
  },
  dealName: {
    fontSize: 12,
    fontWeight: '700',
    color: '#1E293B',
    lineHeight: 16,
    minHeight: 32,
  },
  dealUnitPill: {
    alignSelf: 'flex-start',
    backgroundColor: '#F8FAFC',
    borderWidth: 1,
    borderColor: '#E2E8F0',
    borderRadius: 6,
    paddingHorizontal: 6,
    paddingVertical: 1.5,
    marginTop: 1,
  },
  dealUnit: {
    fontSize: 9.5,
    color: '#475569',
    fontWeight: '700',
  },
  swatchRow: {
    flexDirection: 'row',
    alignItems: 'center',
    gap: 4,
    marginTop: 3,
    marginBottom: 1,
  },
  swatchDot: {
    width: 11,
    height: 11,
    borderRadius: 6,
    borderWidth: 1,
    borderColor: 'rgba(15,23,42,0.2)',
  },
  swatchMore: {
    fontSize: 9.5,
    fontWeight: '800',
    color: '#64748B',
  },
  stockBadge: {
    alignSelf: 'flex-start',
    paddingHorizontal: 6,
    paddingVertical: 2,
    borderRadius: 999,
    borderWidth: 1,
    marginTop: 3,
  },
  stockBadgeIn: {
    backgroundColor: '#DCFCE7',
    borderColor: '#BBF7D0',
  },
  stockBadgeOut: {
    backgroundColor: '#FEE2E2',
    borderColor: '#FECACA',
  },
  stockBadgeText: {
    fontSize: 8.5,
    fontWeight: '800',
    letterSpacing: 0.3,
  },
  stockBadgeTextIn: {
    color: '#15803D',
  },
  stockBadgeTextOut: {
    color: '#B91C1C',
  },
  dealPriceRow: {
    flexDirection: 'row',
    alignItems: 'baseline',
    gap: 5,
    marginTop: 2,
    marginBottom: 6,
  },
  dealPrice: {
    fontSize: 14.5,
    fontWeight: '900',
    color: '#A51655',
  },
  dealOrigPrice: {
    fontSize: 11,
    color: '#94A3B8',
    textDecorationLine: 'line-through',
  },
  dealAddBtn: {
    marginTop: 'auto',
    backgroundColor: '#BE185D',
    borderRadius: 9,
    paddingVertical: 7,
    alignItems: 'center',
  },
  dealAddBtnDisabled: {
    backgroundColor: '#CBD5E1',
  },
  dealAddText: {
    color: '#FFFFFF',
    fontSize: 11.5,
    fontWeight: '800',
  },
  spotlightsList: {
    gap: 10,
  },
  spotlightCard: {
    borderRadius: 20,
    borderWidth: 1,
    padding: 16,
    flexDirection: 'row',
    alignItems: 'center',
    justifyContent: 'space-between',
    gap: 12,
  },
  spotlightCopy: {
    flex: 1,
    alignItems: 'flex-start',
    gap: 6,
  },
  spotlightBadge: {
    backgroundColor: '#FFFFFFD9',
    borderWidth: 1,
    borderColor: '#F9A8D4',
    borderRadius: 999,
    paddingHorizontal: 9,
    paddingVertical: 3,
  },
  spotlightBadgeText: {
    fontSize: 10,
    fontWeight: '800',
    color: '#9D174D',
    textTransform: 'uppercase',
  },
  spotlightTitle: {
    fontSize: 18,
    fontWeight: '900',
    color: '#0F172A',
    lineHeight: 23,
  },
  spotlightSub: {
    fontSize: 12,
    lineHeight: 17,
    color: '#475569',
    fontWeight: '500',
  },
  spotlightBtn: {
    backgroundColor: '#BE185D',
    borderRadius: 999,
    paddingHorizontal: 14,
    paddingVertical: 8,
    marginTop: 2,
  },
  spotlightBtnText: {
    color: '#FFFFFF',
    fontSize: 12,
    fontWeight: '800',
  },
  spotlightImg: {
    width: 96,
    height: 96,
    borderRadius: 14,
  },
  exploreRowsList: {
    gap: 14,
  },
  explorePanel: {
    backgroundColor: '#FFFFFF',
    borderWidth: 1,
    borderColor: '#F1E6EE',
    borderRadius: 16,
    padding: 10,
    gap: 10,
    shadowColor: '#0F172A',
    shadowOpacity: 0.04,
    shadowRadius: 8,
    elevation: 2,
  },
  exploreBannerRow: {
    flexDirection: 'row',
    alignItems: 'center',
    gap: 10,
    paddingHorizontal: 10,
    paddingVertical: 8,
    borderRadius: 12,
    borderWidth: 1,
  },
  exploreCatVisual: {
    width: 104,
    height: 68,
    borderRadius: 10,
    backgroundColor: '#FFFFFF',
    borderWidth: 1,
    borderColor: 'rgba(190, 24, 93, 0.08)',
    alignItems: 'center',
    justifyContent: 'center',
    padding: 4,
    overflow: 'hidden',
  },
  exploreCatImg: {
    width: '100%',
    height: '100%',
  },
  exploreCatMeta: {
    flex: 1,
    alignItems: 'center',
    gap: 6,
  },
  exploreCatName: {
    fontSize: 13.5,
    fontWeight: '900',
    color: '#0F172A',
    textAlign: 'center',
    textTransform: 'uppercase',
    letterSpacing: 0.3,
  },
  exploreViewAllPill: {
    backgroundColor: '#FFFFFF',
    borderWidth: 1.25,
    borderColor: '#BE185D',
    borderRadius: 999,
    paddingHorizontal: 14,
    paddingVertical: 4,
  },
  exploreViewAllPillText: {
    fontSize: 11.5,
    fontWeight: '800',
    color: '#BE185D',
  },
  geoAeoCard: {
    backgroundColor: '#FFFFFF',
    borderWidth: 1,
    borderColor: '#F1DCE6',
    borderRadius: 16,
    padding: 16,
    gap: 10,
  },
  geoAeoTitle: {
    fontSize: 15.5,
    fontWeight: '900',
    color: '#0F172A',
    lineHeight: 21,
  },
  geoAeoDesc: {
    fontSize: 12.5,
    lineHeight: 18,
    color: '#475569',
  },
  geoMiniGrid: {
    gap: 8,
  },
  geoMiniCard: {
    backgroundColor: '#FDF8FA',
    borderWidth: 1,
    borderColor: '#F5E6EE',
    borderRadius: 10,
    padding: 10,
    gap: 3,
  },
  geoMiniHeading: {
    fontSize: 12.5,
    fontWeight: '800',
    color: '#9D174D',
  },
  geoMiniText: {
    fontSize: 11.5,
    lineHeight: 16,
    color: '#475569',
  },
  geoLinksRow: {
    flexDirection: 'row',
    flexWrap: 'wrap',
    gap: 14,
    paddingTop: 4,
  },
  geoLinkText: {
    fontSize: 12.5,
    fontWeight: '800',
    color: '#A52D55',
  },
});

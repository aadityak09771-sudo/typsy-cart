import { Ionicons, MaterialCommunityIcons } from '@expo/vector-icons';
import { Image as ExpoImage } from 'expo-image';
import React, { useEffect, useRef, useState } from 'react';
import {
  Animated,
  Easing,
  FlatList,
  Image,
  ImageSourcePropType,
  Platform,
  Pressable,
  ScrollView,
  StyleSheet,
  Text,
  View,
} from 'react-native';

import {
  computeGridCardWidth,
  useResponsiveLayout,
} from '@/hooks/use-responsive-layout';
import {
  CatalogProduct,
  Category,
  formatINR,
  optimizeThumbnailUrl,
  resolveMediaUrl,
} from '@/services/catalog';
import {
  HomepageDealProduct,
  HomepagePayload,
  PromoBannerCardData,
} from '@/services/homepage';
import { getCategoryVectorIcon } from '@/utils/category-icons';

type FestiveThemeId = 'christmas' | 'diwali' | 'holi' | 'new_year';

type FestiveThemeConfig = {
  id: FestiveThemeId;
  badgeLabel: string;
  badgeIcon: React.ComponentProps<typeof MaterialCommunityIcons>['name'];
  badgeBg: string;
  particleIcon: React.ComponentProps<typeof MaterialCommunityIcons>['name'];
  accentIcon: React.ComponentProps<typeof MaterialCommunityIcons>['name'];
  backgroundSource: ImageSourcePropType;
  scrimColor: string;
  primaryCtaBg: string;
  secondaryCtaBg: string;
};

const ACTIVE_FESTIVE_THEME: FestiveThemeConfig = {
  id: 'christmas',
  badgeLabel: 'Christmas Special',
  badgeIcon: 'pine-tree',
  badgeBg: '#B91C1C',
  particleIcon: 'snowflake',
  accentIcon: 'gift-outline',
  backgroundSource: require('@/assets/images/christmas-hero-bg.jpg'),
  scrimColor: 'rgba(7, 23, 52, 0.28)',
  primaryCtaBg: '#15803D',
  secondaryCtaBg: '#DC2626',
};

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
  onViewDeals?: () => void;
  onNavigateTarget: (targetUrl: string) => void;
  onOpenProduct: (productId: number, variantId?: number | null) => void;
  onQuickAddDeal: (deal: HomepageDealProduct) => void;
  onToggleDealWishlist: (deal: HomepageDealProduct) => void;
  isWishlisted: (productId: number) => boolean;
  wishlistTogglingIds: Record<number, boolean>;
  storeProducts: CatalogProduct[];
  getProductInCartQty?: (productId: number, variantId?: number | null) => number;
  onChangeQuantity?: (productId: number, variantId: number | null, delta: number) => void;
  cartLoaded?: boolean;
  userName?: string | null;
  onOpenInfoRoute?: (
    route: '/about' | '/contact' | '/faqs' | '/help' | '/track-order'
  ) => void;
};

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
  return `${String(hrs).padStart(2, '0')}h ${String(mins).padStart(2, '0')}m ${String(secs).padStart(2, '0')}s`;
}

const ProductImageWithFallback = React.memo(function ProductImageWithFallback({
  uri,
  style,
}: {
  uri: string;
  style: object;
}) {
  const [failedUri, setFailedUri] = useState('');
  const thumbUri = optimizeThumbnailUrl(uri, 360);
  if (!thumbUri || failedUri === thumbUri) {
    return (
      <Ionicons name="bag-handle-outline" size={26} color="#94A3B8" />
    );
  }
  return (
    <ExpoImage
      source={{ uri: thumbUri }}
      style={style}
      contentFit="contain"
      cachePolicy="memory-disk"
      recyclingKey={thumbUri}
      transition={120}
      onError={() => setFailedUri(thumbUri)}
    />
  );
});

const DealCountdownPill = React.memo(function DealCountdownPill({
  timerMode,
  endDatetime,
}: {
  timerMode: string;
  endDatetime: string | null;
}) {
  const [countdownLabel, setCountdownLabel] = useState(() =>
    computeCountdownLabel(timerMode, endDatetime)
  );

  useEffect(() => {
    const tick = () => {
      setCountdownLabel(computeCountdownLabel(timerMode, endDatetime));
    };
    const refreshId = setTimeout(tick, 0);
    const id = setInterval(tick, 1000);
    return () => {
      clearTimeout(refreshId);
      clearInterval(id);
    };
  }, [timerMode, endDatetime]);

  return (
    <View style={styles.timerPill}>
      <Ionicons name="time-outline" size={12} color="#0F2544" />
      <Text style={styles.timerText}>{countdownLabel}</Text>
    </View>
  );
});

function FestiveCtaButton({
  label,
  icon,
  backgroundColor,
  glowColor,
  onPress,
}: {
  label: string;
  icon: React.ComponentProps<typeof MaterialCommunityIcons>['name'];
  backgroundColor: string;
  glowColor: string;
  onPress: () => void;
}) {
  const [scaleAnim] = useState(() => new Animated.Value(1));
  const [hovered, setHovered] = useState(false);

  const handlePressIn = () => {
    Animated.spring(scaleAnim, {
      toValue: 0.95,
      useNativeDriver: true,
      speed: 40,
      bounciness: 4,
    }).start();
  };

  const handlePressOut = () => {
    Animated.spring(scaleAnim, {
      toValue: 1,
      useNativeDriver: true,
      speed: 32,
      bounciness: 6,
    }).start();
  };

  return (
    <Animated.View style={{ transform: [{ scale: scaleAnim }] }}>
      <Pressable
        onPress={onPress}
        onPressIn={handlePressIn}
        onPressOut={handlePressOut}
        onHoverIn={() => setHovered(true)}
        onHoverOut={() => setHovered(false)}
        style={({ pressed }) => [
          styles.ctaPillBtn,
          {
            backgroundColor,
            shadowColor: glowColor,
            shadowOpacity: pressed || hovered ? 0.65 : 0.42,
            shadowRadius: pressed || hovered ? 12 : 8,
            elevation: pressed || hovered ? 7 : 4,
          },
        ]}
      >
        <MaterialCommunityIcons name={icon} size={14} color="#FFFFFF" />
        <Text style={styles.ctaBtnText}>{label}</Text>
      </Pressable>
    </Animated.View>
  );
}

export const HomepageSections = React.memo(function HomepageSections({
  homepage,
  homepageLoading,
  homepageError,
  onRetryHomepage,
  categories,
  categoriesLoading,
  selectedCategorySlug,
  onSelectCategory,
  onViewAllCategories,
  onViewDeals,
  onNavigateTarget,
  onOpenProduct,
  onQuickAddDeal,
  onToggleDealWishlist,
  isWishlisted,
  wishlistTogglingIds,
  storeProducts,
  getProductInCartQty = () => 0,
  onChangeQuantity = () => undefined,
  cartLoaded = true,
  userName,
}: HomepageSectionsProps) {
  const layout = useResponsiveLayout();
  const [measuredWidth, setMeasuredWidth] = useState(0);
  const fallbackInnerWidth = Math.max(
    220,
    Math.min(layout.width, layout.catalogMaxWidth) - layout.horizontalPadding * 2
  );
  const containerWidth = measuredWidth > 0 ? measuredWidth : fallbackInnerWidth;
  const promoCols = layout.getPromoCols(
    (homepage?.promo_banner_cards ?? []).length,
    containerWidth
  );
  const promoCardWidth = computeGridCardWidth(
    containerWidth,
    promoCols,
    layout.gridGap
  );
  const topCatCols =
    containerWidth < 270
      ? 1
      : layout.topCategoryCols;
  const topCatCardWidth = computeGridCardWidth(
    containerWidth,
    topCatCols,
    layout.gridGap
  );
  const skeletonCatWidth = computeGridCardWidth(
    containerWidth,
    topCatCols,
    layout.gridGap
  );
  const shopCatCardWidth = layout.isSmallPhone ? 74 : layout.isTablet ? 98 : 82;
  const dealCardWidth = layout.carouselCardWidth;
  const dealCardStep = dealCardWidth + layout.gridGap;
  const [snowAnim] = useState(() => new Animated.Value(0));
  const dealsScrollRef = useRef<FlatList<HomepageDealProduct> | null>(null);
  const dealsOffsetRef = useRef(0);
  const dealsPausedRef = useRef(false);
  const dealsResumeTimerRef = useRef<ReturnType<typeof setTimeout> | null>(null);
  const dealsContentWidthRef = useRef(0);
  const dealsViewportWidthRef = useRef(containerWidth);

  useEffect(() => {
    const loop = Animated.loop(
      Animated.timing(snowAnim, {
        toValue: 1,
        duration: 4200,
        easing: Easing.linear,
        useNativeDriver: true,
      })
    );
    loop.start();
    return () => loop.stop();
  }, [snowAnim]);

  const snowDropA = snowAnim.interpolate({
    inputRange: [0, 1],
    outputRange: [-18, 250],
  });
  const snowDropB = snowAnim.interpolate({
    inputRange: [0, 1],
    outputRange: [-34, 260],
  });
  const snowOpacity = snowAnim.interpolate({
    inputRange: [0, 0.12, 0.88, 1],
    outputRange: [0, 0.9, 0.9, 0],
  });

  const dealsMeta = homepage?.todays_deals;
  const dealItems =
    dealsMeta && !dealsMeta.is_expired && Array.isArray(dealsMeta.items)
      ? dealsMeta.items
      : [];
  const dealsList = Array.isArray(dealItems) ? dealItems.slice(0, 10) : [];

  useEffect(() => {
    if (dealsList.length <= 1) {
      return;
    }

    const interval = setInterval(() => {
      if (dealsPausedRef.current || !dealsScrollRef.current) {
        return;
      }
      const maxOffset = Math.max(
        0,
        dealsContentWidthRef.current - dealsViewportWidthRef.current
      );
      if (maxOffset <= 8) {
        return;
      }
      const nextOffset = dealsOffsetRef.current + dealCardStep;
      const targetOffset = nextOffset > maxOffset + 6 ? 0 : nextOffset;
      dealsOffsetRef.current = targetOffset;
      dealsScrollRef.current.scrollToOffset({ offset: targetOffset, animated: true });
    }, 2800);

    return () => {
      clearInterval(interval);
      if (dealsResumeTimerRef.current) {
        clearTimeout(dealsResumeTimerRef.current);
      }
    };
  }, [dealsList.length, dealCardStep]);

  const pauseDealsAutoScroll = () => {
    dealsPausedRef.current = true;
    if (dealsResumeTimerRef.current) {
      clearTimeout(dealsResumeTimerRef.current);
      dealsResumeTimerRef.current = null;
    }
  };

  const scheduleDealsResume = () => {
    if (dealsResumeTimerRef.current) {
      clearTimeout(dealsResumeTimerRef.current);
    }
    dealsResumeTimerRef.current = setTimeout(() => {
      dealsPausedRef.current = false;
    }, 3400);
  };

  if (homepageLoading && !homepage) {
    return (
      <View
        style={styles.container}
        onLayout={(e) => {
          const w = Math.floor(e.nativeEvent.layout.width);
          if (w > 0 && Math.abs(w - measuredWidth) >= 1) {
            setMeasuredWidth(w);
          }
        }}
      >
        <View style={styles.skeletonWelcome} />
        <View style={[styles.skeletonCatGrid, { gap: layout.gridGap }]}>
          {[0, 1, 2, 3].map((idx) => (
            <View
              key={idx}
              style={[styles.skeletonCatBox, { width: skeletonCatWidth }]}
            />
          ))}
        </View>
      </View>
    );
  }

  // Dedicated Admin-Controlled Mobile Welcome Card (NOT desktop website HeroBanner)
  const welcomeCfg = homepage?.mobile_welcome_card ?? {
    visible: true,
    badge_text: "KANPUR'S HYPERLOCAL STORE",
    title: 'Welcome to TipsyCart',
    subtitle: 'Everything you need delivered with ease.',
    cta_text: 'Shop Now',
    cta_link: '/categories/',
    image_url: '',
    bg_color: '#0F2544',
    accent_color: '#F59E0B',
  };

  const promoBannerCards: PromoBannerCardData[] = homepage?.promo_banner_cards ?? [];
  const topCategoryTabs = homepage?.top_categories_tabs ?? [];
  const exploreTopCategories = categories.slice(0, 6);

  const sectionConfig = homepage?.mobile_sections ?? {
    order: [
      'welcome',
      'shop_by_category',
      'todays_deals',
      'promo_cards',
      'explore_categories',
      'category_sections',
    ],
    visibility: {
      welcome: welcomeCfg.visible,
      shop_by_category: true,
      todays_deals: true,
      promo_cards: true,
      explore_categories: true,
      category_sections: true,
    },
  };

  const renderHorizontalProductCard = (deal: HomepageDealProduct) => {
    const wishlisted = isWishlisted(deal.id);
    const busy = Boolean(wishlistTogglingIds[deal.id]);
    const matchedStoreProd = storeProducts.find((p) => p.id === deal.id);
    const maxStock = matchedStoreProd ? matchedStoreProd.stock : 99;
    const inStock = matchedStoreProd
      ? matchedStoreProd.is_available && matchedStoreProd.stock > 0
      : true;
    const qtyInCart = getProductInCartQty(deal.id, null);
    const imgUri = resolveMediaUrl(deal.image_url || matchedStoreProd?.image_url);
    const priceNum = Number(deal.price_raw || deal.price || 0);
    const origNum = Number(deal.original_price_raw || deal.original_price || 0);

    return (
      <Pressable
        key={deal.id}
        style={[styles.dealCard, { width: dealCardWidth }]}
        onPress={() => onOpenProduct(deal.id)}
      >
        <View style={styles.dealImageWrap}>
          <ProductImageWithFallback uri={imgUri} style={styles.dealImage} />
          {deal.discount_percentage > 0 ? (
            <View style={styles.dealDiscountBadge}>
              <Text style={styles.dealDiscountText}>
                {deal.discount_percentage}% OFF
              </Text>
            </View>
          ) : null}
          <Pressable
            style={styles.dealWishlistBtn}
            disabled={busy}
            onPress={() => onToggleDealWishlist(deal)}
            hitSlop={6}
          >
            <Ionicons
              name={wishlisted ? 'heart' : 'heart-outline'}
              size={15}
              color={wishlisted ? '#EF4444' : '#475569'}
            />
          </Pressable>
        </View>

        <Text style={styles.dealName} numberOfLines={2}>
          {deal.name}
        </Text>

        <View style={styles.dealPriceRow}>
          <Text style={styles.dealPrice}>{formatINR(priceNum)}</Text>
          {deal.discount_percentage > 0 && origNum > priceNum ? (
            <Text style={styles.dealOrigPrice}>{formatINR(origNum)}</Text>
          ) : null}
        </View>

        {!inStock ? (
          <View style={styles.outStockBadge}>
            <Text style={styles.outStockText}>OUT OF STOCK</Text>
          </View>
        ) : deal.is_variable ? (
          <Pressable
            style={styles.cardActionBtnOrange}
            onPress={() => onOpenProduct(deal.id)}
          >
            <Text style={styles.cardActionBtnText}>Select Options</Text>
          </Pressable>
        ) : qtyInCart > 0 ? (
          <View style={styles.stepperRow}>
            <Pressable
              style={styles.stepperBtn}
              disabled={!cartLoaded}
              onPress={() => onChangeQuantity(deal.id, null, -1)}
              hitSlop={4}
            >
              <Ionicons name="remove" size={14} color="#FFFFFF" />
            </Pressable>
            <Text style={styles.stepperQtyText}>{qtyInCart}</Text>
            <Pressable
              style={[
                styles.stepperBtn,
                (!cartLoaded || qtyInCart >= maxStock) && styles.dealAddBtnDisabled,
              ]}
              disabled={!cartLoaded || qtyInCart >= maxStock}
              onPress={() => onChangeQuantity(deal.id, null, 1)}
              hitSlop={4}
            >
              <Ionicons name="add" size={14} color="#FFFFFF" />
            </Pressable>
          </View>
        ) : (
          <Pressable
            style={[styles.cardActionBtnNavy, !cartLoaded && styles.dealAddBtnDisabled]}
            disabled={!cartLoaded}
            onPress={() => onQuickAddDeal(deal)}
          >
            <Text style={styles.cardActionBtnText}>Add to Cart</Text>
          </Pressable>
        )}
      </Pressable>
    );
  };

  const renderSection = (key: string) => {
    if (sectionConfig.visibility[key] === false) {
      return null;
    }

    if (key === 'welcome') {
      if (!welcomeCfg.visible) return null;
      const firstName =
        userName?.trim().split(/\s+/)[0] || 'Shopper';
      const isCompactScreen = layout.isSmallPhone;
      const naturalImageHeight = layout.welcomeHeightCap;
      const theme = ACTIVE_FESTIVE_THEME;
      const cardBleedWidth = layout.isTablet
        ? containerWidth
        : containerWidth + layout.horizontalPadding * 2;

      return (
        <View
          key="welcome"
          style={[
            styles.welcomeCard,
            {
              width: cardBleedWidth,
              minHeight: naturalImageHeight,
              marginHorizontal: layout.isTablet ? 0 : -layout.horizontalPadding,
              paddingHorizontal: layout.isTablet ? 22 : layout.horizontalPadding,
              borderRadius: layout.isTablet ? 20 : 0,
              alignSelf: layout.isTablet ? 'center' : 'stretch',
            },
          ]}
        >
          <Image
            source={theme.backgroundSource}
            style={[
              styles.welcomeBgImage,
              { width: cardBleedWidth, height: naturalImageHeight },
            ]}
            resizeMode={layout.isTablet ? 'cover' : 'contain'}
          />
          <View
            style={[styles.welcomeScrim, { backgroundColor: theme.scrimColor }]}
            pointerEvents="none"
          />

          {/* Continuous Snowfall above background, behind interactive content */}
          <View style={styles.snowLayer} pointerEvents="none">
            {[
              { left: '7%', size: 13, color: '#FFFFFF', drop: snowDropA },
              { left: '22%', size: 10, color: '#E0F2FE', drop: snowDropB },
              { left: '39%', size: 14, color: '#FFFFFF', drop: snowDropA },
              { left: '56%', size: 11, color: '#E0F2FE', drop: snowDropB },
              { left: '74%', size: 13, color: '#FFFFFF', drop: snowDropA },
              { left: '89%', size: 10, color: '#E0F2FE', drop: snowDropB },
            ].map((flake, idx) => (
              <Animated.View
                key={idx}
                style={[
                  styles.snowflakeAbs,
                  {
                    left: flake.left as `${number}%`,
                    opacity: snowOpacity,
                    transform: [{ translateY: flake.drop }],
                  },
                ]}
              >
                <MaterialCommunityIcons
                  name={theme.particleIcon}
                  size={flake.size}
                  color={flake.color}
                />
              </Animated.View>
            ))}
          </View>

          <View style={styles.welcomeForeground}>
            <View style={styles.welcomeTopRow}>
              <View
                style={[styles.festiveBadgePill, { backgroundColor: theme.badgeBg }]}
              >
                <MaterialCommunityIcons
                  name={theme.badgeIcon}
                  size={12}
                  color="#FFFFFF"
                />
                <Text style={styles.festiveBadgeText} numberOfLines={1}>
                  {theme.badgeLabel}
                </Text>
              </View>

              <View style={styles.festiveIconsRow}>
                <MaterialCommunityIcons
                  name={theme.accentIcon}
                  size={13}
                  color="#FFFFFF"
                />
                <MaterialCommunityIcons
                  name={theme.particleIcon}
                  size={12}
                  color="#E0F2FE"
                />
              </View>
            </View>

            <View
              style={[
                styles.welcomeContentArea,
                { maxWidth: layout.isTablet ? '58%' : isCompactScreen ? '72%' : '62%' },
              ]}
            >
              <Text
                style={[
                  styles.welcomeMainHeading,
                  isCompactScreen && styles.welcomeMainHeadingCompact,
                  layout.isTablet && { fontSize: 22, lineHeight: 27 },
                ]}
                numberOfLines={2}
                maxFontSizeMultiplier={1.25}
              >
                Welcome Back, {firstName}!
              </Text>

              <Text
                style={[
                  styles.welcomeSubHeadingGreen,
                  isCompactScreen && styles.welcomeSubHeadingGreenCompact,
                ]}
                numberOfLines={1}
                maxFontSizeMultiplier={1.25}
              >
                Your Favourite Shopping Destination
              </Text>

              <Text
                style={[
                  styles.welcomeTagline,
                  isCompactScreen && styles.welcomeTaglineCompact,
                ]}
                numberOfLines={2}
                maxFontSizeMultiplier={1.25}
              >
                Explore groceries, fresh fruits, beauty essentials and amazing deals — all in one place!
              </Text>
            </View>

            <View style={styles.welcomeBtnRow}>
              <FestiveCtaButton
                label="Explore Categories"
                icon="view-grid-outline"
                backgroundColor={theme.primaryCtaBg}
                glowColor="#22C55E"
                onPress={onViewAllCategories}
              />

              <FestiveCtaButton
                label="Grab the Deal"
                icon="fire"
                backgroundColor={theme.secondaryCtaBg}
                glowColor="#EF4444"
                onPress={() => {
                  if (onViewDeals) {
                    onViewDeals();
                  } else {
                    onNavigateTarget('/deals/');
                  }
                }}
              />
            </View>
          </View>
        </View>
      );
    }

    if (key === 'shop_by_category') {
      if (categories.length === 0) {
        return categoriesLoading ? (
          <View key="shop_by_category" style={[styles.skeletonCatGrid, { gap: layout.gridGap }]}>
            {[0, 1, 2, 3].map((idx) => (
              <View key={idx} style={[styles.skeletonCatBox, { width: skeletonCatWidth }]} />
            ))}
          </View>
        ) : null;
      }
      return (
        <View key="shop_by_category" style={styles.sectionBlock}>
          <View style={styles.sectionHeaderRow}>
            <View style={styles.sectionTitleWrap}>
              <Ionicons name="grid" size={15} color="#0F2544" />
              <Text
                style={styles.sectionTitle}
                numberOfLines={2}
                maxFontSizeMultiplier={1.25}
              >
                Shop by Category
              </Text>
            </View>
            <Pressable
              style={styles.viewAllBtn}
              onPress={onViewAllCategories}
              hitSlop={6}
            >
              <Text style={styles.viewAllText} maxFontSizeMultiplier={1.2}>
                View All
              </Text>
              <Ionicons name="chevron-forward" size={14} color="#F97316" />
            </Pressable>
          </View>

          <ScrollView
            horizontal
            showsHorizontalScrollIndicator={false}
            style={{ marginHorizontal: -layout.horizontalPadding }}
            contentContainerStyle={[
              styles.shopCatScroll,
              { paddingHorizontal: layout.horizontalPadding },
            ]}
          >
            {categories.map((cat) => {
              const isSelected =
                selectedCategorySlug.toLowerCase() === cat.slug.toLowerCase();
              const iconName = getCategoryVectorIcon(cat.slug || cat.name);
              const catImg = optimizeThumbnailUrl(cat.image_url, 200);
              return (
                <Pressable
                  key={cat.id}
                  style={[
                    styles.shopCatCard,
                    { width: shopCatCardWidth },
                    isSelected && styles.shopCatCardSelected,
                  ]}
                  onPress={() => onSelectCategory(cat.slug)}
                >
                  <View style={styles.shopCatImgWrap}>
                    {catImg ? (
                      <ExpoImage
                        source={{ uri: catImg }}
                        style={styles.catImage}
                        contentFit="cover"
                        cachePolicy="memory-disk"
                        recyclingKey={catImg}
                        transition={120}
                      />
                    ) : (
                      <MaterialCommunityIcons
                        name={iconName}
                        size={26}
                        color="#0F2544"
                      />
                    )}
                  </View>
                  <Text style={styles.shopCatName} numberOfLines={2}>
                    {cat.name}
                  </Text>
                </Pressable>
              );
            })}
          </ScrollView>
        </View>
      );
    }

    if (key === 'todays_deals') {
      if (dealsList.length === 0) return null;
      return (
        <View key="todays_deals" style={styles.sectionBlock}>
          <View style={styles.sectionHeaderRow}>
            <View style={styles.sectionTitleWrap}>
              <Ionicons name="flash" size={15} color="#F97316" />
              <Text
                style={styles.sectionTitle}
                numberOfLines={2}
                maxFontSizeMultiplier={1.25}
              >
                {dealsMeta?.title || "Today's Deals"}
              </Text>
            </View>
            <DealCountdownPill
              timerMode={dealsMeta?.timer_mode ?? 'daily_midnight'}
              endDatetime={dealsMeta?.end_datetime ?? null}
            />
          </View>

          <FlatList
            ref={dealsScrollRef}
            horizontal
            data={dealsList}
            keyExtractor={(deal) => String(deal.id)}
            renderItem={({ item: deal }) => renderHorizontalProductCard(deal)}
            showsHorizontalScrollIndicator={false}
            style={{ marginHorizontal: -layout.horizontalPadding }}
            contentContainerStyle={[
              styles.dealsScrollContent,
              { paddingHorizontal: layout.horizontalPadding, gap: layout.gridGap },
            ]}
            initialNumToRender={4}
            maxToRenderPerBatch={4}
            windowSize={3}
            removeClippedSubviews={Platform.OS === 'android'}
            scrollEventThrottle={32}
            onLayout={(e) => {
              dealsViewportWidthRef.current = e.nativeEvent.layout.width;
            }}
            onContentSizeChange={(w) => {
              dealsContentWidthRef.current = w;
            }}
            onScroll={(e) => {
              dealsOffsetRef.current = e.nativeEvent.contentOffset.x;
            }}
            onScrollBeginDrag={pauseDealsAutoScroll}
            onScrollEndDrag={scheduleDealsResume}
            onMomentumScrollEnd={scheduleDealsResume}
          />
        </View>
      );
    }

    if (key === 'promo_cards') {
      if (promoBannerCards.length === 0) return null;
      return (
        <View key="promo_cards" style={styles.sectionBlock}>
          <View style={styles.sectionHeaderRow}>
            <View style={styles.sectionTitleWrap}>
              <Ionicons name="sparkles" size={15} color="#F97316" />
              <Text
                style={styles.sectionTitle}
                numberOfLines={2}
                maxFontSizeMultiplier={1.25}
              >
                Featured Highlights
              </Text>
            </View>
          </View>

          <View style={[styles.promoGrid, { gap: layout.gridGap }]}>
            {promoBannerCards.map((card) => {
              const cardImg = optimizeThumbnailUrl(card.image_url, 480);
              const isCool = card.theme === 'sky' || card.theme === 'mint';
              return (
                <Pressable
                  key={card.id}
                  style={[
                    styles.spotlightCard,
                    { width: promoCardWidth },
                    isCool ? styles.spotlightCool : styles.spotlightWarm,
                  ]}
                  onPress={() => onNavigateTarget(card.target_url)}
                >
                  {card.badge_text ? (
                    <View style={styles.spotlightBadge}>
                      <Text
                        style={styles.spotlightBadgeText}
                        numberOfLines={1}
                        maxFontSizeMultiplier={1.2}
                      >
                        {card.badge_text}
                      </Text>
                    </View>
                  ) : null}

                  <Text
                    style={styles.spotlightTitle}
                    numberOfLines={2}
                    maxFontSizeMultiplier={1.25}
                  >
                    {card.title}
                  </Text>
                  {card.subtitle ? (
                    <Text
                      style={styles.spotlightSubtitle}
                      numberOfLines={3}
                      maxFontSizeMultiplier={1.2}
                    >
                      {card.subtitle}
                    </Text>
                  ) : null}

                  <View style={styles.spotlightImageCenter}>
                    {cardImg ? (
                      <ExpoImage
                        source={{ uri: cardImg }}
                        style={styles.spotlightImage}
                        contentFit="contain"
                        cachePolicy="memory-disk"
                        recyclingKey={cardImg}
                        transition={120}
                      />
                    ) : (
                      <Ionicons name="sparkles" size={32} color="#F97316" />
                    )}
                  </View>

                  <View style={styles.spotlightCtaFull}>
                    <Text
                      style={styles.spotlightCtaText}
                      numberOfLines={1}
                      maxFontSizeMultiplier={1.2}
                    >
                      {card.button_text || 'Explore'}
                    </Text>
                    <Ionicons name="arrow-forward" size={12} color="#FFFFFF" />
                  </View>
                </Pressable>
              );
            })}
          </View>
        </View>
      );
    }

    if (key === 'all_categories') {
      return null;
    }

    if (key === 'explore_categories') {
      if (exploreTopCategories.length === 0) return null;
      return (
        <View key="explore_categories" style={styles.sectionBlock}>
          <View style={styles.sectionHeaderRow}>
            <View style={styles.sectionTitleWrap}>
              <Ionicons name="compass-outline" size={16} color="#0F2544" />
              <Text
                style={styles.sectionTitle}
                numberOfLines={2}
                maxFontSizeMultiplier={1.25}
              >
                Explore Our Top Categories
              </Text>
            </View>
            <Pressable
              style={styles.viewAllBtn}
              onPress={onViewAllCategories}
              hitSlop={6}
            >
              <Text style={styles.viewAllText} maxFontSizeMultiplier={1.2}>
                See All
              </Text>
              <Ionicons name="chevron-forward" size={14} color="#F97316" />
            </Pressable>
          </View>

          <View style={[styles.categoryGrid, { gap: layout.gridGap }]}>
            {exploreTopCategories.map((cat) => {
              const iconName = getCategoryVectorIcon(cat.slug || cat.name);
              const catImg = optimizeThumbnailUrl(cat.image_url, 240);
              return (
                <Pressable
                  key={`top-${cat.id}`}
                  style={[styles.catCard, { width: topCatCardWidth }]}
                  onPress={() => onSelectCategory(cat.slug)}
                >
                  <View style={styles.catImageBox}>
                    {catImg ? (
                      <ExpoImage
                        source={{ uri: catImg }}
                        style={styles.catImage}
                        contentFit="cover"
                        cachePolicy="memory-disk"
                        recyclingKey={catImg}
                        transition={120}
                      />
                    ) : (
                      <MaterialCommunityIcons
                        name={iconName}
                        size={24}
                        color="#0F2544"
                      />
                    )}
                  </View>
                  <View style={styles.catTextCol}>
                    <Text
                      style={styles.catCardTitle}
                      numberOfLines={2}
                      maxFontSizeMultiplier={1.2}
                    >
                      {cat.name}
                    </Text>
                    {cat.subcategories.length > 0 ? (
                      <Text
                        style={styles.catSubCount}
                        numberOfLines={1}
                        maxFontSizeMultiplier={1.2}
                      >
                        {cat.subcategories.length} types
                      </Text>
                    ) : null}
                  </View>
                </Pressable>
              );
            })}
          </View>
        </View>
      );
    }

    if (key === 'category_sections') {
      const populatedTabs = topCategoryTabs.filter(
        (tab) => Array.isArray(tab.products) && tab.products.length > 0
      );
      if (populatedTabs.length === 0) return null;
      return (
        <View key="category_sections" style={styles.categorySectionsGroup}>
          {populatedTabs.map((tab) => (
            <View key={tab.id} style={styles.sectionBlock}>
              <View style={styles.sectionHeaderRow}>
                <View style={styles.sectionTitleWrap}>
                  <MaterialCommunityIcons
                    name={getCategoryVectorIcon(tab.slug || tab.name)}
                    size={16}
                    color="#F97316"
                  />
                  <Text
                    style={styles.sectionTitle}
                    numberOfLines={2}
                    maxFontSizeMultiplier={1.25}
                  >
                    {tab.name}
                  </Text>
                </View>
                <Pressable
                  style={styles.viewAllBtn}
                  onPress={() => onSelectCategory(tab.slug)}
                  hitSlop={6}
                >
                  <Text style={styles.viewAllText} maxFontSizeMultiplier={1.2}>
                    See All
                  </Text>
                  <Ionicons name="chevron-forward" size={14} color="#F97316" />
                </Pressable>
              </View>

              <FlatList
                horizontal
                data={tab.products}
                keyExtractor={(deal) => String(deal.id)}
                renderItem={({ item: deal }) => renderHorizontalProductCard(deal)}
                showsHorizontalScrollIndicator={false}
                style={{ marginHorizontal: -layout.horizontalPadding }}
                contentContainerStyle={[
                  styles.dealsScrollContent,
                  { paddingHorizontal: layout.horizontalPadding, gap: layout.gridGap },
                ]}
                initialNumToRender={4}
                maxToRenderPerBatch={4}
                windowSize={3}
                removeClippedSubviews={Platform.OS === 'android'}
              />
            </View>
          ))}
        </View>
      );
    }

    return null;
  };

  return (
    <View
      style={styles.container}
      onLayout={(e) => {
        const w = Math.floor(e.nativeEvent.layout.width);
        if (w > 0 && Math.abs(w - measuredWidth) >= 1) {
          setMeasuredWidth(w);
        }
      }}
    >
      {homepageError && !homepage ? (
        <View style={styles.errorCard}>
          <Text style={styles.errorText}>{homepageError}</Text>
          <Pressable style={styles.retryBtn} onPress={onRetryHomepage}>
            <Text style={styles.retryBtnText}>Retry</Text>
          </Pressable>
        </View>
      ) : null}

      {sectionConfig.order.map(renderSection)}
    </View>
  );
});

const styles = StyleSheet.create({
  container: {
    paddingTop: 10,
    paddingBottom: 14,
    gap: 16,
  },
  categorySectionsGroup: {
    gap: 16,
  },
  skeletonWelcome: {
    height: 104,
    borderRadius: 16,
    backgroundColor: '#E2E8F0',
  },
  skeletonCatGrid: {
    flexDirection: 'row',
    flexWrap: 'wrap',
    justifyContent: 'flex-start',
    gap: 10,
  },
  skeletonCatBox: {
    height: 68,
    borderRadius: 14,
    backgroundColor: '#E2E8F0',
  },
  welcomeCard: {
    marginHorizontal: -14,
    paddingHorizontal: 14,
    paddingVertical: 11,
    backgroundColor: '#06183D',
    overflow: 'hidden',
    position: 'relative',
    justifyContent: 'space-between',
  },
  welcomeBgImage: {
    position: 'absolute',
    bottom: 0,
    left: 0,
  },
  welcomeScrim: {
    ...StyleSheet.absoluteFill,
  },
  snowLayer: {
    ...StyleSheet.absoluteFill,
    zIndex: 1,
    overflow: 'hidden',
  },
  welcomeForeground: {
    zIndex: 2,
    justifyContent: 'space-between',
  },
  snowflakeAbs: {
    position: 'absolute',
    top: 0,
  },
  welcomeTopRow: {
    flexDirection: 'row',
    alignItems: 'center',
    justifyContent: 'space-between',
    marginBottom: 4,
    gap: 8,
  },
  festiveBadgePill: {
    flexDirection: 'row',
    alignItems: 'center',
    gap: 4,
    borderRadius: 999,
    paddingHorizontal: 9,
    paddingVertical: 3.5,
    flexShrink: 1,
    shadowColor: '#000000',
    shadowOpacity: 0.2,
    shadowRadius: 4,
    elevation: 2,
  },
  festiveBadgeText: {
    fontSize: 10.5,
    fontWeight: '800',
    color: '#FFFFFF',
  },
  festiveIconsRow: {
    flexDirection: 'row',
    alignItems: 'center',
    gap: 5,
    backgroundColor: 'rgba(10, 34, 68, 0.45)',
    paddingHorizontal: 8,
    paddingVertical: 3,
    borderRadius: 999,
  },
  welcomeContentArea: {
    marginBottom: 8,
  },
  welcomeMainHeading: {
    fontSize: 18.5,
    lineHeight: 22,
    fontWeight: '900',
    color: '#FFFFFF',
    textShadowColor: 'rgba(6, 20, 48, 0.9)',
    textShadowOffset: { width: 0, height: 1 },
    textShadowRadius: 6,
  },
  welcomeMainHeadingCompact: {
    fontSize: 16,
    lineHeight: 20,
  },
  welcomeSubHeadingGreen: {
    fontSize: 13,
    lineHeight: 17,
    fontWeight: '800',
    color: '#4ADE80',
    marginTop: 2,
    textShadowColor: 'rgba(6, 20, 48, 0.9)',
    textShadowOffset: { width: 0, height: 1 },
    textShadowRadius: 5,
  },
  welcomeSubHeadingGreenCompact: {
    fontSize: 12,
    lineHeight: 15,
  },
  welcomeTagline: {
    fontSize: 11.5,
    fontWeight: '600',
    color: '#F8FAFC',
    marginTop: 3,
    lineHeight: 15.5,
    textShadowColor: 'rgba(6, 20, 48, 0.85)',
    textShadowOffset: { width: 0, height: 1 },
    textShadowRadius: 5,
  },
  welcomeTaglineCompact: {
    fontSize: 10.5,
    lineHeight: 14,
  },
  welcomeBtnRow: {
    flexDirection: 'row',
    flexWrap: 'wrap',
    gap: 8,
  },
  ctaPillBtn: {
    flexDirection: 'row',
    alignItems: 'center',
    justifyContent: 'center',
    gap: 5,
    borderRadius: 999,
    paddingHorizontal: 12,
    paddingVertical: 7,
    shadowColor: '#000000',
    shadowOpacity: 0.22,
    shadowRadius: 5,
    shadowOffset: { width: 0, height: 2 },
    elevation: 3,
  },
  ctaBtnText: {
    fontSize: 11.5,
    fontWeight: '800',
    color: '#FFFFFF',
  },
  errorCard: {
    backgroundColor: '#FEF2F2',
    borderWidth: 1,
    borderColor: '#FECACA',
    borderRadius: 12,
    padding: 12,
    flexDirection: 'row',
    alignItems: 'center',
    justifyContent: 'space-between',
    gap: 10,
  },
  errorText: {
    flex: 1,
    fontSize: 12,
    color: '#B91C1C',
    fontWeight: '600',
  },
  retryBtn: {
    backgroundColor: '#0F2544',
    borderRadius: 8,
    paddingHorizontal: 12,
    paddingVertical: 6,
  },
  retryBtnText: {
    color: '#FFFFFF',
    fontSize: 12,
    fontWeight: '800',
  },
  sectionBlock: {
    gap: 10,
  },
  sectionHeaderRow: {
    flexDirection: 'row',
    alignItems: 'center',
    justifyContent: 'space-between',
    gap: 10,
  },
  sectionTitleWrap: {
    flexDirection: 'row',
    alignItems: 'center',
    gap: 6,
    flex: 1,
    minWidth: 0,
  },
  sectionTitle: {
    flexShrink: 1,
    fontSize: 15.5,
    fontWeight: '900',
    color: '#0F2544',
    letterSpacing: -0.2,
  },
  viewAllBtn: {
    flexDirection: 'row',
    alignItems: 'center',
    gap: 2,
    flexShrink: 0,
  },
  viewAllText: {
    fontSize: 12.5,
    fontWeight: '800',
    color: '#F97316',
  },
  shopCatScroll: {
    paddingHorizontal: 14,
    gap: 10,
  },
  shopCatCard: {
    width: 82,
    backgroundColor: '#FFFFFF',
    borderRadius: 14,
    borderWidth: 1,
    borderColor: '#E2E8F0',
    padding: 6,
    alignItems: 'center',
    gap: 5,
  },
  shopCatCardSelected: {
    borderColor: '#F97316',
    backgroundColor: '#FFF7ED',
  },
  shopCatImgWrap: {
    width: 58,
    height: 58,
    borderRadius: 10,
    backgroundColor: '#F8FAFC',
    alignItems: 'center',
    justifyContent: 'center',
    overflow: 'hidden',
  },
  shopCatName: {
    fontSize: 10.5,
    fontWeight: '800',
    color: '#0F2544',
    textAlign: 'center',
    lineHeight: 13,
  },
  promoGrid: {
    flexDirection: 'row',
    flexWrap: 'wrap',
    justifyContent: 'flex-start',
    alignItems: 'stretch',
    gap: 10,
  },
  spotlightCard: {
    minHeight: 205,
    borderRadius: 16,
    padding: 12,
    justifyContent: 'space-between',
    borderWidth: 1,
    gap: 6,
  },
  spotlightWarm: {
    backgroundColor: '#FFF7ED',
    borderColor: '#FED7AA',
  },
  spotlightCool: {
    backgroundColor: '#EFF6FF',
    borderColor: '#BFDBFE',
  },
  spotlightBadge: {
    alignSelf: 'flex-start',
    backgroundColor: '#F59E0B',
    borderRadius: 6,
    paddingHorizontal: 7,
    paddingVertical: 2,
  },
  spotlightBadgeText: {
    fontSize: 9,
    fontWeight: '900',
    color: '#0F2544',
  },
  spotlightTitle: {
    fontSize: 14.5,
    fontWeight: '900',
    color: '#0F2544',
    lineHeight: 18,
  },
  spotlightSubtitle: {
    fontSize: 11.5,
    fontWeight: '600',
    color: '#475569',
    lineHeight: 15,
  },
  spotlightImageCenter: {
    height: 70,
    alignItems: 'center',
    justifyContent: 'center',
    marginVertical: 2,
  },
  spotlightCtaFull: {
    flexDirection: 'row',
    alignItems: 'center',
    justifyContent: 'center',
    gap: 5,
    backgroundColor: '#0F2544',
    borderRadius: 999,
    paddingHorizontal: 10,
    paddingVertical: 8,
    width: '100%',
    minHeight: 34,
  },
  spotlightCtaText: {
    fontSize: 11,
    fontWeight: '800',
    color: '#FFFFFF',
    flexShrink: 1,
  },
  spotlightImage: {
    width: 68,
    height: 68,
    borderRadius: 10,
  },
  categoryGrid: {
    flexDirection: 'row',
    flexWrap: 'wrap',
    justifyContent: 'flex-start',
    alignItems: 'stretch',
    gap: 10,
  },
  catCard: {
    backgroundColor: '#FFFFFF',
    borderRadius: 14,
    borderWidth: 1,
    borderColor: '#E2E8F0',
    padding: 9,
    flexDirection: 'row',
    alignItems: 'center',
    gap: 10,
  },
  catImageBox: {
    width: 48,
    height: 48,
    borderRadius: 10,
    backgroundColor: '#F8FAFC',
    alignItems: 'center',
    justifyContent: 'center',
    overflow: 'hidden',
    flexShrink: 0,
  },
  catImage: {
    width: '100%',
    height: '100%',
  },
  catIconBadge: {
    position: 'absolute',
    bottom: 2,
    right: 2,
    width: 18,
    height: 18,
    borderRadius: 9,
    backgroundColor: '#0F2544',
    borderWidth: 1,
    borderColor: '#FFFFFF',
    alignItems: 'center',
    justifyContent: 'center',
  },
  catTextCol: {
    flex: 1,
    minWidth: 0,
    gap: 2,
  },
  catCardTitle: {
    fontSize: 12,
    fontWeight: '800',
    color: '#0F2544',
    lineHeight: 15,
  },
  catSubCount: {
    fontSize: 10.5,
    fontWeight: '600',
    color: '#64748B',
  },
  timerPill: {
    flexDirection: 'row',
    alignItems: 'center',
    gap: 4,
    backgroundColor: '#FEF3C7',
    borderWidth: 1,
    borderColor: '#FDE68A',
    borderRadius: 999,
    paddingHorizontal: 9,
    paddingVertical: 3,
  },
  timerText: {
    fontSize: 11,
    fontWeight: '800',
    color: '#0F2544',
  },
  dealsScrollContent: {
    paddingHorizontal: 14,
    gap: 10,
  },
  dealCard: {
    width: 148,
    backgroundColor: '#FFFFFF',
    borderRadius: 14,
    borderWidth: 1,
    borderColor: '#E2E8F0',
    padding: 9,
    justifyContent: 'space-between',
    gap: 6,
  },
  dealImageWrap: {
    height: 94,
    borderRadius: 10,
    backgroundColor: '#F8FAFC',
    alignItems: 'center',
    justifyContent: 'center',
    overflow: 'hidden',
  },
  dealImage: {
    width: '92%',
    height: '92%',
  },
  dealDiscountBadge: {
    position: 'absolute',
    top: 5,
    left: 5,
    backgroundColor: '#F97316',
    borderRadius: 6,
    paddingHorizontal: 6,
    paddingVertical: 2,
  },
  dealDiscountText: {
    color: '#FFFFFF',
    fontSize: 9.5,
    fontWeight: '900',
  },
  dealWishlistBtn: {
    position: 'absolute',
    top: 5,
    right: 5,
    width: 26,
    height: 26,
    borderRadius: 13,
    backgroundColor: 'rgba(255, 255, 255, 0.92)',
    alignItems: 'center',
    justifyContent: 'center',
  },
  dealName: {
    fontSize: 12,
    fontWeight: '700',
    color: '#0F172A',
    lineHeight: 16,
    minHeight: 32,
  },
  dealPriceRow: {
    flexDirection: 'row',
    alignItems: 'center',
    gap: 6,
  },
  dealPrice: {
    fontSize: 13.5,
    fontWeight: '900',
    color: '#0F2544',
  },
  dealOrigPrice: {
    fontSize: 10.5,
    color: '#94A3B8',
    textDecorationLine: 'line-through',
    fontWeight: '600',
  },
  outStockBadge: {
    backgroundColor: '#FEE2E2',
    borderRadius: 8,
    paddingVertical: 6,
    alignItems: 'center',
  },
  outStockText: {
    color: '#991B1B',
    fontSize: 10,
    fontWeight: '800',
  },
  cardActionBtnNavy: {
    backgroundColor: '#0F2544',
    borderRadius: 9,
    paddingVertical: 7,
    alignItems: 'center',
  },
  cardActionBtnOrange: {
    backgroundColor: '#EA580C',
    borderRadius: 9,
    paddingVertical: 7,
    alignItems: 'center',
  },
  cardActionBtnText: {
    color: '#FFFFFF',
    fontSize: 11,
    fontWeight: '800',
  },
  stepperRow: {
    flexDirection: 'row',
    alignItems: 'center',
    justifyContent: 'space-between',
    backgroundColor: '#0F2544',
    borderRadius: 9,
    paddingHorizontal: 4,
    paddingVertical: 3,
  },
  stepperBtn: {
    width: 26,
    height: 24,
    borderRadius: 7,
    backgroundColor: '#F97316',
    alignItems: 'center',
    justifyContent: 'center',
  },
  stepperQtyText: {
    color: '#FFFFFF',
    fontSize: 12.5,
    fontWeight: '900',
  },
  dealAddBtnDisabled: {
    backgroundColor: '#CBD5E1',
  },
});

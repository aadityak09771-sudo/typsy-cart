import React, { useCallback, useEffect, useMemo, useState } from 'react';
import { Image as ExpoImage } from 'expo-image';
import {
  ActivityIndicator,
  Alert,
  BackHandler,
  FlatList,
  Keyboard,
  Platform,
  Pressable,
  RefreshControl,
  ScrollView,
  StatusBar,
  StyleSheet,
  Text,
  useWindowDimensions,
  View,
} from 'react-native';
import { useSafeAreaInsets } from 'react-native-safe-area-context';
import { useFocusEffect, useRouter } from 'expo-router';

import { ProductCardGallery } from '@/components/product-card-gallery';
import { StoreHeader } from '@/components/store-header';
import { useStore } from '@/context/store-context';
import {
  CatalogProduct,
  fetchSearchSuggestions,
  formatINR,
  getProductGalleryImages,
  optimizeThumbnailUrl,
  SearchSuggestionsResponse,
} from '@/services/catalog';
import { HomepageDealProduct, parseStoreTargetUrl } from '@/services/homepage';

const DAYWISE_TAG_COLORS: Record<string, { bg: string; text: string }> = {
  mon: { bg: '#DCFCE7', text: '#166534' },
  tue: { bg: '#FEF9C3', text: '#854D0E' },
  wed: { bg: '#F3E8FF', text: '#6B21A8' },
  thu: { bg: '#FFF7ED', text: '#0F2544' },
  fri: { bg: '#FFEDD5', text: '#9A3412' },
  sat: { bg: '#E0F2FE', text: '#075985' },
  sun: { bg: '#FFE4E6', text: '#9F1239' },
};

function computeCountdownLabel(timerMode: string, endDatetime: string | null): string {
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

const DealsFlashCountdownPill = React.memo(function DealsFlashCountdownPill({
  timerMode,
  endDatetime,
  style,
  textStyle,
}: {
  timerMode: string;
  endDatetime: string | null;
  style: object;
  textStyle: object;
}) {
  const [countdown, setCountdown] = useState(() =>
    computeCountdownLabel(timerMode, endDatetime)
  );

  useEffect(() => {
    const immediate = setTimeout(() => {
      setCountdown(computeCountdownLabel(timerMode, endDatetime));
    }, 0);
    const interval = setInterval(() => {
      setCountdown(computeCountdownLabel(timerMode, endDatetime));
    }, 1000);
    return () => {
      clearTimeout(immediate);
      clearInterval(interval);
    };
  }, [timerMode, endDatetime]);

  return (
    <View style={style}>
      <Text style={textStyle}>Ends {countdown}</Text>
    </View>
  );
});

export default function DealsScreen() {
  const insets = useSafeAreaInsets();
  const { width: screenWidth } = useWindowDimensions();
  const galleryCardWidth = Math.max(120, Math.floor((screenWidth - 28 - 10) / 2 - 20));
  const router = useRouter();
  const {
    homepage,
    homepageLoading,
    refreshHomepage,
    products,
    productsLoading,
    productsError,
    refreshProducts,
    refreshCart,
    cartLoaded,
    addToCart,
    changeQuantity,
    getProductInCartQty,
    isWishlisted,
    toggleWishlist,
    wishlistTogglingIds,
    categories,
  } = useStore();

  const [searchText, setSearchText] = useState('');

  useFocusEffect(
    useCallback(() => {
      const sub = BackHandler.addEventListener('hardwareBackPress', () => {
        router.replace('/(tabs)');
        return true;
      });
      return () => sub.remove();
    }, [router])
  );
  const [suggestions, setSuggestions] = useState<SearchSuggestionsResponse | null>(null);
  const [suggestionsLoading, setSuggestionsLoading] = useState(false);
  const [suggestionsError, setSuggestionsError] = useState('');
  const [refreshing, setRefreshing] = useState(false);
  const [copiedCode, setCopiedCode] = useState(false);

  const timerMode = homepage?.todays_deals?.timer_mode ?? 'daily_midnight';
  const timerEndIso = homepage?.todays_deals?.end_datetime ?? null;

  const trimmedQuery = searchText.trim();
  useEffect(() => {
    if (trimmedQuery.length < 2) {
      const resetTimer = setTimeout(() => {
        setSuggestions(null);
        setSuggestionsLoading(false);
        setSuggestionsError('');
      }, 0);
      return () => clearTimeout(resetTimer);
    }

    let active = true;
    const timer = setTimeout(() => {
      async function loadSuggestions() {
        try {
          setSuggestionsLoading(true);
          setSuggestionsError('');
          const res = await fetchSearchSuggestions(trimmedQuery);
          if (active) setSuggestions(res);
        } catch {
          if (active) setSuggestionsError('Could not load suggestions.');
        } finally {
          if (active) setSuggestionsLoading(false);
        }
      }
      void loadSuggestions();
    }, 300);

    return () => {
      active = false;
      clearTimeout(timer);
    };
  }, [trimmedQuery]);

  const discountedProducts = useMemo(() => {
    return products
      .filter((p) => p.discount_percentage > 0 || p.original_price > p.price)
      .sort((a, b) => b.discount_percentage - a.discount_percentage);
  }, [products]);

  async function handleRefresh() {
    setRefreshing(true);
    try {
      await Promise.all([refreshHomepage(), refreshProducts(), refreshCart()]);
    } finally {
      setRefreshing(false);
    }
  }

  function handleNavigateTarget(rawTarget: string) {
    const parsed = parseStoreTargetUrl(rawTarget);
    if (parsed.type === 'categories') {
      router.push('/(tabs)/explore');
      return;
    }
    if (parsed.type === 'wishlist') {
      router.push('/wishlist');
      return;
    }
    if (parsed.type === 'orders') {
      router.push('/orders');
      return;
    }
    if (parsed.type === 'product') {
      router.push({
        pathname: '/product/[id]',
        params: { id: String(parsed.productId) },
      });
      return;
    }
    router.push({
      pathname: '/(tabs)',
      params: {
        ...(parsed.categorySlug && parsed.categorySlug !== 'all'
          ? { categorySlug: parsed.categorySlug }
          : {}),
        ...(parsed.subcategory ? { subcategory: parsed.subcategory } : {}),
        ...(parsed.searchQuery ? { q: parsed.searchQuery } : {}),
      },
    });
  }

  function buildCatalogAdapterFromDeal(deal: HomepageDealProduct): CatalogProduct {
    const existing = products.find((p) => p.id === deal.id);
    if (existing) return existing;
    const priceNum = Number(deal.price_raw || deal.price || 0);
    const origNum = Math.max(
      priceNum,
      Number(deal.original_price_raw || deal.original_price || priceNum)
    );
    return {
      id: deal.id,
      product_number: '',
      product_type: deal.is_variable ? 'variable' : 'simple',
      is_variable: deal.is_variable,
      name: deal.name,
      description: '',
      category: deal.category,
      subcategory: deal.subcategory,
      category_id: null,
      category_slug: deal.category_slug,
      subcategory_id: null,
      subcategory_slug: deal.subcategory_slug,
      brand: deal.brand,
      image_url: deal.image_url,
      gallery_images: deal.gallery_images,
      unit_type: 'none',
      unit: deal.unit,
      unit_value: deal.unit,
      pack_size: deal.pack_size,
      pieces_count: deal.pieces_count,
      unit_selector_label: 'Select Option',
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
      is_featured: false,
      is_available: deal.in_stock,
      stock: deal.in_stock ? 99 : 0,
      colours: [],
      sizes: [],
      variants: [],
    };
  }

  const firstOrderOffer = homepage?.first_order_offer ?? null;
  const daywiseOffers = homepage?.daywise_offers ?? [];
  const todaysDeals = homepage?.todays_deals;
  const showTodaysDeals =
    Boolean(todaysDeals) && !todaysDeals?.is_expired && (todaysDeals?.items?.length ?? 0) > 0;

  function renderDealGridProduct({ item }: { item: CatalogProduct }) {
    const qtyInCart = getProductInCartQty(item.id, null);
    const wishlisted = isWishlisted(item.id);
    const wishlistBusy = Boolean(wishlistTogglingIds[item.id]);
    const galleryImages = getProductGalleryImages(item);
    const showDiscount = item.original_price > item.price && item.discount_percentage > 0;
    const priceDisplay =
      item.is_variable && item.price_range_display
        ? item.price_range_display
        : formatINR(item.price);
    const inStock = item.is_available && item.stock > 0;
    const openDetail = () =>
      router.push({ pathname: '/product/[id]', params: { id: String(item.id) } });

    return (
      <Pressable
        style={styles.productCard}
        onPress={openDetail}
      >
        <View style={styles.productImgWrap}>
          <ProductCardGallery
            images={galleryImages}
            height={108}
            width={galleryCardWidth}
            fallbackIconSize={28}
            onPress={openDetail}
          />
          {showDiscount ? (
            <View style={styles.discountBadge}>
              <Text style={styles.discountBadgeText}>
                {Math.round(item.discount_percentage)}% OFF
              </Text>
            </View>
          ) : null}
          <Pressable
            style={[styles.wishlistBtn, wishlisted && styles.wishlistBtnActive]}
            disabled={wishlistBusy}
            hitSlop={8}
            onPress={(e) => {
              e.stopPropagation();
              void toggleWishlist(item, null);
            }}
          >
            <Text style={[styles.wishlistIcon, wishlisted && styles.wishlistIconActive]}>
              {wishlisted ? '♥' : '♡'}
            </Text>
          </Pressable>
        </View>

        <Text style={styles.productCat} numberOfLines={1}>
          {item.subcategory || item.category || 'Offer'}
        </Text>
        <Text style={styles.productName} numberOfLines={2}>
          {item.name}
        </Text>

        <View style={styles.priceRow}>
          <Text style={styles.priceText}>{priceDisplay}</Text>
          {showDiscount ? (
            <Text style={styles.origPriceText}>{formatINR(item.original_price)}</Text>
          ) : null}
        </View>

        <View style={[styles.stockPill, inStock ? styles.stockIn : styles.stockOut]}>
          <Text
            style={[
              styles.stockPillText,
              inStock ? styles.stockTextIn : styles.stockTextOut,
            ]}
          >
            {inStock ? 'IN STOCK' : 'OUT OF STOCK'}
          </Text>
        </View>

        {!item.is_variable && inStock && qtyInCart > 0 ? (
          <View style={styles.stepperRow}>
            <Pressable
              style={styles.stepperBtn}
              disabled={!cartLoaded}
              onPress={() => changeQuantity(item.id, null, -1)}
              hitSlop={4}
            >
              <Text style={styles.stepperBtnText}>−</Text>
            </Pressable>
            <Text style={styles.stepperQtyText}>{qtyInCart}</Text>
            <Pressable
              style={[
                styles.stepperBtn,
                (!cartLoaded || qtyInCart >= item.stock) && styles.disabledBtn,
              ]}
              disabled={!cartLoaded || qtyInCart >= item.stock}
              onPress={() => changeQuantity(item.id, null, 1)}
              hitSlop={4}
            >
              <Text style={styles.stepperBtnText}>+</Text>
            </Pressable>
          </View>
        ) : (
          <Pressable
            style={[
              styles.addBtn,
              item.is_variable && styles.optionsBtn,
              (!inStock || (!item.is_variable && !cartLoaded)) && styles.disabledBtn,
            ]}
            disabled={!inStock || (!item.is_variable && !cartLoaded)}
            onPress={() => {
              if (item.is_variable) {
                router.push({ pathname: '/product/[id]', params: { id: String(item.id) } });
              } else {
                addToCart(item, null);
              }
            }}
          >
            <Text style={styles.addBtnText}>
              {!inStock
                ? 'Out of Stock'
                : item.is_variable
                  ? 'Select Options'
                  : 'Add to Cart'}
            </Text>
          </Pressable>
        )}
      </Pressable>
    );
  }

  return (
    <View style={[styles.safeArea, { paddingTop: insets.top }]}>
      <StatusBar barStyle="dark-content" />

      <StoreHeader
        searchValue={searchText}
        onChangeSearch={setSearchText}
        onSubmitSearch={() => {
          Keyboard.dismiss();
          if (trimmedQuery) {
            router.push({ pathname: '/(tabs)', params: { q: trimmedQuery } });
          }
        }}
        suggestions={suggestions}
        suggestionsLoading={suggestionsLoading}
        suggestionsError={suggestionsError}
        onSelectCategory={(catNameOrSlug) => {
          const matched = categories.find(
            (c) =>
              c.slug.toLowerCase() === catNameOrSlug.toLowerCase() ||
              c.name.toLowerCase() === catNameOrSlug.toLowerCase()
          );
          router.push({
            pathname: '/(tabs)',
            params: { categorySlug: matched ? matched.slug : catNameOrSlug },
          });
        }}
        onSelectProduct={(id) =>
          router.push({ pathname: '/product/[id]', params: { id: String(id) } })
        }
        onPressLogo={() => router.push('/(tabs)')}
      />

      <FlatList
        data={discountedProducts}
        keyExtractor={(item) => String(item.id)}
        renderItem={renderDealGridProduct}
        numColumns={2}
        columnWrapperStyle={styles.gridRow}
        contentContainerStyle={styles.listContent}
        showsVerticalScrollIndicator={false}
        initialNumToRender={8}
        maxToRenderPerBatch={8}
        windowSize={5}
        removeClippedSubviews={Platform.OS === 'android'}
        refreshControl={
          <RefreshControl
            refreshing={refreshing}
            onRefresh={() => void handleRefresh()}
            colors={['#0F2544']}
            tintColor="#0F2544"
          />
        }
        ListHeaderComponent={
          <View style={styles.headerSections}>
            <View style={styles.bannerCard}>
              <Text style={styles.bannerKicker}>TIPSYCART DEALS</Text>
              <Text style={styles.bannerTitle}>⚡ Today&apos;s Deals &amp; Offers</Text>
              <Text style={styles.bannerSub}>
                Live store discounts, welcome coupon &amp; day-wise specials
              </Text>
            </View>

            {homepageLoading && !homepage ? (
              <View style={styles.loadingRow}>
                <ActivityIndicator size="small" color="#0F2544" />
                <Text style={styles.loadingText}>Loading live offers...</Text>
              </View>
            ) : null}

            {firstOrderOffer ? (
              <View style={styles.welcomeCard}>
                <View style={styles.welcomeInfo}>
                  <Text style={styles.welcomeEyebrow}>NEW HERE?</Text>
                  <Text style={styles.welcomeTitle}>
                    Get{' '}
                    <Text style={styles.welcomeHighlight}>
                      {firstOrderOffer.discount_type === 'percentage'
                        ? `${firstOrderOffer.discount_amount}% OFF`
                        : `₹${firstOrderOffer.discount_amount} OFF`}
                    </Text>{' '}
                    on First Order
                  </Text>
                  <Pressable
                    style={[styles.codeBtn, copiedCode && styles.codeBtnCopied]}
                    onPress={() => {
                      setCopiedCode(true);
                      Alert.alert(
                        `Welcome Code: ${firstOrderOffer.code}`,
                        `Use "${firstOrderOffer.code}" at checkout (Min order ₹${firstOrderOffer.min_order_amount}).`
                      );
                      setTimeout(() => setCopiedCode(false), 2500);
                    }}
                  >
                    <Text style={styles.codeBtnText}>
                      Use Code: {firstOrderOffer.code}
                    </Text>
                  </Pressable>
                  <Text style={styles.welcomeTerms}>
                    Min Order ₹{firstOrderOffer.min_order_amount} • First order
                  </Text>
                </View>
              </View>
            ) : null}

            {daywiseOffers.length > 0 ? (
              <View style={styles.block}>
                <Text style={styles.blockHeading}>📅 Day-Wise Special Offers</Text>
                <ScrollView
                  horizontal
                  showsHorizontalScrollIndicator={false}
                  contentContainerStyle={styles.horizontalRail}
                >
                  {daywiseOffers.map((offer) => {
                    const colors =
                      DAYWISE_TAG_COLORS[offer.theme_key] ?? DAYWISE_TAG_COLORS.mon;
                    return (
                      <Pressable
                        key={offer.id}
                        style={[
                          styles.dayCard,
                          offer.is_today && styles.dayCardToday,
                        ]}
                        onPress={() => handleNavigateTarget(offer.target_url)}
                      >
                        <View style={[styles.dayTag, { backgroundColor: colors.bg }]}>
                          <Text style={[styles.dayTagText, { color: colors.text }]}>
                            {offer.short_day}
                          </Text>
                        </View>
                        <Text style={styles.dayTitle} numberOfLines={2}>
                          {offer.title}
                        </Text>
                        {offer.badge_text ? (
                          <Text style={styles.dayBadge} numberOfLines={1}>
                            {offer.badge_text}
                          </Text>
                        ) : null}
                      </Pressable>
                    );
                  })}
                </ScrollView>
              </View>
            ) : null}

            {showTodaysDeals && todaysDeals ? (
              <View style={styles.block}>
                <View style={styles.dealsRowHeader}>
                  <Text style={styles.blockHeading}>
                    🔥 {todaysDeals.title || "Today's Flash Deals"}
                  </Text>
                  <DealsFlashCountdownPill
                    timerMode={timerMode}
                    endDatetime={timerEndIso}
                    style={styles.countdownPill}
                    textStyle={styles.countdownText}
                  />
                </View>
                <ScrollView
                  horizontal
                  showsHorizontalScrollIndicator={false}
                  contentContainerStyle={styles.horizontalRail}
                >
                  {todaysDeals.items.map((deal) => {
                    const busyWishlist = Boolean(wishlistTogglingIds[deal.id]);
                    const wishlisted = isWishlisted(deal.id);
                    const variantId =
                      typeof deal.selected_variant_id === 'number'
                        ? deal.selected_variant_id
                        : null;
                    return (
                      <Pressable
                        key={deal.id}
                        style={styles.flashCard}
                        onPress={() =>
                          router.push({
                            pathname: '/product/[id]',
                            params: {
                              id: String(deal.id),
                              ...(variantId != null ? { variantId: String(variantId) } : {}),
                            },
                          })
                        }
                      >
                        <View style={styles.flashImgBox}>
                          {deal.image_url ? (
                            <ExpoImage
                              source={{ uri: optimizeThumbnailUrl(deal.image_url, 320) }}
                              style={styles.flashImg}
                              contentFit="contain"
                              cachePolicy="memory-disk"
                              recyclingKey={deal.image_url}
                              transition={120}
                            />
                          ) : (
                            <Text style={styles.productEmoji}>🛍️</Text>
                          )}
                          {deal.has_discount ? (
                            <View style={styles.discountBadge}>
                              <Text style={styles.discountBadgeText}>
                                {Math.round(deal.discount_percentage)}% OFF
                              </Text>
                            </View>
                          ) : null}
                          <Pressable
                            style={[styles.wishlistBtn, wishlisted && styles.wishlistBtnActive]}
                            disabled={busyWishlist}
                            onPress={(e) => {
                              e.stopPropagation();
                              void toggleWishlist(buildCatalogAdapterFromDeal(deal), null);
                            }}
                          >
                            <Text style={[styles.wishlistIcon, wishlisted && styles.wishlistIconActive]}>
                              {wishlisted ? '♥' : '♡'}
                            </Text>
                          </Pressable>
                        </View>
                        <Text style={styles.productName} numberOfLines={2}>
                          {deal.name}
                        </Text>
                        <View style={styles.priceRow}>
                          <Text style={styles.priceText}>
                            {deal.has_price_range
                              ? `₹${deal.min_price}–₹${deal.max_price}`
                              : `₹${deal.price}`}
                          </Text>
                          {deal.has_discount ? (
                            <Text style={styles.origPriceText}>₹{deal.original_price}</Text>
                          ) : null}
                        </View>
                        <Pressable
                          style={[
                            styles.addBtn,
                            !deal.in_stock && styles.disabledBtn,
                          ]}
                          disabled={!deal.in_stock}
                          onPress={(e) => {
                            e.stopPropagation();
                            if (deal.is_variable) {
                              router.push({
                                pathname: '/product/[id]',
                                params: {
                                  id: String(deal.id),
                                  ...(variantId != null ? { variantId: String(variantId) } : {}),
                                },
                              });
                            } else {
                              addToCart(buildCatalogAdapterFromDeal(deal), null);
                            }
                          }}
                        >
                          <Text style={styles.addBtnText}>
                            {!deal.in_stock
                              ? 'Out of Stock'
                              : deal.is_variable
                                ? 'Select Options'
                                : 'Add to Cart 🛒'}
                          </Text>
                        </Pressable>
                      </Pressable>
                    );
                  })}
                </ScrollView>
              </View>
            ) : null}

            <View style={styles.sectionHeader}>
              <Text style={styles.blockHeading}>Discounted Products</Text>
              <Text style={styles.countText}>{discountedProducts.length} offers</Text>
            </View>
          </View>
        }
        ListEmptyComponent={
          !productsLoading ? (
            <View style={styles.emptyBox}>
              <Text style={styles.emptyText}>
                {productsError || 'No additional discounted products are active right now.'}
              </Text>
              {productsError ? (
                <Pressable
                  style={[styles.addBtn, { paddingHorizontal: 18, marginTop: 10 }]}
                  onPress={() => void refreshProducts()}
                >
                  <Text style={styles.addBtnText}>Retry</Text>
                </Pressable>
              ) : null}
            </View>
          ) : (
            <View style={styles.loadingRow}>
              <ActivityIndicator size="small" color="#0F2544" />
            </View>
          )
        }
      />
    </View>
  );
}

const styles = StyleSheet.create({
  safeArea: {
    flex: 1,
    backgroundColor: '#F8FAFC',
  },
  listContent: {
    paddingHorizontal: 14,
    paddingBottom: 28,
  },
  headerSections: {
    paddingTop: 12,
    gap: 12,
  },
  bannerCard: {
    backgroundColor: '#FFF7ED',
    borderWidth: 1,
    borderColor: '#FED7AA',
    borderRadius: 16,
    paddingHorizontal: 14,
    paddingVertical: 12,
    gap: 3,
  },
  bannerKicker: {
    fontSize: 10,
    fontWeight: '900',
    letterSpacing: 0.9,
    color: '#0F2544',
  },
  bannerTitle: {
    fontSize: 19,
    fontWeight: '900',
    color: '#0F172A',
  },
  bannerSub: {
    fontSize: 12,
    color: '#475569',
    fontWeight: '500',
  },
  loadingRow: {
    flexDirection: 'row',
    alignItems: 'center',
    justifyContent: 'center',
    gap: 8,
    paddingVertical: 16,
  },
  loadingText: {
    fontSize: 12.5,
    color: '#64748B',
    fontWeight: '600',
  },
  welcomeCard: {
    backgroundColor: '#FFFFFF',
    borderWidth: 1.5,
    borderColor: '#FED7AA',
    borderRadius: 16,
    padding: 14,
  },
  welcomeInfo: {
    gap: 5,
    alignItems: 'flex-start',
  },
  welcomeEyebrow: {
    fontSize: 10,
    fontWeight: '900',
    color: '#0F2544',
    letterSpacing: 0.8,
  },
  welcomeTitle: {
    fontSize: 16,
    fontWeight: '900',
    color: '#0F172A',
  },
  welcomeHighlight: {
    color: '#F97316',
  },
  codeBtn: {
    backgroundColor: '#FFF7ED',
    borderWidth: 1,
    borderStyle: 'dashed',
    borderColor: '#0F2544',
    borderRadius: 10,
    paddingHorizontal: 12,
    paddingVertical: 6,
    marginTop: 2,
  },
  codeBtnCopied: {
    backgroundColor: '#DCFCE7',
    borderColor: '#16A34A',
  },
  codeBtnText: {
    fontSize: 12.5,
    fontWeight: '900',
    color: '#0F2544',
  },
  welcomeTerms: {
    fontSize: 11,
    color: '#64748B',
  },
  block: {
    gap: 8,
  },
  dealsRowHeader: {
    flexDirection: 'row',
    alignItems: 'center',
    justifyContent: 'space-between',
    gap: 8,
  },
  blockHeading: {
    fontSize: 16,
    fontWeight: '900',
    color: '#0F172A',
  },
  countdownPill: {
    backgroundColor: '#FFF1F2',
    borderWidth: 1,
    borderColor: '#FECDD3',
    borderRadius: 999,
    paddingHorizontal: 10,
    paddingVertical: 3,
  },
  countdownText: {
    fontSize: 11,
    fontWeight: '800',
    color: '#BE123C',
  },
  horizontalRail: {
    gap: 10,
    paddingVertical: 2,
  },
  dayCard: {
    width: 158,
    backgroundColor: '#FFFFFF',
    borderWidth: 1,
    borderColor: '#E2E8F0',
    borderRadius: 14,
    padding: 10,
    gap: 5,
  },
  dayCardToday: {
    borderColor: '#0F2544',
    borderWidth: 1.5,
    backgroundColor: '#FFF9FC',
  },
  dayTag: {
    alignSelf: 'flex-start',
    paddingHorizontal: 8,
    paddingVertical: 2,
    borderRadius: 999,
  },
  dayTagText: {
    fontSize: 10,
    fontWeight: '900',
  },
  dayTitle: {
    fontSize: 13,
    fontWeight: '800',
    color: '#0F172A',
  },
  dayBadge: {
    fontSize: 10.5,
    fontWeight: '700',
    color: '#0F2544',
  },
  flashCard: {
    width: 156,
    backgroundColor: '#FFFFFF',
    borderWidth: 1,
    borderColor: '#E2E8F0',
    borderRadius: 16,
    padding: 10,
    gap: 5,
  },
  flashImgBox: {
    height: 104,
    borderRadius: 12,
    backgroundColor: '#F8FAFC',
    alignItems: 'center',
    justifyContent: 'center',
    overflow: 'hidden',
  },
  flashImg: {
    width: '100%',
    height: '100%',
  },
  sectionHeader: {
    flexDirection: 'row',
    alignItems: 'center',
    justifyContent: 'space-between',
    marginTop: 4,
    marginBottom: 8,
  },
  countText: {
    fontSize: 12,
    fontWeight: '700',
    color: '#0F2544',
  },
  gridRow: {
    justifyContent: 'space-between',
    gap: 10,
  },
  productCard: {
    width: '48.5%',
    backgroundColor: '#FFFFFF',
    borderRadius: 18,
    padding: 11,
    marginBottom: 12,
    borderWidth: 1,
    borderColor: '#E2E8F0',
    gap: 4,
  },
  productImgWrap: {
    height: 108,
    borderRadius: 13,
    backgroundColor: '#FFF7ED',
    alignItems: 'center',
    justifyContent: 'center',
    marginBottom: 4,
    overflow: 'hidden',
  },
  productImg: {
    width: '100%',
    height: '100%',
  },
  productEmoji: {
    fontSize: 38,
  },
  discountBadge: {
    position: 'absolute',
    top: 6,
    left: 6,
    backgroundColor: '#DC2626',
    borderRadius: 6,
    paddingHorizontal: 6,
    paddingVertical: 2,
  },
  discountBadgeText: {
    color: '#FFFFFF',
    fontSize: 9.5,
    fontWeight: '900',
  },
  wishlistBtn: {
    position: 'absolute',
    top: 6,
    right: 6,
    width: 28,
    height: 28,
    borderRadius: 14,
    backgroundColor: '#FFFFFFEE',
    borderWidth: 1,
    borderColor: '#FED7AA',
    alignItems: 'center',
    justifyContent: 'center',
  },
  wishlistBtnActive: {
    backgroundColor: '#0F2544',
    borderColor: '#0F2544',
  },
  wishlistIcon: {
    fontSize: 14,
    color: '#0F2544',
    fontWeight: '900',
  },
  wishlistIconActive: {
    color: '#FFFFFF',
  },
  productCat: {
    fontSize: 9.5,
    fontWeight: '800',
    color: '#0F2544',
    textTransform: 'uppercase',
  },
  productName: {
    fontSize: 13,
    fontWeight: '800',
    color: '#0F172A',
    minHeight: 34,
  },
  priceRow: {
    flexDirection: 'row',
    alignItems: 'center',
    gap: 6,
    flexWrap: 'wrap',
  },
  priceText: {
    fontSize: 15,
    fontWeight: '900',
    color: '#0F2544',
  },
  origPriceText: {
    fontSize: 11.5,
    color: '#94A3B8',
    textDecorationLine: 'line-through',
    fontWeight: '600',
  },
  stockPill: {
    alignSelf: 'flex-start',
    borderRadius: 6,
    paddingHorizontal: 6,
    paddingVertical: 2,
  },
  stockIn: {
    backgroundColor: '#DCFCE7',
  },
  stockOut: {
    backgroundColor: '#FEE2E2',
  },
  stockPillText: {
    fontSize: 8.5,
    fontWeight: '900',
  },
  stockTextIn: {
    color: '#15803D',
  },
  stockTextOut: {
    color: '#B91C1C',
  },
  addBtn: {
    backgroundColor: '#0F2544',
    borderRadius: 11,
    paddingVertical: 9,
    alignItems: 'center',
    marginTop: 5,
  },
  optionsBtn: {
    backgroundColor: '#0F2544',
  },
  disabledBtn: {
    opacity: 0.45,
  },
  addBtnText: {
    color: '#FFFFFF',
    fontSize: 11,
    fontWeight: '800',
  },
  emptyBox: {
    paddingVertical: 24,
    alignItems: 'center',
  },
  emptyText: {
    fontSize: 13,
    color: '#64748B',
    textAlign: 'center',
  },
  stepperRow: {
    marginTop: 5,
    flexDirection: 'row',
    alignItems: 'center',
    justifyContent: 'space-between',
    backgroundColor: '#0F2544',
    borderRadius: 10,
    paddingHorizontal: 5,
    paddingVertical: 4,
  },
  stepperBtn: {
    width: 28,
    height: 26,
    borderRadius: 7,
    backgroundColor: '#F97316',
    alignItems: 'center',
    justifyContent: 'center',
  },
  stepperBtnText: {
    color: '#FFFFFF',
    fontSize: 15,
    fontWeight: '900',
    lineHeight: 17,
  },
  stepperQtyText: {
    color: '#FFFFFF',
    fontSize: 13,
    fontWeight: '900',
  },
});

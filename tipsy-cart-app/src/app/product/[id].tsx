import React, { useCallback, useEffect, useMemo, useRef, useState } from 'react';
import { Ionicons } from '@expo/vector-icons';
import { Image as ExpoImage } from 'expo-image';
import {
  ActivityIndicator,
  Modal,
  NativeScrollEvent,
  NativeSyntheticEvent,
  ScrollView,
  Share,
  StatusBar,
  StyleSheet,
  Text,
  TouchableOpacity,
  View,
} from 'react-native';
import { useSafeAreaInsets } from 'react-native-safe-area-context';
import { useLocalSearchParams, useRouter } from 'expo-router';

import { SimilarProductsSection } from '@/components/similar-products-section';
import { useStore } from '@/context/store-context';
import { useResponsiveLayout } from '@/hooks/use-responsive-layout';
import { parseApiError } from '@/services/api';
import {
  CatalogProduct,
  fetchSimilarProducts,
  findMatchingVariant,
  formatINR,
  getCachedSimilarProducts,
  getProductGalleryImages,
  getRememberedCatalogProduct,
  ProductVariant,
  searchProducts,
} from '@/services/catalog';

export default function ProductDetailScreen() {
  const insets = useSafeAreaInsets();
  const layout = useResponsiveLayout();
  const screenWidth = layout.width;
  const router = useRouter();
  const params = useLocalSearchParams<{
    id?: string;
    q?: string;
    variantId?: string;
  }>();
  const productId = Number(params.id ?? 0);
  const requestedVariantId = params.variantId ? Number(params.variantId) : null;
  const searchQueryHint = typeof params.q === 'string' ? params.q : '';

  const {
    products,
    productsLoading,
    productsError,
    refreshProducts,
    cartCount,
    addToCart,
    changeQuantity,
    getProductInCartQty,
    isWishlisted,
    toggleWishlist,
    wishlistTogglingIds,
    openCart,
    openCheckout,
  } = useStore();

  const storeProduct = useMemo(
    () =>
      products.find((p) => p.id === productId) ??
      getRememberedCatalogProduct(productId),
    [products, productId]
  );

  const [fallbackProduct, setFallbackProduct] = useState<CatalogProduct | null>(null);
  const [fallbackLoading, setFallbackLoading] = useState(false);

  const mainScrollRef = useRef<React.ComponentRef<typeof ScrollView> | null>(null);
  const [similarItems, setSimilarItems] = useState<CatalogProduct[]>([]);
  const [similarLoading, setSimilarLoading] = useState(false);
  const [similarError, setSimilarError] = useState('');
  const [similarLoadedProductId, setSimilarLoadedProductId] = useState(0);

  useEffect(() => {
    let active = true;
    if (storeProduct || !productId || !searchQueryHint) {
      return;
    }

    async function loadFromSearch() {
      try {
        setFallbackLoading(true);
        const res = await searchProducts(searchQueryHint);
        const match = res.results.find((item) => item.id === productId) ?? null;
        if (active && match) {
          setFallbackProduct(match);
        }
      } catch {
        // Store error/empty state will handle retry cleanly
      } finally {
        if (active) {
          setFallbackLoading(false);
        }
      }
    }

    void loadFromSearch();
    return () => {
      active = false;
    };
  }, [storeProduct, productId, searchQueryHint]);

  const validFallbackProduct =
    fallbackProduct && fallbackProduct.id === productId ? fallbackProduct : null;
  const product = storeProduct ?? validFallbackProduct;

  const activeProductId = product?.id ?? 0;
  const similarReqSeqRef = useRef(0);

  const loadSimilarProducts = useCallback(
    async (targetId: number, force = false) => {
      if (!targetId) {
        return;
      }
      const reqSeq = ++similarReqSeqRef.current;
      if (!force) {
        const cached = getCachedSimilarProducts(targetId);
        if (cached !== null) {
          if (reqSeq !== similarReqSeqRef.current) {
            return;
          }
          setSimilarItems(cached);
          setSimilarLoadedProductId(targetId);
          setSimilarError('');
          setSimilarLoading(false);
          return;
        }
      }
      setSimilarLoading(true);
      setSimilarError('');
      try {
        const list = await fetchSimilarProducts(targetId, { force, limit: 8 });
        if (reqSeq !== similarReqSeqRef.current) {
          return;
        }
        setSimilarItems(list);
        setSimilarLoadedProductId(targetId);
      } catch (error) {
        if (reqSeq !== similarReqSeqRef.current) {
          return;
        }
        const parsed = parseApiError(
          error,
          'Could not load similar products.'
        );
        setSimilarError(parsed.message);
        setSimilarItems([]);
        setSimilarLoadedProductId(targetId);
      } finally {
        if (reqSeq === similarReqSeqRef.current) {
          setSimilarLoading(false);
        }
      }
    },
    []
  );

  useEffect(() => {
    mainScrollRef.current?.scrollTo({ y: 0, animated: false });
  }, [productId]);

  useEffect(() => {
    if (!activeProductId) {
      return;
    }
    const timer = setTimeout(() => {
      void loadSimilarProducts(activeProductId, false);
    }, 0);
    return () => clearTimeout(timer);
  }, [activeProductId, loadSimilarProducts]);

  const [selectedColourId, setSelectedColourId] = useState<number | null>(null);
  const [selectedSizeId, setSelectedSizeId] = useState<number | null>(null);
  const [selectedVariantId, setSelectedVariantId] = useState<number | null>(null);
  const initializedKeyRef = useRef('');

  useEffect(() => {
    if (!product) {
      return;
    }
    const initKey = `${product.id}:${requestedVariantId ?? ''}`;
    if (initializedKeyRef.current === initKey) {
      return;
    }
    initializedKeyRef.current = initKey;
    const timer = setTimeout(() => {
      if (!product.is_variable || product.variants.length === 0) {
        setSelectedColourId(null);
        setSelectedSizeId(null);
        setSelectedVariantId(null);
        return;
      }

      const preferredByParam =
        requestedVariantId && Number.isInteger(requestedVariantId)
          ? product.variants.find((v) => v.id === requestedVariantId) ?? null
          : null;

      const firstPreferred =
        preferredByParam ??
        product.variants.find((v) => v.is_available && v.stock > 0) ??
        product.variants[0];

      setSelectedColourId(firstPreferred?.colour_id ?? product.colours[0]?.id ?? null);
      setSelectedSizeId(firstPreferred?.size_id ?? product.sizes[0]?.id ?? null);
      setSelectedVariantId(firstPreferred?.id ?? null);
    }, 0);
    return () => clearTimeout(timer);
  }, [product, requestedVariantId]);

  const selectedVariant: ProductVariant | null = useMemo(() => {
    if (!product || !product.is_variable || product.variants.length === 0) {
      return null;
    }
    if (product.colours.length === 0 && product.sizes.length === 0 && selectedVariantId !== null) {
      return (
        product.variants.find((v) => v.id === selectedVariantId) ??
        product.variants[0] ??
        null
      );
    }
    return findMatchingVariant(product, selectedColourId, selectedSizeId);
  }, [product, selectedColourId, selectedSizeId, selectedVariantId]);

  const galleryImages = useMemo(() => {
    if (!product) {
      return [];
    }
    return getProductGalleryImages(product, selectedVariant);
  }, [product, selectedVariant]);

  const galleryScrollRef = useRef<React.ComponentRef<typeof ScrollView> | null>(
    null
  );
  const contentContainerMaxWidth = Math.min(screenWidth, layout.catalogMaxWidth);
  const isSplitDetail = layout.productDetailSplit;
  const heroStageWidth = isSplitDetail
    ? Math.floor((contentContainerMaxWidth - 40 - 20) * 0.46)
    : screenWidth;
  const heroHeight = isSplitDetail
    ? Math.min(420, Math.max(280, Math.round(heroStageWidth * 0.92)))
    : Math.min(340, Math.round(screenWidth * 0.82));

  const selectedVariantKey = `${product?.id ?? 0}:${selectedVariant?.id ?? 'none'}`;
  const [imageSelection, setImageSelection] = useState({
    key: '',
    index: 0,
  });
  const activeImageIndex =
    imageSelection.key === selectedVariantKey ? imageSelection.index : 0;
  const [qtySelection, setQtySelection] = useState({
    key: '',
    qty: 1,
  });
  const [lightboxOpen, setLightboxOpen] = useState(false);

  const prevVariantKeyRef = useRef(selectedVariantKey);
  const activeImageIndexRef = useRef(activeImageIndex);

  useEffect(() => {
    activeImageIndexRef.current = activeImageIndex;
  }, [activeImageIndex]);

  useEffect(() => {
    if (prevVariantKeyRef.current !== selectedVariantKey) {
      prevVariantKeyRef.current = selectedVariantKey;
      galleryScrollRef.current?.scrollTo({ x: 0, animated: false });
      return;
    }
    if (heroStageWidth > 0 && galleryImages.length > 1) {
      const targetIndex = Math.max(
        0,
        Math.min(galleryImages.length - 1, activeImageIndexRef.current)
      );
      const frame = requestAnimationFrame(() => {
        galleryScrollRef.current?.scrollTo({
          x: targetIndex * heroStageWidth,
          animated: false,
        });
      });
      return () => cancelAnimationFrame(frame);
    }
  }, [selectedVariantKey, heroStageWidth, galleryImages.length]);

  const handleGalleryScrollEnd = (
    event: NativeSyntheticEvent<NativeScrollEvent>
  ) => {
    if (heroStageWidth <= 0 || galleryImages.length <= 1) {
      return;
    }
    const offsetX = event.nativeEvent.contentOffset.x;
    const nextIndex = Math.max(
      0,
      Math.min(galleryImages.length - 1, Math.round(offsetX / heroStageWidth))
    );
    setImageSelection({ key: selectedVariantKey, index: nextIndex });
  };

  if (!product && (productsLoading || fallbackLoading)) {
    return (
      <View style={[styles.safeArea, { paddingTop: insets.top }]}>
        <StatusBar barStyle="dark-content" />
        <View style={styles.header}>
          <View style={[styles.headerInner, { maxWidth: layout.catalogMaxWidth }]}>
            <TouchableOpacity style={styles.iconBtn} onPress={() => router.back()}>
              <Text style={styles.iconBtnText}>‹</Text>
            </TouchableOpacity>
            <Text style={styles.headerTitle} numberOfLines={1}>Product Details</Text>
            <View style={styles.headerRightSpacer} />
          </View>
        </View>
        <View style={styles.centerBox}>
          <ActivityIndicator size="large" color="#0F2544" />
          <Text style={styles.stateTitle}>Loading product...</Text>
        </View>
      </View>
    );
  }

  if (!product) {
    return (
      <View style={[styles.safeArea, { paddingTop: insets.top }]}>
        <StatusBar barStyle="dark-content" />
        <View style={styles.header}>
          <View style={[styles.headerInner, { maxWidth: layout.catalogMaxWidth }]}>
            <TouchableOpacity style={styles.iconBtn} onPress={() => router.back()}>
              <Text style={styles.iconBtnText}>‹</Text>
            </TouchableOpacity>
            <Text style={styles.headerTitle} numberOfLines={1}>Product Details</Text>
            <View style={styles.headerRightSpacer} />
          </View>
        </View>
        <View style={styles.centerBox}>
          <Text style={styles.stateEmoji}>📦</Text>
          <Text style={styles.stateTitle}>
            {productsError ? 'Could not load product' : 'Product not found'}
          </Text>
          <Text style={styles.stateText}>
            {productsError || 'This product is not available in the catalog.'}
          </Text>
          <View style={styles.stateActions}>
            {productsError ? (
              <TouchableOpacity
                style={styles.primaryBtn}
                onPress={() => void refreshProducts()}
              >
                <Text style={styles.primaryBtnText}>Retry</Text>
              </TouchableOpacity>
            ) : null}
            <TouchableOpacity style={styles.secondaryBtn} onPress={() => router.back()}>
              <Text style={styles.secondaryBtnText}>Go Back</Text>
            </TouchableOpacity>
          </View>
        </View>
      </View>
    );
  }

  const activePrice = selectedVariant ? selectedVariant.price : product.price;
  const activeOriginalPrice = selectedVariant
    ? selectedVariant.original_price
    : product.original_price;
  const activeDiscountPct = selectedVariant
    ? selectedVariant.discount_percentage
    : product.discount_percentage;
  const activeSavings = selectedVariant
    ? selectedVariant.savings_amount
    : product.savings_amount;
  const activeStock = selectedVariant ? selectedVariant.stock : product.stock;
  const activeAvailable = selectedVariant
    ? selectedVariant.is_available && selectedVariant.stock > 0
    : product.is_available && product.stock > 0;

  const showDiscount =
    activeOriginalPrice > activePrice && activeDiscountPct > 0;
  const activeSku = selectedVariant?.sku || product.product_number;
  const activeVariantId = selectedVariant ? selectedVariant.id : null;
  const inCartQty = getProductInCartQty(product.id, activeVariantId);
  const wishlisted = isWishlisted(product.id, activeVariantId);
  const wishlistToggling = Boolean(wishlistTogglingIds[product.id]);
  const maxSelectableQty = Math.max(1, activeStock);
  const selectedQty =
    qtySelection.key === selectedVariantKey
      ? Math.max(1, Math.min(maxSelectableQty, qtySelection.qty))
      : 1;

  const updateSelectedQty = (delta: number) => {
    const next = Math.max(1, Math.min(maxSelectableQty, selectedQty + delta));
    setQtySelection({ key: selectedVariantKey, qty: next });
  };

  const handleShareProduct = async () => {
    try {
      const shareUrl = `https://tipsycart.in/product/${product.id}/`;
      const unitHint = product.pack_size ? ` (${product.pack_size})` : '';
      await Share.share({
        title: product.name,
        message: `${product.name}${unitHint} — Only ${formatINR(activePrice)} on TipsyCart!\n${shareUrl}`,
        url: shareUrl,
      });
    } catch {
      // Share sheet dismissed cleanly
    }
  };

  const handleGoToCheckout = () => {
    if (inCartQty === 0 && activeAvailable) {
      const added = addToCart(product, selectedVariant, selectedQty);
      if (!added) {
        return;
      }
    }
    openCheckout();
  };

  const specRows: { label: string; value: string }[] = [
    product.brand ? { label: 'Brand', value: product.brand } : null,
    activeSku ? { label: 'SKU / Code', value: activeSku } : null,
    product.barcode ? { label: 'Barcode / EAN', value: product.barcode } : null,
    product.pack_size
      ? { label: 'Pack Size / Net Quantity', value: product.pack_size }
      : null,
    product.pieces_count
      ? { label: 'Units / Pieces', value: `${product.pieces_count} pcs` }
      : null,
  ].filter((row): row is { label: string; value: string } => row !== null);

  const foodInfo = product.food_info?.has_data ? product.food_info : null;
  const foodRows: { label: string; value: string }[] = foodInfo
    ? [
        foodInfo.ingredients
          ? { label: 'Ingredients', value: foodInfo.ingredients }
          : null,
        foodInfo.allergen_info
          ? { label: 'Allergens', value: foodInfo.allergen_info }
          : null,
        foodInfo.storage_instructions
          ? { label: 'Storage', value: foodInfo.storage_instructions }
          : null,
        foodInfo.manufacture_date
          ? { label: 'Mfg. Date', value: foodInfo.manufacture_date }
          : null,
        foodInfo.best_before_info
          ? { label: 'Best Before', value: foodInfo.best_before_info }
          : null,
        foodInfo.manufacturer_packer_details
          ? {
              label: 'Manufacturer / Packer',
              value: foodInfo.manufacturer_packer_details,
            }
          : null,
        foodInfo.fssai_license_number
          ? { label: 'FSSAI Licence No.', value: foodInfo.fssai_license_number }
          : null,
      ].filter((row): row is { label: string; value: string } => row !== null)
    : [];

  const showDirectVariantChips =
    product.is_variable &&
    product.colours.length === 0 &&
    product.sizes.length === 0 &&
    product.variants.length > 0;

  const isColourAvailable = (colourId: number) => {
    if (!product.is_variable || product.variants.length === 0) {
      return true;
    }
    return product.variants.some(
      (v) => v.colour_id === colourId && v.is_available && v.stock > 0
    );
  };

  const isSizeAvailable = (sizeId: number) => {
    if (!product.is_variable || product.variants.length === 0) {
      return true;
    }
    if (product.colours.length > 0 && selectedColourId !== null) {
      const hasColourBoundVariants = product.variants.some(
        (v) => v.colour_id !== null
      );
      if (hasColourBoundVariants) {
        return product.variants.some(
          (v) =>
            v.colour_id === selectedColourId &&
            v.size_id === sizeId &&
            v.is_available &&
            v.stock > 0
        );
      }
    }
    return product.variants.some(
      (v) => v.size_id === sizeId && v.is_available && v.stock > 0
    );
  };

  const handleSelectColour = (colourId: number) => {
    setSelectedColourId(colourId);
    if (product.sizes.length > 0 && product.variants.length > 0) {
      const currentComboOk = product.variants.some(
        (v) =>
          v.colour_id === colourId &&
          v.size_id === selectedSizeId &&
          v.is_available &&
          v.stock > 0
      );
      if (!currentComboOk) {
        const firstValid = product.variants.find(
          (v) =>
            v.colour_id === colourId &&
            v.size_id !== null &&
            v.is_available &&
            v.stock > 0
        );
        if (firstValid && firstValid.size_id !== null) {
          setSelectedSizeId(firstValid.size_id);
        }
      }
    }
  };

  return (
    <View style={[styles.safeArea, { paddingTop: insets.top }]}>
      <StatusBar barStyle="dark-content" />

      <View style={styles.header}>
        <View style={[styles.headerInner, { maxWidth: layout.catalogMaxWidth }]}>
          <TouchableOpacity
            style={styles.iconBtn}
            onPress={() => router.back()}
            activeOpacity={0.85}
          >
            <Text style={styles.iconBtnText}>‹</Text>
          </TouchableOpacity>
          <Text style={styles.headerTitle} numberOfLines={1}>
            {product.category || 'Product Details'}
          </Text>
          <TouchableOpacity
            style={styles.cartHeaderBtn}
            onPress={openCart}
            activeOpacity={0.85}
          >
            <Text style={styles.cartHeaderText} maxFontSizeMultiplier={1.25}>
              🛒 Cart{cartCount > 0 ? ` (${cartCount})` : ''}
            </Text>
          </TouchableOpacity>
        </View>
      </View>

      <ScrollView
        ref={mainScrollRef}
        style={styles.scroll}
        contentContainerStyle={[
          styles.scrollContent,
          isSplitDetail && {
            maxWidth: layout.catalogMaxWidth,
            width: '100%',
            alignSelf: 'center',
            paddingHorizontal: 20,
            paddingTop: 18,
          },
        ]}
        showsVerticalScrollIndicator={false}
      >
        <View style={isSplitDetail ? styles.splitLayoutRow : undefined}>
          <View style={isSplitDetail ? { width: heroStageWidth } : undefined}>
            <View
              style={[
                styles.galleryCard,
                { width: heroStageWidth, height: heroHeight },
                isSplitDetail && styles.galleryCardSplit,
              ]}
            >
              {galleryImages.length > 1 ? (
                <ScrollView
                  ref={galleryScrollRef}
                  horizontal
                  pagingEnabled
                  showsHorizontalScrollIndicator={false}
                  scrollEventThrottle={16}
                  onMomentumScrollEnd={handleGalleryScrollEnd}
                  style={{ width: heroStageWidth, height: heroHeight }}
                >
                  {galleryImages.map((uri, idx) => (
                    <TouchableOpacity
                      key={`${uri}-${idx}`}
                      style={[
                        styles.heroSlide,
                        { width: heroStageWidth, height: heroHeight },
                      ]}
                      activeOpacity={0.95}
                      onPress={() => setLightboxOpen(true)}
                    >
                      <ExpoImage
                        source={{ uri }}
                        style={styles.heroImage}
                        contentFit="contain"
                        cachePolicy="memory-disk"
                        recyclingKey={uri}
                      />
                    </TouchableOpacity>
                  ))}
                </ScrollView>
              ) : galleryImages.length === 1 ? (
                <TouchableOpacity
                  style={{ width: '100%', height: '100%' }}
                  activeOpacity={0.95}
                  onPress={() => setLightboxOpen(true)}
                >
                  <ExpoImage
                    source={{ uri: galleryImages[0] }}
                    style={styles.heroImage}
                    contentFit="contain"
                    cachePolicy="memory-disk"
                    recyclingKey={galleryImages[0]}
                  />
                </TouchableOpacity>
              ) : (
                <View style={styles.heroPlaceholder}>
                  <Ionicons name="bag-handle-outline" size={52} color="#94A3B8" />
                </View>
              )}

              {showDiscount ? (
                <View style={styles.discountFloatingBadge}>
                  <Text style={styles.discountFloatingText} maxFontSizeMultiplier={1.2}>
                    {Math.round(activeDiscountPct)}% OFF
                  </Text>
                </View>
              ) : null}

              <TouchableOpacity
                style={[
                  styles.wishlistFloatingBtn,
                  wishlisted && styles.wishlistFloatingBtnActive,
                ]}
                onPress={() => void toggleWishlist(product, selectedVariant)}
                disabled={wishlistToggling}
                activeOpacity={0.85}
              >
                <Text
                  style={[
                    styles.wishlistFloatingIcon,
                    wishlisted && styles.wishlistFloatingIconActive,
                  ]}
                >
                  {wishlisted ? '♥' : '♡'}
                </Text>
              </TouchableOpacity>

              {galleryImages.length > 1 ? (
                <>
                  <View style={styles.heroDotsRow} pointerEvents="none">
                    {galleryImages.map((_, idx) => (
                      <View
                        key={idx}
                        style={[
                          styles.heroDot,
                          idx === activeImageIndex && styles.heroDotActive,
                        ]}
                      />
                    ))}
                  </View>
                  <View style={styles.heroCounterPill} pointerEvents="none">
                    <Text style={styles.heroCounterText}>
                      {activeImageIndex + 1}/{galleryImages.length}
                    </Text>
                  </View>
                </>
              ) : null}
            </View>

            {galleryImages.length > 1 ? (
              <ScrollView
                horizontal
                showsHorizontalScrollIndicator={false}
                contentContainerStyle={[
                  styles.thumbRow,
                  isSplitDetail && styles.thumbRowSplit,
                ]}
              >
                {galleryImages.map((uri, index) => {
                  const selected = index === activeImageIndex;
                  return (
                    <TouchableOpacity
                      key={`${uri}-${index}`}
                      style={[styles.thumbItem, selected && styles.thumbItemSelected]}
                      onPress={() => {
                        setImageSelection({ key: selectedVariantKey, index });
                        galleryScrollRef.current?.scrollTo({
                          x: index * heroStageWidth,
                          animated: true,
                        });
                      }}
                      activeOpacity={0.85}
                    >
                      <ExpoImage
                        source={{ uri }}
                        style={styles.thumbImage}
                        contentFit="cover"
                        cachePolicy="memory-disk"
                        recyclingKey={uri}
                      />
                    </TouchableOpacity>
                  );
                })}
              </ScrollView>
            ) : null}
          </View>

          <View
            style={[
              styles.detailsBody,
              isSplitDetail && styles.detailsBodySplit,
            ]}
          >
          <View style={styles.metaTopRow}>
            {product.brand ? (
              <View style={styles.brandBadge}>
                <Text style={styles.brandBadgeText}>{product.brand}</Text>
              </View>
            ) : null}
            <Text style={styles.breadcrumbText} numberOfLines={1}>
              {product.category}
              {product.subcategory ? ` • ${product.subcategory}` : ''}
            </Text>
          </View>

          <Text style={styles.productTitle}>{product.name}</Text>

          {(product.pack_size || product.pieces_count || activeSku) ? (
            <View style={styles.specLine}>
              {product.pack_size ? (
                <Text style={styles.specPill}>{product.pack_size}</Text>
              ) : null}
              {product.pieces_count ? (
                <Text style={styles.specPill}>{product.pieces_count} pcs</Text>
              ) : null}
              {activeSku ? (
                <Text style={styles.skuText}>SKU: {activeSku}</Text>
              ) : null}
            </View>
          ) : null}

          <View style={styles.priceCard}>
            <View style={styles.priceRow}>
              <Text style={styles.priceValue}>{formatINR(activePrice)}</Text>
              {showDiscount ? (
                <Text style={styles.originalPriceValue}>
                  {formatINR(activeOriginalPrice)}
                </Text>
              ) : null}
              {showDiscount ? (
                <View style={styles.saveBadge}>
                  <Text style={styles.saveBadgeText}>
                    Save {formatINR(activeSavings)}
                  </Text>
                </View>
              ) : null}
            </View>

            {product.is_variable && product.price_range_display && !selectedVariant ? (
              <Text style={styles.rangeHint}>
                Range: {product.price_range_display}
              </Text>
            ) : null}

            <View
              style={[
                styles.stockBanner,
                activeAvailable
                  ? activeStock <= 5
                    ? styles.stockLowBanner
                    : styles.stockOkBanner
                  : styles.stockOutBanner,
              ]}
            >
              <Text
                style={[
                  styles.stockBannerText,
                  activeAvailable
                    ? activeStock <= 5
                      ? styles.stockLowText
                      : styles.stockOkText
                    : styles.stockOutText,
                ]}
              >
                {activeAvailable
                  ? activeStock <= 5
                    ? `Only ${activeStock} left in stock`
                    : `In Stock (${activeStock} available)`
                  : 'Currently Out of Stock'}
              </Text>
            </View>
          </View>

          {product.colours.length > 0 ? (
            <View style={styles.selectorSection}>
              <Text style={styles.selectorTitle}>
                Colour
                {selectedVariant?.colour_name
                  ? `: ${selectedVariant.colour_name}`
                  : ''}
              </Text>
              <View style={styles.optionWrap}>
                {product.colours.map((colour) => {
                  const selected = colour.id === selectedColourId;
                  const available = isColourAvailable(colour.id);
                  return (
                    <TouchableOpacity
                      key={colour.id}
                      style={[
                        styles.colourChip,
                        selected && styles.optionChipSelected,
                        !available && styles.optionChipDisabled,
                      ]}
                      disabled={!available}
                      onPress={() => handleSelectColour(colour.id)}
                      activeOpacity={0.85}
                    >
                      {colour.color_code ? (
                        <View
                          style={[
                            styles.colourDot,
                            { backgroundColor: colour.color_code },
                          ]}
                        />
                      ) : null}
                      <Text
                        style={[
                          styles.optionChipText,
                          selected && styles.optionChipTextSelected,
                          !available && styles.optionChipTextDisabled,
                        ]}
                      >
                        {colour.name}
                      </Text>
                    </TouchableOpacity>
                  );
                })}
              </View>
            </View>
          ) : null}

          {product.sizes.length > 0 ? (
            <View style={styles.selectorSection}>
              <Text style={styles.selectorTitle}>
                {product.unit_selector_label || 'Size / Pack'}
                {selectedVariant?.size_name
                  ? `: ${selectedVariant.size_name}`
                  : ''}
              </Text>
              <View style={styles.optionWrap}>
                {product.sizes.map((size) => {
                  const selected = size.id === selectedSizeId;
                  const available = isSizeAvailable(size.id);
                  return (
                    <TouchableOpacity
                      key={size.id}
                      style={[
                        styles.optionChip,
                        selected && styles.optionChipSelected,
                        !available && styles.optionChipDisabled,
                      ]}
                      disabled={!available}
                      onPress={() => setSelectedSizeId(size.id)}
                      activeOpacity={0.85}
                    >
                      <Text
                        style={[
                          styles.optionChipText,
                          selected && styles.optionChipTextSelected,
                          !available && styles.optionChipTextDisabled,
                        ]}
                      >
                        {size.name}
                      </Text>
                    </TouchableOpacity>
                  );
                })}
              </View>
            </View>
          ) : null}

          {showDirectVariantChips ? (
            <View style={styles.selectorSection}>
              <Text style={styles.selectorTitle}>
                {product.unit_selector_label || 'Select Option'}
              </Text>
              <View style={styles.optionWrap}>
                {product.variants.map((variant) => {
                  const selected = selectedVariant?.id === variant.id;
                  const available = variant.is_available && variant.stock > 0;
                  const label =
                    variant.variant_name ||
                    variant.title ||
                    [variant.unit_value, variant.unit].filter(Boolean).join(' ') ||
                    `Option #${variant.id}`;
                  return (
                    <TouchableOpacity
                      key={variant.id}
                      style={[
                        styles.optionChip,
                        selected && styles.optionChipSelected,
                        !available && styles.optionChipDisabled,
                      ]}
                      disabled={!available}
                      onPress={() => setSelectedVariantId(variant.id)}
                      activeOpacity={0.85}
                    >
                      <Text
                        style={[
                          styles.optionChipText,
                          selected && styles.optionChipTextSelected,
                          !available && styles.optionChipTextDisabled,
                        ]}
                      >
                        {label} • {formatINR(variant.price)}
                      </Text>
                    </TouchableOpacity>
                  );
                })}
              </View>
            </View>
          ) : null}

          <View style={styles.actionPanel}>
            {activeAvailable && inCartQty === 0 ? (
              <View style={styles.preQtyRow}>
                <Text style={styles.preQtyLabel}>Quantity</Text>
                <View style={styles.preQtyControl}>
                  <TouchableOpacity
                    style={[
                      styles.preQtyBtn,
                      selectedQty <= 1 && styles.preQtyBtnDisabled,
                    ]}
                    onPress={() => updateSelectedQty(-1)}
                    disabled={selectedQty <= 1}
                    activeOpacity={0.85}
                  >
                    <Text style={styles.preQtyBtnText}>−</Text>
                  </TouchableOpacity>
                  <Text style={styles.preQtyValue}>{selectedQty}</Text>
                  <TouchableOpacity
                    style={[
                      styles.preQtyBtn,
                      selectedQty >= maxSelectableQty && styles.preQtyBtnDisabled,
                    ]}
                    onPress={() => updateSelectedQty(1)}
                    disabled={selectedQty >= maxSelectableQty}
                    activeOpacity={0.85}
                  >
                    <Text style={styles.preQtyBtnText}>+</Text>
                  </TouchableOpacity>
                </View>
              </View>
            ) : null}

            <View style={styles.quickActionsRow}>
              <TouchableOpacity
                style={[
                  styles.checkoutShortcutBtn,
                  !activeAvailable && cartCount === 0 && styles.preQtyBtnDisabled,
                ]}
                onPress={handleGoToCheckout}
                disabled={!activeAvailable && cartCount === 0}
                activeOpacity={0.9}
              >
                <Ionicons name="flash-outline" size={16} color="#FFFFFF" />
                <Text style={styles.checkoutShortcutText}>
                  Go to Checkout →
                </Text>
              </TouchableOpacity>

              <TouchableOpacity
                style={[
                  styles.secondaryActionBtn,
                  wishlisted && styles.secondaryActionBtnSaved,
                ]}
                onPress={() => void toggleWishlist(product, selectedVariant)}
                disabled={wishlistToggling}
                activeOpacity={0.85}
              >
                <Text
                  style={[
                    styles.secondaryActionIcon,
                    wishlisted && styles.secondaryActionIconSaved,
                  ]}
                >
                  {wishlisted ? '♥' : '♡'}
                </Text>
                <Text
                  style={[
                    styles.secondaryActionText,
                    wishlisted && styles.secondaryActionTextSaved,
                  ]}
                >
                  {wishlisted ? 'Saved' : 'Wishlist'}
                </Text>
              </TouchableOpacity>

              <TouchableOpacity
                style={styles.secondaryActionBtn}
                onPress={() => void handleShareProduct()}
                activeOpacity={0.85}
              >
                <Ionicons name="share-social-outline" size={16} color="#0F2544" />
                <Text style={styles.secondaryActionText}>Share</Text>
              </TouchableOpacity>
            </View>
          </View>

          {product.description ? (
            <View style={styles.descriptionCard}>
              <Text style={styles.sectionHeading}>Product Details</Text>
              <Text style={styles.descriptionText}>{product.description}</Text>
            </View>
          ) : null}

          {specRows.length > 0 ? (
            <View style={styles.descriptionCard}>
              <Text style={styles.sectionHeading}>Product Specifications</Text>
              <View style={styles.specTable}>
                {specRows.map((row) => (
                  <View key={row.label} style={styles.specTableRow}>
                    <Text style={styles.specTableLabel}>{row.label}</Text>
                    <Text style={styles.specTableValue}>{row.value}</Text>
                  </View>
                ))}
              </View>
            </View>
          ) : null}

          {foodInfo ? (
            <View style={styles.foodCard}>
              <View style={styles.foodHeaderRow}>
                <Text style={styles.sectionHeading}>Food & Label Information</Text>
                {foodInfo.dietary_label ? (
                  <View style={styles.dietaryPill}>
                    <Text style={styles.dietaryPillText}>
                      {foodInfo.dietary_label}
                    </Text>
                  </View>
                ) : null}
              </View>
              {foodRows.length > 0 ? (
                <View style={styles.specTable}>
                  {foodRows.map((row) => (
                    <View key={row.label} style={styles.specTableRow}>
                      <Text style={styles.specTableLabel}>{row.label}</Text>
                      <Text style={styles.specTableValue}>{row.value}</Text>
                    </View>
                  ))}
                </View>
              ) : null}
            </View>
          ) : null}

          {!isSplitDetail ? (
            <SimilarProductsSection
              currentProduct={product}
              items={similarLoadedProductId === product.id ? similarItems : []}
              loading={similarLoading || similarLoadedProductId !== product.id}
              error={similarLoadedProductId === product.id ? similarError : ''}
              onRetry={() => void loadSimilarProducts(product.id, true)}
              onOpenProduct={(item) =>
                router.push({
                  pathname: '/product/[id]',
                  params: { id: String(item.id) },
                })
              }
              onViewAllCategory={
                product.category
                  ? () =>
                      router.push({
                        pathname: '/(tabs)',
                        params: {
                          categorySlug: product.category_slug || '',
                          categoryName: product.category,
                        },
                      })
                  : undefined
              }
            />
          ) : null}
          </View>
        </View>

        {isSplitDetail ? (
          <SimilarProductsSection
            currentProduct={product}
            items={similarLoadedProductId === product.id ? similarItems : []}
            loading={similarLoading || similarLoadedProductId !== product.id}
            error={similarLoadedProductId === product.id ? similarError : ''}
            onRetry={() => void loadSimilarProducts(product.id, true)}
            onOpenProduct={(item) =>
              router.push({
                pathname: '/product/[id]',
                params: { id: String(item.id) },
              })
            }
            onViewAllCategory={
              product.category
                ? () =>
                    router.push({
                      pathname: '/(tabs)',
                      params: {
                        categorySlug: product.category_slug || '',
                        categoryName: product.category,
                      },
                    })
                : undefined
            }
          />
        ) : null}
      </ScrollView>

      <View
        style={[
          styles.bottomBar,
          {
            paddingBottom: Math.max(insets.bottom, 12),
            paddingLeft: Math.max(insets.left, 16),
            paddingRight: Math.max(insets.right, 16),
          },
        ]}
      >
        <View style={[styles.bottomBarInner, { maxWidth: layout.catalogMaxWidth }]}>
        <View style={styles.bottomPriceCol}>
          <Text style={styles.bottomPriceLabel} numberOfLines={1}>
            {selectedVariant?.title ? selectedVariant.title : 'Price'}
          </Text>
          <Text style={styles.bottomPriceValue} numberOfLines={1}>
            {formatINR(activePrice)}
          </Text>
        </View>

        {!activeAvailable ? (
          <View style={styles.outOfStockBtn}>
            <Text style={styles.outOfStockBtnText}>Out of Stock</Text>
          </View>
        ) : inCartQty > 0 ? (
          <View style={styles.qtyStepper}>
            <TouchableOpacity
              style={styles.qtyStepBtn}
              onPress={() => changeQuantity(product.id, activeVariantId, -1)}
              activeOpacity={0.85}
            >
              <Text style={styles.qtyStepBtnText}>−</Text>
            </TouchableOpacity>
            <Text style={styles.qtyCountText}>{inCartQty} in Cart</Text>
            <TouchableOpacity
              style={styles.qtyStepBtn}
              onPress={() => changeQuantity(product.id, activeVariantId, 1)}
              activeOpacity={0.85}
            >
              <Text style={styles.qtyStepBtnText}>+</Text>
            </TouchableOpacity>
          </View>
        ) : (
          <TouchableOpacity
            style={styles.addCartBtn}
            onPress={() => addToCart(product, selectedVariant, selectedQty)}
            activeOpacity={0.9}
          >
            <Text style={styles.addCartBtnText}>
              {selectedQty > 1 ? `Add ${selectedQty} to Cart` : 'Add to Cart'}
            </Text>
          </TouchableOpacity>
        )}
        </View>
      </View>

      <Modal
        visible={lightboxOpen && galleryImages.length > 0}
        transparent
        animationType="fade"
        onRequestClose={() => setLightboxOpen(false)}
      >
        <View style={styles.lightboxBackdrop}>
          <View
            style={[
              styles.lightboxTopBar,
              { paddingTop: Math.max(insets.top + 8, 18) },
            ]}
          >
            <Text style={styles.lightboxCounter}>
              {galleryImages.length > 1
                ? `${activeImageIndex + 1} / ${galleryImages.length}`
                : product.name}
            </Text>
            <TouchableOpacity
              style={styles.lightboxCloseBtn}
              onPress={() => setLightboxOpen(false)}
              activeOpacity={0.85}
            >
              <Text style={styles.lightboxCloseText}>✕</Text>
            </TouchableOpacity>
          </View>

          <View style={styles.lightboxStage}>
            <ExpoImage
              source={{
                uri: galleryImages[activeImageIndex] || galleryImages[0],
              }}
              style={styles.lightboxImage}
              contentFit="contain"
              cachePolicy="memory-disk"
            />
          </View>

          {galleryImages.length > 1 ? (
            <View
              style={[
                styles.lightboxControls,
                { paddingBottom: Math.max(insets.bottom + 14, 24) },
              ]}
            >
              <TouchableOpacity
                style={styles.lightboxNavBtn}
                onPress={() => {
                  const prevIdx =
                    activeImageIndex > 0
                      ? activeImageIndex - 1
                      : galleryImages.length - 1;
                  setImageSelection({ key: selectedVariantKey, index: prevIdx });
                  galleryScrollRef.current?.scrollTo({
                    x: prevIdx * heroStageWidth,
                    animated: false,
                  });
                }}
                activeOpacity={0.85}
              >
                <Text style={styles.lightboxNavText}>‹ Prev</Text>
              </TouchableOpacity>
              <TouchableOpacity
                style={styles.lightboxNavBtn}
                onPress={() => {
                  const nextIdx =
                    activeImageIndex + 1 < galleryImages.length
                      ? activeImageIndex + 1
                      : 0;
                  setImageSelection({ key: selectedVariantKey, index: nextIdx });
                  galleryScrollRef.current?.scrollTo({
                    x: nextIdx * heroStageWidth,
                    animated: false,
                  });
                }}
                activeOpacity={0.85}
              >
                <Text style={styles.lightboxNavText}>Next ›</Text>
              </TouchableOpacity>
            </View>
          ) : null}
        </View>
      </Modal>
    </View>
  );
}

const styles = StyleSheet.create({
  safeArea: {
    flex: 1,
    backgroundColor: '#F8FAFC',
  },
  header: {
    minHeight: 58,
    paddingHorizontal: 14,
    paddingVertical: 8,
    backgroundColor: '#FFFFFF',
    borderBottomWidth: 1,
    borderBottomColor: '#F1DDE6',
    alignItems: 'center',
  },
  headerInner: {
    width: '100%',
    flexDirection: 'row',
    alignItems: 'center',
    justifyContent: 'space-between',
    gap: 10,
  },
  splitLayoutRow: {
    flexDirection: 'row',
    alignItems: 'flex-start',
    gap: 20,
  },
  galleryCardSplit: {
    borderRadius: 18,
    borderWidth: 1,
    borderColor: '#E5E7EB',
    overflow: 'hidden',
  },
  thumbRowSplit: {
    borderRadius: 12,
    marginTop: 8,
    borderWidth: 1,
    borderColor: '#E5E7EB',
  },
  detailsBodySplit: {
    flex: 1,
    minWidth: 0,
    padding: 0,
  },
  bottomBarInner: {
    width: '100%',
    alignSelf: 'center',
    flexDirection: 'row',
    alignItems: 'center',
    justifyContent: 'space-between',
    gap: 14,
  },
  iconBtn: {
    width: 38,
    height: 38,
    borderRadius: 12,
    backgroundColor: '#F3F4F6',
    alignItems: 'center',
    justifyContent: 'center',
  },
  iconBtnText: {
    fontSize: 24,
    lineHeight: 26,
    fontWeight: '700',
    color: '#111827',
  },
  headerTitle: {
    flex: 1,
    fontSize: 15,
    fontWeight: '800',
    color: '#111827',
    textAlign: 'center',
  },
  headerRightSpacer: {
    width: 68,
  },
  cartHeaderBtn: {
    backgroundColor: '#FFF7ED',
    borderWidth: 1,
    borderColor: '#FED7AA',
    paddingHorizontal: 12,
    paddingVertical: 7,
    borderRadius: 999,
  },
  cartHeaderText: {
    fontSize: 12,
    fontWeight: '800',
    color: '#0F2544',
  },
  scroll: {
    flex: 1,
  },
  scrollContent: {
    paddingBottom: 28,
  },
  galleryCard: {
    backgroundColor: '#FFFFFF',
    alignItems: 'center',
    justifyContent: 'center',
    position: 'relative',
  },
  heroSlide: {
    alignItems: 'center',
    justifyContent: 'center',
    paddingHorizontal: 14,
  },
  heroImage: {
    width: '92%',
    height: '88%',
  },
  heroDotsRow: {
    position: 'absolute',
    bottom: 10,
    alignSelf: 'center',
    flexDirection: 'row',
    alignItems: 'center',
    gap: 5,
    backgroundColor: 'rgba(255, 255, 255, 0.88)',
    paddingHorizontal: 9,
    paddingVertical: 4,
    borderRadius: 999,
  },
  heroDot: {
    width: 6,
    height: 6,
    borderRadius: 3,
    backgroundColor: '#CBD5E1',
  },
  heroDotActive: {
    width: 14,
    backgroundColor: '#F97316',
  },
  heroCounterPill: {
    position: 'absolute',
    bottom: 10,
    right: 14,
    backgroundColor: 'rgba(15, 37, 68, 0.8)',
    paddingHorizontal: 8,
    paddingVertical: 3,
    borderRadius: 8,
  },
  heroCounterText: {
    color: '#FFFFFF',
    fontSize: 11,
    fontWeight: '800',
  },
  heroPlaceholder: {
    width: '100%',
    height: '100%',
    backgroundColor: '#ECFDF5',
    alignItems: 'center',
    justifyContent: 'center',
  },
  heroPlaceholderText: {
    fontSize: 56,
  },
  discountFloatingBadge: {
    position: 'absolute',
    top: 14,
    left: 14,
    backgroundColor: '#DC2626',
    paddingHorizontal: 10,
    paddingVertical: 5,
    borderRadius: 8,
  },
  discountFloatingText: {
    color: '#FFFFFF',
    fontSize: 12,
    fontWeight: '800',
  },
  thumbRow: {
    paddingHorizontal: 14,
    paddingVertical: 12,
    gap: 10,
    backgroundColor: '#FFFFFF',
    borderTopWidth: 1,
    borderTopColor: '#F3F4F6',
  },
  thumbItem: {
    width: 60,
    height: 60,
    borderRadius: 12,
    borderWidth: 1.5,
    borderColor: '#E5E7EB',
    overflow: 'hidden',
    backgroundColor: '#FFFFFF',
  },
  thumbItemSelected: {
    borderColor: '#F97316',
    borderWidth: 2,
  },
  thumbImage: {
    width: '100%',
    height: '100%',
  },
  detailsBody: {
    padding: 16,
    gap: 14,
  },
  metaTopRow: {
    flexDirection: 'row',
    alignItems: 'center',
    flexWrap: 'wrap',
    gap: 8,
  },
  brandBadge: {
    backgroundColor: '#FFF7ED',
    borderWidth: 1,
    borderColor: '#FED7AA',
    paddingHorizontal: 9,
    paddingVertical: 3,
    borderRadius: 6,
  },
  brandBadgeText: {
    fontSize: 11,
    fontWeight: '800',
    color: '#0F2544',
  },
  breadcrumbText: {
    fontSize: 12,
    fontWeight: '600',
    color: '#6B7280',
    flexShrink: 1,
  },
  productTitle: {
    fontSize: 21,
    lineHeight: 27,
    fontWeight: '900',
    color: '#111827',
  },
  specLine: {
    flexDirection: 'row',
    flexWrap: 'wrap',
    alignItems: 'center',
    gap: 8,
  },
  specPill: {
    backgroundColor: '#FFFFFF',
    borderWidth: 1,
    borderColor: '#E5E7EB',
    paddingHorizontal: 10,
    paddingVertical: 4,
    borderRadius: 8,
    fontSize: 12,
    fontWeight: '700',
    color: '#374151',
  },
  skuText: {
    fontSize: 12,
    fontWeight: '600',
    color: '#6B7280',
  },
  priceCard: {
    backgroundColor: '#FFFFFF',
    borderRadius: 16,
    padding: 14,
    borderWidth: 1,
    borderColor: '#E5E7EB',
    gap: 10,
  },
  priceRow: {
    flexDirection: 'row',
    alignItems: 'center',
    flexWrap: 'wrap',
    gap: 10,
  },
  priceValue: {
    fontSize: 24,
    fontWeight: '900',
    color: '#0F2544',
  },
  originalPriceValue: {
    fontSize: 16,
    fontWeight: '600',
    color: '#9CA3AF',
    textDecorationLine: 'line-through',
  },
  saveBadge: {
    backgroundColor: '#FEF2F2',
    borderWidth: 1,
    borderColor: '#FECACA',
    paddingHorizontal: 8,
    paddingVertical: 3,
    borderRadius: 6,
  },
  saveBadgeText: {
    fontSize: 12,
    fontWeight: '800',
    color: '#B91C1C',
  },
  rangeHint: {
    fontSize: 12,
    color: '#4B5563',
    fontWeight: '600',
  },
  stockBanner: {
    borderRadius: 10,
    paddingHorizontal: 11,
    paddingVertical: 7,
  },
  stockOkBanner: {
    backgroundColor: '#ECFDF5',
  },
  stockLowBanner: {
    backgroundColor: '#FFFBEB',
  },
  stockOutBanner: {
    backgroundColor: '#FEF2F2',
  },
  stockBannerText: {
    fontSize: 12.5,
    fontWeight: '800',
  },
  stockOkText: {
    color: '#0F5132',
  },
  stockLowText: {
    color: '#B45309',
  },
  stockOutText: {
    color: '#B91C1C',
  },
  selectorSection: {
    backgroundColor: '#FFFFFF',
    borderRadius: 16,
    padding: 14,
    borderWidth: 1,
    borderColor: '#E5E7EB',
    gap: 10,
  },
  selectorTitle: {
    fontSize: 14,
    fontWeight: '800',
    color: '#111827',
  },
  optionWrap: {
    flexDirection: 'row',
    flexWrap: 'wrap',
    gap: 8,
  },
  colourChip: {
    flexDirection: 'row',
    alignItems: 'center',
    gap: 7,
    paddingHorizontal: 12,
    paddingVertical: 8,
    borderRadius: 10,
    borderWidth: 1.5,
    borderColor: '#D1D5DB',
    backgroundColor: '#FFFFFF',
  },
  colourDot: {
    width: 14,
    height: 14,
    borderRadius: 7,
    borderWidth: 1,
    borderColor: '#D1D5DB',
  },
  optionChip: {
    paddingHorizontal: 13,
    paddingVertical: 8,
    borderRadius: 10,
    borderWidth: 1.5,
    borderColor: '#D1D5DB',
    backgroundColor: '#FFFFFF',
  },
  optionChipSelected: {
    borderColor: '#F97316',
    backgroundColor: '#FFF7ED',
  },
  optionChipDisabled: {
    opacity: 0.45,
    backgroundColor: '#F3F4F6',
    borderColor: '#E5E7EB',
  },
  optionChipText: {
    fontSize: 13,
    fontWeight: '700',
    color: '#374151',
  },
  optionChipTextSelected: {
    color: '#0F2544',
  },
  optionChipTextDisabled: {
    color: '#9CA3AF',
    textDecorationLine: 'line-through',
  },
  descriptionCard: {
    backgroundColor: '#FFFFFF',
    borderRadius: 16,
    padding: 14,
    borderWidth: 1,
    borderColor: '#E5E7EB',
    gap: 6,
  },
  sectionHeading: {
    fontSize: 15,
    fontWeight: '800',
    color: '#111827',
  },
  descriptionText: {
    fontSize: 14,
    lineHeight: 21,
    color: '#4B5563',
  },
  bottomBar: {
    backgroundColor: '#FFFFFF',
    borderTopWidth: 1,
    borderTopColor: '#E5E7EB',
    paddingVertical: 12,
    alignItems: 'center',
  },
  bottomPriceCol: {
    flex: 1,
    minWidth: 0,
  },
  bottomPriceLabel: {
    fontSize: 12,
    fontWeight: '600',
    color: '#6B7280',
  },
  bottomPriceValue: {
    fontSize: 20,
    fontWeight: '900',
    color: '#111827',
  },
  addCartBtn: {
    backgroundColor: '#F97316',
    paddingHorizontal: 26,
    paddingVertical: 13,
    borderRadius: 14,
    alignItems: 'center',
    justifyContent: 'center',
  },
  addCartBtnText: {
    color: '#FFFFFF',
    fontSize: 15,
    fontWeight: '800',
  },
  outOfStockBtn: {
    backgroundColor: '#E5E7EB',
    paddingHorizontal: 22,
    paddingVertical: 13,
    borderRadius: 14,
  },
  outOfStockBtnText: {
    color: '#6B7280',
    fontSize: 14,
    fontWeight: '800',
  },
  qtyStepper: {
    flexDirection: 'row',
    alignItems: 'center',
    backgroundColor: '#F97316',
    borderRadius: 14,
    paddingHorizontal: 6,
    paddingVertical: 4,
    gap: 10,
  },
  qtyStepBtn: {
    width: 34,
    height: 34,
    borderRadius: 10,
    backgroundColor: '#0F2544',
    alignItems: 'center',
    justifyContent: 'center',
  },
  qtyStepBtnText: {
    color: '#FFFFFF',
    fontSize: 19,
    fontWeight: '900',
  },
  qtyCountText: {
    color: '#FFFFFF',
    fontSize: 14,
    fontWeight: '800',
    minWidth: 68,
    textAlign: 'center',
  },
  centerBox: {
    flex: 1,
    padding: 24,
    alignItems: 'center',
    justifyContent: 'center',
    gap: 10,
  },
  stateEmoji: {
    fontSize: 42,
  },
  stateTitle: {
    fontSize: 18,
    fontWeight: '800',
    color: '#111827',
    textAlign: 'center',
  },
  stateText: {
    fontSize: 13.5,
    color: '#6B7280',
    textAlign: 'center',
  },
  stateActions: {
    flexDirection: 'row',
    gap: 10,
    marginTop: 8,
  },
  primaryBtn: {
    backgroundColor: '#F97316',
    paddingHorizontal: 20,
    paddingVertical: 11,
    borderRadius: 12,
  },
  primaryBtnText: {
    color: '#FFFFFF',
    fontWeight: '800',
    fontSize: 14,
  },
  secondaryBtn: {
    backgroundColor: '#E5E7EB',
    paddingHorizontal: 20,
    paddingVertical: 11,
    borderRadius: 12,
  },
  secondaryBtnText: {
    color: '#111827',
    fontWeight: '800',
    fontSize: 14,
  },
  wishlistFloatingBtn: {
    position: 'absolute',
    top: 14,
    right: 14,
    width: 42,
    height: 42,
    borderRadius: 21,
    backgroundColor: '#FFFFFFF0',
    borderWidth: 1.5,
    borderColor: '#FED7AA',
    alignItems: 'center',
    justifyContent: 'center',
    elevation: 2,
    shadowColor: '#30242C',
    shadowOpacity: 0.08,
    shadowRadius: 6,
  },
  wishlistFloatingBtnActive: {
    backgroundColor: '#FFF7ED',
    borderColor: '#F97316',
  },
  wishlistFloatingIcon: {
    fontSize: 20,
    color: '#8A6D7E',
    lineHeight: 22,
  },
  wishlistFloatingIconActive: {
    color: '#F97316',
  },
  actionPanel: {
    backgroundColor: '#FFFFFF',
    borderRadius: 16,
    padding: 14,
    borderWidth: 1,
    borderColor: '#E5E7EB',
    gap: 12,
  },
  preQtyRow: {
    flexDirection: 'row',
    alignItems: 'center',
    justifyContent: 'space-between',
  },
  preQtyLabel: {
    fontSize: 13.5,
    fontWeight: '800',
    color: '#0F2544',
  },
  preQtyControl: {
    flexDirection: 'row',
    alignItems: 'center',
    borderRadius: 10,
    borderWidth: 1,
    borderColor: '#D1D5DB',
    backgroundColor: '#F8FAFC',
    overflow: 'hidden',
  },
  preQtyBtn: {
    width: 34,
    height: 32,
    alignItems: 'center',
    justifyContent: 'center',
  },
  preQtyBtnDisabled: {
    opacity: 0.45,
  },
  preQtyBtnText: {
    fontSize: 17,
    fontWeight: '900',
    color: '#0F2544',
  },
  preQtyValue: {
    minWidth: 34,
    textAlign: 'center',
    fontSize: 14,
    fontWeight: '800',
    color: '#111827',
  },
  quickActionsRow: {
    flexDirection: 'row',
    flexWrap: 'wrap',
    alignItems: 'center',
    gap: 8,
  },
  checkoutShortcutBtn: {
    flex: 1.4,
    flexDirection: 'row',
    alignItems: 'center',
    justifyContent: 'center',
    gap: 6,
    backgroundColor: '#0F2544',
    paddingVertical: 11,
    paddingHorizontal: 12,
    borderRadius: 12,
  },
  checkoutShortcutText: {
    color: '#FFFFFF',
    fontSize: 13,
    fontWeight: '800',
  },
  secondaryActionBtn: {
    flexDirection: 'row',
    alignItems: 'center',
    justifyContent: 'center',
    gap: 5,
    backgroundColor: '#F8FAFC',
    borderWidth: 1,
    borderColor: '#CBD5E1',
    paddingVertical: 10,
    paddingHorizontal: 12,
    borderRadius: 12,
  },
  secondaryActionBtnSaved: {
    backgroundColor: '#FFF7ED',
    borderColor: '#F97316',
  },
  secondaryActionIcon: {
    fontSize: 15,
    color: '#64748B',
    lineHeight: 17,
  },
  secondaryActionIconSaved: {
    color: '#F97316',
  },
  secondaryActionText: {
    fontSize: 12.5,
    fontWeight: '800',
    color: '#0F2544',
  },
  secondaryActionTextSaved: {
    color: '#C2410C',
  },
  specTable: {
    marginTop: 4,
    borderRadius: 12,
    backgroundColor: '#F8FAFC',
    borderWidth: 1,
    borderColor: '#E2E8F0',
    overflow: 'hidden',
  },
  specTableRow: {
    flexDirection: 'row',
    justifyContent: 'space-between',
    alignItems: 'flex-start',
    gap: 12,
    paddingHorizontal: 12,
    paddingVertical: 9,
    borderBottomWidth: 1,
    borderBottomColor: '#E2E8F0',
  },
  specTableLabel: {
    fontSize: 12,
    fontWeight: '700',
    color: '#64748B',
    flex: 0.9,
  },
  specTableValue: {
    fontSize: 12.5,
    fontWeight: '800',
    color: '#0F2544',
    flex: 1.3,
    textAlign: 'right',
  },
  foodCard: {
    backgroundColor: '#FFFFFF',
    borderRadius: 16,
    padding: 14,
    borderWidth: 1,
    borderColor: '#BBF7D0',
    gap: 8,
  },
  foodHeaderRow: {
    flexDirection: 'row',
    alignItems: 'center',
    justifyContent: 'space-between',
    gap: 10,
  },
  dietaryPill: {
    backgroundColor: '#DCFCE7',
    borderRadius: 999,
    paddingHorizontal: 10,
    paddingVertical: 4,
    borderWidth: 1,
    borderColor: '#86EFAC',
  },
  dietaryPillText: {
    fontSize: 11,
    fontWeight: '800',
    color: '#166534',
  },
  lightboxBackdrop: {
    flex: 1,
    backgroundColor: 'rgba(11, 18, 32, 0.95)',
    justifyContent: 'space-between',
  },
  lightboxTopBar: {
    paddingHorizontal: 16,
    paddingBottom: 10,
    flexDirection: 'row',
    alignItems: 'center',
    justifyContent: 'space-between',
    gap: 12,
  },
  lightboxCounter: {
    flex: 1,
    color: '#FFFFFF',
    fontSize: 14,
    fontWeight: '800',
  },
  lightboxCloseBtn: {
    width: 38,
    height: 38,
    borderRadius: 19,
    backgroundColor: 'rgba(255,255,255,0.16)',
    alignItems: 'center',
    justifyContent: 'center',
  },
  lightboxCloseText: {
    color: '#FFFFFF',
    fontSize: 17,
    fontWeight: '900',
  },
  lightboxStage: {
    flex: 1,
    paddingHorizontal: 16,
    alignItems: 'center',
    justifyContent: 'center',
  },
  lightboxImage: {
    width: '100%',
    height: '100%',
  },
  lightboxControls: {
    flexDirection: 'row',
    justifyContent: 'center',
    gap: 14,
    paddingHorizontal: 16,
  },
  lightboxNavBtn: {
    backgroundColor: 'rgba(255,255,255,0.16)',
    paddingHorizontal: 18,
    paddingVertical: 10,
    borderRadius: 12,
  },
  lightboxNavText: {
    color: '#FFFFFF',
    fontSize: 13.5,
    fontWeight: '800',
  },
});

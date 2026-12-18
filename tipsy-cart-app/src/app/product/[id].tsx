import React, { useEffect, useMemo, useRef, useState } from 'react';
import {
  ActivityIndicator,
  Dimensions,
  Image,
  SafeAreaView,
  ScrollView,
  StatusBar,
  StyleSheet,
  Text,
  TouchableOpacity,
  View,
} from 'react-native';
import { useLocalSearchParams, useRouter } from 'expo-router';

import { useStore } from '@/context/store-context';
import {
  CatalogProduct,
  findMatchingVariant,
  formatINR,
  ProductVariant,
  resolveMediaUrl,
  searchProducts,
} from '@/services/catalog';

const SCREEN_WIDTH = Dimensions.get('window').width;

export default function ProductDetailScreen() {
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
  } = useStore();

  const storeProduct = useMemo(
    () => products.find((p) => p.id === productId) ?? null,
    [products, productId]
  );

  const [fallbackProduct, setFallbackProduct] = useState<CatalogProduct | null>(null);
  const [fallbackLoading, setFallbackLoading] = useState(false);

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

  const product = storeProduct ?? fallbackProduct;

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
    if (product.gallery_images.length) {
      candidates.push(...product.gallery_images);
    }
    for (const c of product.colours) {
      if (c.image_url) {
        candidates.push(c.image_url);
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
  }, [product, selectedVariant]);

  const selectedVariantKey = `${product?.id ?? 0}:${selectedVariant?.id ?? 'none'}`;
  const [imageSelection, setImageSelection] = useState({
    key: '',
    index: 0,
  });
  const activeImageIndex =
    imageSelection.key === selectedVariantKey ? imageSelection.index : 0;

  if (!product && (productsLoading || fallbackLoading)) {
    return (
      <SafeAreaView style={styles.safeArea}>
        <StatusBar barStyle="dark-content" />
        <View style={styles.header}>
          <TouchableOpacity style={styles.iconBtn} onPress={() => router.back()}>
            <Text style={styles.iconBtnText}>‹</Text>
          </TouchableOpacity>
          <Text style={styles.headerTitle}>Product Details</Text>
          <View style={styles.headerRightSpacer} />
        </View>
        <View style={styles.centerBox}>
          <ActivityIndicator size="large" color="#0F5132" />
          <Text style={styles.stateTitle}>Loading product...</Text>
        </View>
      </SafeAreaView>
    );
  }

  if (!product) {
    return (
      <SafeAreaView style={styles.safeArea}>
        <StatusBar barStyle="dark-content" />
        <View style={styles.header}>
          <TouchableOpacity style={styles.iconBtn} onPress={() => router.back()}>
            <Text style={styles.iconBtnText}>‹</Text>
          </TouchableOpacity>
          <Text style={styles.headerTitle}>Product Details</Text>
          <View style={styles.headerRightSpacer} />
        </View>
        <View style={styles.centerBox}>
          <Text style={styles.stateEmoji}>📦</Text>
          <Text style={styles.stateTitle}>
            {productsError ? 'Could not load product' : 'Product not found'}
          </Text>
          <Text style={styles.stateText}>
            {productsError || 'Yeh product catalog mein available nahi hai.'}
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
      </SafeAreaView>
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
  const currentHeroImage =
    galleryImages[activeImageIndex] || galleryImages[0] || '';

  const showDirectVariantChips =
    product.is_variable &&
    product.colours.length === 0 &&
    product.sizes.length === 0 &&
    product.variants.length > 0;

  return (
    <SafeAreaView style={styles.safeArea}>
      <StatusBar barStyle="dark-content" />

      <View style={styles.header}>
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
          <Text style={styles.cartHeaderText}>
            🛒 Cart{cartCount > 0 ? ` (${cartCount})` : ''}
          </Text>
        </TouchableOpacity>
      </View>

      <ScrollView
        style={styles.scroll}
        contentContainerStyle={styles.scrollContent}
        showsVerticalScrollIndicator={false}
      >
        <View style={styles.galleryCard}>
          {currentHeroImage ? (
            <Image
              source={{ uri: currentHeroImage }}
              style={styles.heroImage}
              resizeMode="contain"
            />
          ) : (
            <View style={styles.heroPlaceholder}>
              <Text style={styles.heroPlaceholderText}>🛍️</Text>
            </View>
          )}

          {showDiscount ? (
            <View style={styles.discountFloatingBadge}>
              <Text style={styles.discountFloatingText}>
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
        </View>

        {galleryImages.length > 1 ? (
          <ScrollView
            horizontal
            showsHorizontalScrollIndicator={false}
            contentContainerStyle={styles.thumbRow}
          >
            {galleryImages.map((uri, index) => {
              const selected = index === activeImageIndex;
              return (
                <TouchableOpacity
                  key={`${uri}-${index}`}
                  style={[styles.thumbItem, selected && styles.thumbItemSelected]}
                  onPress={() =>
                    setImageSelection({ key: selectedVariantKey, index })
                  }
                  activeOpacity={0.85}
                >
                  <Image
                    source={{ uri }}
                    style={styles.thumbImage}
                    resizeMode="cover"
                  />
                </TouchableOpacity>
              );
            })}
          </ScrollView>
        ) : null}

        <View style={styles.detailsBody}>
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
                  return (
                    <TouchableOpacity
                      key={colour.id}
                      style={[
                        styles.colourChip,
                        selected && styles.optionChipSelected,
                      ]}
                      onPress={() => setSelectedColourId(colour.id)}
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
                  return (
                    <TouchableOpacity
                      key={size.id}
                      style={[
                        styles.optionChip,
                        selected && styles.optionChipSelected,
                      ]}
                      onPress={() => setSelectedSizeId(size.id)}
                      activeOpacity={0.85}
                    >
                      <Text
                        style={[
                          styles.optionChipText,
                          selected && styles.optionChipTextSelected,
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
                        variant.stock <= 0 && styles.optionChipDisabled,
                      ]}
                      onPress={() => setSelectedVariantId(variant.id)}
                      activeOpacity={0.85}
                    >
                      <Text
                        style={[
                          styles.optionChipText,
                          selected && styles.optionChipTextSelected,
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

          {product.description ? (
            <View style={styles.descriptionCard}>
              <Text style={styles.sectionHeading}>Product Details</Text>
              <Text style={styles.descriptionText}>{product.description}</Text>
            </View>
          ) : null}
        </View>
      </ScrollView>

      <View style={styles.bottomBar}>
        <View style={styles.bottomPriceCol}>
          <Text style={styles.bottomPriceLabel}>
            {selectedVariant?.title ? selectedVariant.title : 'Price'}
          </Text>
          <Text style={styles.bottomPriceValue}>{formatINR(activePrice)}</Text>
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
            onPress={() => addToCart(product, selectedVariant)}
            activeOpacity={0.9}
          >
            <Text style={styles.addCartBtnText}>Add to Cart</Text>
          </TouchableOpacity>
        )}
      </View>
    </SafeAreaView>
  );
}

const styles = StyleSheet.create({
  safeArea: {
    flex: 1,
    backgroundColor: '#FFF8FA',
  },
  header: {
    height: 58,
    paddingHorizontal: 14,
    backgroundColor: '#FFFFFF',
    borderBottomWidth: 1,
    borderBottomColor: '#F1DDE6',
    flexDirection: 'row',
    alignItems: 'center',
    justifyContent: 'space-between',
    gap: 10,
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
    backgroundColor: '#FFF0F6',
    borderWidth: 1,
    borderColor: '#F3C6D9',
    paddingHorizontal: 12,
    paddingVertical: 7,
    borderRadius: 999,
  },
  cartHeaderText: {
    fontSize: 12,
    fontWeight: '800',
    color: '#B51D65',
  },
  scroll: {
    flex: 1,
  },
  scrollContent: {
    paddingBottom: 28,
  },
  galleryCard: {
    width: SCREEN_WIDTH,
    height: Math.min(340, SCREEN_WIDTH * 0.85),
    backgroundColor: '#FFFFFF',
    alignItems: 'center',
    justifyContent: 'center',
    position: 'relative',
  },
  heroImage: {
    width: '92%',
    height: '90%',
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
    borderColor: '#D63384',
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
    backgroundColor: '#FFF0F6',
    borderWidth: 1,
    borderColor: '#F3C6D9',
    paddingHorizontal: 9,
    paddingVertical: 3,
    borderRadius: 6,
  },
  brandBadgeText: {
    fontSize: 11,
    fontWeight: '800',
    color: '#A51655',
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
    color: '#A51655',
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
    borderColor: '#D63384',
    backgroundColor: '#FFF0F6',
  },
  optionChipDisabled: {
    opacity: 0.5,
  },
  optionChipText: {
    fontSize: 13,
    fontWeight: '700',
    color: '#374151',
  },
  optionChipTextSelected: {
    color: '#A51655',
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
    paddingHorizontal: 16,
    paddingVertical: 12,
    flexDirection: 'row',
    alignItems: 'center',
    justifyContent: 'space-between',
    gap: 14,
  },
  bottomPriceCol: {
    flex: 1,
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
    backgroundColor: '#D63384',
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
    backgroundColor: '#D63384',
    borderRadius: 14,
    paddingHorizontal: 6,
    paddingVertical: 4,
    gap: 10,
  },
  qtyStepBtn: {
    width: 34,
    height: 34,
    borderRadius: 10,
    backgroundColor: '#A51655',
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
    backgroundColor: '#D63384',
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
    borderColor: '#F3C6D9',
    alignItems: 'center',
    justifyContent: 'center',
    elevation: 2,
    shadowColor: '#30242C',
    shadowOpacity: 0.08,
    shadowRadius: 6,
  },
  wishlistFloatingBtnActive: {
    backgroundColor: '#FFF0F6',
    borderColor: '#D63384',
  },
  wishlistFloatingIcon: {
    fontSize: 20,
    color: '#8A6D7E',
    lineHeight: 22,
  },
  wishlistFloatingIconActive: {
    color: '#D63384',
  },
});

import React, { useCallback, useState } from 'react';
import {
  ActivityIndicator,
  FlatList,
  Image,
  Pressable,
  RefreshControl,
  StatusBar,
  StyleSheet,
  Text,
  View,
} from 'react-native';
import { SafeAreaView } from 'react-native-safe-area-context';
import { useFocusEffect, useRouter } from 'expo-router';

import { useStore } from '@/context/store-context';
import { useResponsiveLayout } from '@/hooks/use-responsive-layout';
import { WishlistItemRecord } from '@/services/api';
import {
  CatalogProduct,
  createCatalogProductAdapter,
  formatINR,
  ProductVariant,
  resolveMediaUrl,
} from '@/services/catalog';

function buildFallbackCatalogProduct(
  item: WishlistItemRecord
): { product: CatalogProduct; variant: ProductVariant | null } {
  const p = item.product;
  const price = Number(p.price) || 0;
  const orig = Math.max(price, Number(p.original_price) || price);
  const stock = p.in_stock ? 99 : 0;

  const fallbackVariant: ProductVariant | null =
    item.variant_id != null
      ? {
          id: item.variant_id,
          colour_id: null,
          size_id: null,
          colour_name: '',
          size_name: p.variant_title || '',
          variant_name: p.variant_title || '',
          unit: '',
          unit_value: '',
          title: p.variant_title || 'Selected Option',
          sku: '',
          price,
          original_price: orig,
          discount_percentage: p.discount_percentage || 0,
          savings_amount: Math.max(0, orig - price),
          stock,
          is_available: p.in_stock,
          image_url: resolveMediaUrl(p.image_url),
          images: p.image_url ? [resolveMediaUrl(p.image_url)] : [],
        }
      : null;

  const product: CatalogProduct = createCatalogProductAdapter({
    id: p.id,
    barcode: p.barcode ?? '',
    product_type: p.is_variable ? 'variable' : 'simple',
    is_variable: Boolean(p.is_variable),
    name: p.name,
    brand: p.brand || '',
    image_url: resolveMediaUrl(p.image_url),
    gallery_images: p.image_url ? [resolveMediaUrl(p.image_url)] : [],
    pack_size: p.pack_size || '',
    pieces_count: p.pieces_count ?? null,
    price,
    original_price: orig,
    discount_enabled: orig > price,
    discount_type: 'percentage',
    discount_value: p.discount_percentage || 0,
    discount_percentage: p.discount_percentage || 0,
    savings_amount: Math.max(0, orig - price),
    is_available: p.is_purchasable && p.in_stock,
    stock,
    food_info: p.food_info ?? null,
    variants: fallbackVariant ? [fallbackVariant] : [],
  });

  return { product, variant: fallbackVariant };
}

export default function WishlistScreen() {
  const router = useRouter();
  const layout = useResponsiveLayout();
  const cols = layout.productCols;
  const cardWidth = layout.getGridCardWidth(cols);
  const {
    products,
    wishlist,
    wishlistLoading,
    wishlistError,
    wishlistCount,
    wishlistAuthRequired,
    refreshWishlist,
    removeWishlistItem,
    addToCart,
    cartCount,
    getProductInCartQty,
    openCart,
  } = useStore();

  const [refreshing, setRefreshing] = useState(false);

  useFocusEffect(
    useCallback(() => {
      void refreshWishlist();
    }, [refreshWishlist])
  );

  const handleRefresh = async () => {
    setRefreshing(true);
    try {
      await refreshWishlist();
    } finally {
      setRefreshing(false);
    }
  };

  const openProduct = (item: WishlistItemRecord) => {
    router.push({
      pathname: '/product/[id]',
      params: {
        id: String(item.product_id),
        ...(item.variant_id != null
          ? { variantId: String(item.variant_id) }
          : {}),
      },
    });
  };

  const handleMoveToCart = (item: WishlistItemRecord) => {
    const storeProd = products.find((p) => p.id === item.product_id) ?? null;
    const isVar = Boolean(storeProd?.is_variable ?? item.product.is_variable);

    if (isVar && item.variant_id == null) {
      openProduct(item);
      return;
    }

    if (storeProd) {
      const matchedVariant =
        item.variant_id != null
          ? storeProd.variants.find((v) => v.id === item.variant_id) ?? null
          : null;
      if (storeProd.is_variable && !matchedVariant) {
        openProduct(item);
        return;
      }
      addToCart(storeProd, matchedVariant);
      return;
    }

    const fallback = buildFallbackCatalogProduct(item);
    addToCart(fallback.product, fallback.variant);
  };

  const renderItem = ({ item }: { item: WishlistItemRecord }) => {
    const p = item.product;
    const imageUri = resolveMediaUrl(p.image_url);
    const currentPrice = Number(p.price) || 0;
    const originalPrice = Number(p.original_price) || currentPrice;
    const showDiscount = originalPrice > currentPrice && p.discount_percentage > 0;
    const isPurchasable = Boolean(p.is_purchasable && p.in_stock);
    const needsVariantChoice = Boolean(p.is_variable && item.variant_id == null);
    const qtyInCart = getProductInCartQty(
      item.product_id,
      item.variant_id ?? null
    );

    const metaParts = [
      p.variant_title || '',
      p.pack_size || '',
      p.pieces_count ? `${p.pieces_count} pcs` : '',
    ].filter(Boolean);

    return (
      <Pressable
        style={[styles.card, { width: cardWidth }]}
        onPress={() => openProduct(item)}
      >
        <View style={styles.imageBox}>
          {imageUri ? (
            <Image
              source={{ uri: imageUri }}
              style={styles.productImage}
              resizeMode="contain"
            />
          ) : (
            <Text style={styles.fallbackEmoji}>🛍️</Text>
          )}

          {showDiscount ? (
            <View style={styles.discountBadge}>
              <Text style={styles.discountText}>
                {Math.round(p.discount_percentage)}% OFF
              </Text>
            </View>
          ) : null}

          <Pressable
            style={styles.removeHeartBtn}
            onPress={(e) => {
              e.stopPropagation();
              void removeWishlistItem(item.id);
            }}
            hitSlop={8}
          >
            <Text style={styles.removeHeartIcon}>♥</Text>
          </Pressable>
        </View>

        {p.brand ? (
          <Text style={styles.brandLabel} numberOfLines={1}>
            {p.brand}
          </Text>
        ) : null}

        <Text style={styles.productName} numberOfLines={2}>
          {p.name}
        </Text>

        {metaParts.length > 0 ? (
          <Text style={styles.metaLabel} numberOfLines={1}>
            {metaParts.join(' • ')}
          </Text>
        ) : null}

        <View style={styles.priceRow}>
          <Text style={styles.priceText}>{formatINR(currentPrice)}</Text>
          {showDiscount ? (
            <Text style={styles.originalPriceText}>
              {formatINR(originalPrice)}
            </Text>
          ) : null}
        </View>

        <Pressable
          style={[
            styles.addCartBtn,
            !isPurchasable && styles.addCartBtnDisabled,
          ]}
          disabled={!isPurchasable}
          onPress={(e) => {
            e.stopPropagation();
            handleMoveToCart(item);
          }}
        >
          <Text style={styles.addCartText}>
            {!isPurchasable
              ? 'Currently Unavailable'
              : needsVariantChoice
                ? 'Select Options'
                : qtyInCart > 0
                  ? `Add more (${qtyInCart}) 🛒`
                  : 'Add to Cart 🛒'}
          </Text>
        </Pressable>
      </Pressable>
    );
  };

  return (
    <SafeAreaView style={styles.safeArea} edges={['top', 'bottom', 'left', 'right']}>
      <StatusBar barStyle="dark-content" />

      <View style={styles.header}>
        <View style={[styles.headerInner, { maxWidth: layout.catalogMaxWidth }]}>
          <Pressable style={styles.backBtn} onPress={() => router.back()}>
            <Text style={styles.backBtnText}>‹</Text>
          </Pressable>

          <View style={styles.headerCenter}>
            <Text style={styles.headerTitle} numberOfLines={1}>My Saved Wishlist</Text>
            <Text style={styles.headerSubtitle} numberOfLines={1}>
              {wishlistAuthRequired
                ? 'Synced across Tipsy Cart website & app'
                : `${wishlistCount} ${wishlistCount === 1 ? 'item' : 'items'} saved`}
            </Text>
          </View>

          <Pressable
            style={styles.cartPill}
            onPress={openCart}
            hitSlop={8}
          >
            <Text style={styles.cartPillText} maxFontSizeMultiplier={1.25}>
              🛒 {cartCount > 0 ? `(${cartCount})` : ''}
            </Text>
          </Pressable>
        </View>
      </View>

      {wishlistLoading && wishlist.length === 0 && !wishlistAuthRequired ? (
        <View style={styles.centerBox}>
          <ActivityIndicator size="large" color="#F97316" />
          <Text style={styles.loadingText}>Loading your wishlist...</Text>
        </View>
      ) : wishlistAuthRequired ? (
        <View style={styles.centerBox}>
          <View style={[styles.stateCard, { maxWidth: layout.authMaxWidth }]}>
            <Text style={styles.emptyHeart}>♡</Text>
            <Text style={styles.stateTitle}>Login to view your Wishlist</Text>
            <Text style={styles.stateBody}>
              Sign in to your account to save and sync your favourite TipsyCart products.
            </Text>
            <Pressable
              style={styles.primaryPinkBtn}
              onPress={() => router.push('/login')}
            >
              <Text style={styles.primaryPinkBtnText}>Login with Email OTP</Text>
            </Pressable>
            <Pressable
              style={styles.outlinePinkBtn}
              onPress={() => router.push('/register')}
            >
              <Text style={styles.outlinePinkBtnText}>Create New Account</Text>
            </Pressable>
          </View>
        </View>
      ) : wishlistError && wishlist.length === 0 ? (
        <View style={styles.centerBox}>
          <View style={[styles.stateCard, { maxWidth: layout.authMaxWidth }]}>
            <Text style={styles.emptyHeart}>⚠️</Text>
            <Text style={styles.stateTitle}>Could not load wishlist</Text>
            <Text style={styles.stateBody}>{wishlistError}</Text>
            <Pressable
              style={styles.primaryPinkBtn}
              onPress={() => void refreshWishlist()}
            >
              <Text style={styles.primaryPinkBtnText}>Retry</Text>
            </Pressable>
          </View>
        </View>
      ) : wishlist.length === 0 ? (
        <View style={styles.centerBox}>
          <View style={[styles.stateCard, { maxWidth: layout.authMaxWidth }]}>
            <Text style={styles.emptyHeart}>♡</Text>
            <Text style={styles.stateTitle}>Your wishlist is empty</Text>
            <Text style={styles.stateBody}>
              Tap the heart icon on any product card to save items for later.
            </Text>
            <Pressable
              style={styles.primaryPinkBtn}
              onPress={() => router.replace('/(tabs)')}
            >
              <Text style={styles.primaryPinkBtnText}>Explore Products</Text>
            </Pressable>
          </View>
        </View>
      ) : (
        <FlatList
          key={`wishlist-grid-${cols}`}
          data={wishlist}
          keyExtractor={(item) => String(item.id)}
          renderItem={renderItem}
          numColumns={cols}
          columnWrapperStyle={
            cols > 1 ? [styles.gridRow, { gap: layout.gridGap }] : undefined
          }
          contentContainerStyle={[
            styles.gridContent,
            {
              paddingHorizontal: layout.horizontalPadding,
              maxWidth: layout.catalogMaxWidth,
              width: '100%',
              alignSelf: 'center',
            },
          ]}
          showsVerticalScrollIndicator={false}
          refreshControl={
            <RefreshControl
              refreshing={refreshing}
              onRefresh={() => void handleRefresh()}
              colors={['#F97316']}
              tintColor="#F97316"
            />
          }
        />
      )}
    </SafeAreaView>
  );
}

const styles = StyleSheet.create({
  safeArea: {
    flex: 1,
    backgroundColor: '#F8FAFC',
  },
  header: {
    paddingHorizontal: 14,
    paddingVertical: 12,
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
  backBtn: {
    width: 38,
    height: 38,
    borderRadius: 12,
    backgroundColor: '#FFF7ED',
    borderWidth: 1,
    borderColor: '#FED7AA',
    alignItems: 'center',
    justifyContent: 'center',
  },
  backBtnText: {
    fontSize: 24,
    lineHeight: 26,
    fontWeight: '800',
    color: '#0F2544',
  },
  headerCenter: {
    flex: 1,
  },
  headerTitle: {
    fontSize: 18,
    fontWeight: '900',
    color: '#30242C',
  },
  headerSubtitle: {
    fontSize: 11.5,
    fontWeight: '600',
    color: '#64748B',
    marginTop: 1,
  },
  cartPill: {
    backgroundColor: '#FFF7ED',
    borderWidth: 1,
    borderColor: '#FED7AA',
    paddingHorizontal: 12,
    paddingVertical: 8,
    borderRadius: 999,
  },
  cartPillText: {
    fontSize: 12.5,
    fontWeight: '800',
    color: '#0F2544',
  },
  gridContent: {
    padding: 14,
    paddingBottom: 32,
  },
  gridRow: {
    justifyContent: 'flex-start',
    gap: 10,
  },
  card: {
    backgroundColor: '#FFFFFF',
    borderWidth: 1,
    borderColor: '#F1DDE6',
    borderRadius: 18,
    padding: 11,
    marginBottom: 14,
    elevation: 2,
    shadowColor: '#30242C',
    shadowOpacity: 0.05,
    shadowRadius: 8,
  },
  imageBox: {
    height: 128,
    borderRadius: 14,
    backgroundColor: '#FFF9FB',
    alignItems: 'center',
    justifyContent: 'center',
    marginBottom: 10,
    position: 'relative',
    overflow: 'hidden',
  },
  productImage: {
    width: '90%',
    height: '90%',
  },
  fallbackEmoji: {
    fontSize: 40,
  },
  discountBadge: {
    position: 'absolute',
    top: 8,
    left: 8,
    backgroundColor: '#FFF7ED',
    borderWidth: 1,
    borderColor: '#F9A8D4',
    paddingHorizontal: 7,
    paddingVertical: 2,
    borderRadius: 999,
  },
  discountText: {
    fontSize: 10,
    fontWeight: '800',
    color: '#0F2544',
  },
  removeHeartBtn: {
    position: 'absolute',
    top: 8,
    right: 8,
    width: 32,
    height: 32,
    borderRadius: 16,
    backgroundColor: '#FFFFFFEE',
    borderWidth: 1,
    borderColor: '#FED7AA',
    alignItems: 'center',
    justifyContent: 'center',
  },
  removeHeartIcon: {
    fontSize: 16,
    color: '#F97316',
    lineHeight: 18,
  },
  brandLabel: {
    fontSize: 10.5,
    fontWeight: '800',
    color: '#0F2544',
    textTransform: 'uppercase',
    marginBottom: 2,
  },
  productName: {
    fontSize: 13.5,
    fontWeight: '800',
    color: '#1E293B',
    lineHeight: 18,
    minHeight: 36,
  },
  metaLabel: {
    fontSize: 11.5,
    fontWeight: '600',
    color: '#64748B',
    marginTop: 3,
  },
  priceRow: {
    flexDirection: 'row',
    alignItems: 'baseline',
    gap: 6,
    marginTop: 8,
    marginBottom: 10,
  },
  priceText: {
    fontSize: 16,
    fontWeight: '900',
    color: '#0F2544',
  },
  originalPriceText: {
    fontSize: 12,
    color: '#94A3B8',
    textDecorationLine: 'line-through',
    fontWeight: '600',
  },
  addCartBtn: {
    marginTop: 'auto',
    backgroundColor: '#F97316',
    borderRadius: 12,
    paddingVertical: 10,
    paddingHorizontal: 8,
    alignItems: 'center',
    justifyContent: 'center',
  },
  addCartBtnDisabled: {
    backgroundColor: '#CBD5E1',
  },
  addCartText: {
    color: '#FFFFFF',
    fontSize: 12,
    fontWeight: '800',
  },
  centerBox: {
    flex: 1,
    padding: 22,
    alignItems: 'center',
    justifyContent: 'center',
  },
  loadingText: {
    marginTop: 12,
    color: '#64748B',
    fontSize: 14,
    fontWeight: '600',
  },
  stateCard: {
    width: '100%',
    backgroundColor: '#FFFFFF',
    borderWidth: 1,
    borderColor: '#F1DDE6',
    borderRadius: 22,
    padding: 26,
    alignItems: 'center',
  },
  emptyHeart: {
    fontSize: 42,
    color: '#F97316',
    marginBottom: 10,
  },
  stateTitle: {
    fontSize: 19,
    fontWeight: '900',
    color: '#1E293B',
    textAlign: 'center',
    marginBottom: 6,
  },
  stateBody: {
    fontSize: 13.5,
    lineHeight: 20,
    color: '#64748B',
    textAlign: 'center',
    marginBottom: 18,
  },
  primaryPinkBtn: {
    width: '100%',
    backgroundColor: '#F97316',
    borderRadius: 14,
    paddingVertical: 13,
    alignItems: 'center',
    marginBottom: 10,
  },
  primaryPinkBtnText: {
    color: '#FFFFFF',
    fontSize: 14.5,
    fontWeight: '800',
  },
  outlinePinkBtn: {
    width: '100%',
    backgroundColor: '#FFF7ED',
    borderWidth: 1,
    borderColor: '#FED7AA',
    borderRadius: 14,
    paddingVertical: 12,
    alignItems: 'center',
  },
  outlinePinkBtnText: {
    color: '#0F2544',
    fontSize: 14,
    fontWeight: '800',
  },
});

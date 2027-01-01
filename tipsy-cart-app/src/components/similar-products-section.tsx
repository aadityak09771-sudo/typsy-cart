import { Ionicons } from '@expo/vector-icons';
import { Image as ExpoImage } from 'expo-image';
import React, { useEffect, useRef, useState } from 'react';
import {
  ActivityIndicator,
  FlatList,
  Platform,
  StyleSheet,
  Text,
  TouchableOpacity,
  View,
} from 'react-native';

import { useStore } from '@/context/store-context';
import { useResponsiveLayout } from '@/hooks/use-responsive-layout';
import {
  CatalogProduct,
  formatINR,
  optimizeThumbnailUrl,
} from '@/services/catalog';

type SimilarProductsSectionProps = {
  currentProduct: CatalogProduct;
  items: CatalogProduct[];
  loading: boolean;
  error: string;
  onRetry: () => void;
  onOpenProduct: (item: CatalogProduct) => void;
  onViewAllCategory?: () => void;
};

type SimilarProductCardProps = {
  item: CatalogProduct;
  cardWidth: number;
  cartLoaded: boolean;
  qtyInCart: number;
  onOpenProduct: (item: CatalogProduct) => void;
  onAddToCart: (item: CatalogProduct) => void;
  onChangeQuantity: (productId: number, delta: number) => void;
};

const SimilarProductCard = React.memo(function SimilarProductCard({
  item,
  cardWidth,
  cartLoaded,
  qtyInCart,
  onOpenProduct,
  onAddToCart,
  onChangeQuantity,
}: SimilarProductCardProps) {
  const [failedUri, setFailedUri] = useState('');

  const thumbUrl = optimizeThumbnailUrl(item.image_url, 320);
  const imgFailed = Boolean(thumbUrl && failedUri === thumbUrl);
  const effectiveInStock = item.is_variable
    ? item.is_available &&
      item.variants.some((v) => v.is_available && v.stock > 0)
    : item.is_available && item.stock > 0;
  const showDiscount =
    !item.is_variable &&
    item.original_price > item.price &&
    item.discount_percentage > 0;
  const variableHasDiscount =
    item.is_variable && item.discount_percentage > 0;

  return (
    <TouchableOpacity
      style={[styles.card, { width: cardWidth }]}
      activeOpacity={0.9}
      onPress={() => onOpenProduct(item)}
    >
      <View style={styles.imageBox}>
        {thumbUrl && !imgFailed ? (
          <ExpoImage
            source={{ uri: thumbUrl }}
            style={styles.image}
            contentFit="contain"
            cachePolicy="memory-disk"
            recyclingKey={`${item.id}:${thumbUrl}`}
            onError={() => setFailedUri(thumbUrl)}
          />
        ) : (
          <View style={styles.imageFallback}>
            <Ionicons name="bag-handle-outline" size={28} color="#94A3B8" />
          </View>
        )}

        {(showDiscount || variableHasDiscount) && (
          <View style={styles.discountBadge}>
            <Text style={styles.discountBadgeText}>
              {Math.round(item.discount_percentage)}% OFF
            </Text>
          </View>
        )}
      </View>

      <Text style={styles.metaLabel} numberOfLines={1}>
        {item.brand || item.subcategory || item.category}
      </Text>

      <Text style={styles.nameText} numberOfLines={2}>
        {item.name}
      </Text>

      <View style={styles.priceRow}>
        <Text style={styles.priceText} numberOfLines={1}>
          {item.is_variable && item.price_range_display
            ? item.price_range_display
            : formatINR(item.price)}
        </Text>
        {showDiscount ? (
          <Text style={styles.mrpText} numberOfLines={1}>
            {formatINR(item.original_price)}
          </Text>
        ) : null}
      </View>

      <View
        style={[
          styles.stockPill,
          effectiveInStock ? styles.stockPillIn : styles.stockPillOut,
        ]}
      >
        <Text
          style={[
            styles.stockPillText,
            effectiveInStock ? styles.stockPillTextIn : styles.stockPillTextOut,
          ]}
        >
          {effectiveInStock ? 'IN STOCK' : 'OUT OF STOCK'}
        </Text>
      </View>

      {item.is_variable ? (
        <TouchableOpacity
          style={[styles.ctaBtn, styles.optionsBtn]}
          activeOpacity={0.85}
          onPress={() => onOpenProduct(item)}
        >
          <Text style={styles.ctaBtnText}>Select Options →</Text>
        </TouchableOpacity>
      ) : !effectiveInStock ? (
        <View style={[styles.ctaBtn, styles.outBtn]}>
          <Text style={styles.outBtnText}>Out of Stock</Text>
        </View>
      ) : qtyInCart > 0 ? (
        <View style={styles.stepperRow}>
          <TouchableOpacity
            style={styles.stepperBtn}
            disabled={!cartLoaded}
            onPress={() => onChangeQuantity(item.id, -1)}
            activeOpacity={0.85}
          >
            <Ionicons name="remove" size={14} color="#FFFFFF" />
          </TouchableOpacity>
          <Text style={styles.stepperQtyText}>{qtyInCart}</Text>
          <TouchableOpacity
            style={[
              styles.stepperBtn,
              (!cartLoaded || qtyInCart >= item.stock) && styles.disabledBtn,
            ]}
            disabled={!cartLoaded || qtyInCart >= item.stock}
            onPress={() => onChangeQuantity(item.id, 1)}
            activeOpacity={0.85}
          >
            <Ionicons name="add" size={14} color="#FFFFFF" />
          </TouchableOpacity>
        </View>
      ) : (
        <TouchableOpacity
          style={[styles.ctaBtn, !cartLoaded && styles.disabledBtn]}
          disabled={!cartLoaded}
          onPress={() => onAddToCart(item)}
          activeOpacity={0.88}
        >
          <Text style={styles.ctaBtnText}>Add to Cart</Text>
        </TouchableOpacity>
      )}
    </TouchableOpacity>
  );
});

export function SimilarProductsSection({
  currentProduct,
  items,
  loading,
  error,
  onRetry,
  onOpenProduct,
  onViewAllCategory,
}: SimilarProductsSectionProps) {
  const layout = useResponsiveLayout();
  const cardWidth = layout.similarCardWidth;
  const listRef = useRef<FlatList<CatalogProduct> | null>(null);

  const {
    cartLoaded,
    addToCart,
    changeQuantity,
    getProductInCartQty,
  } = useStore();

  useEffect(() => {
    listRef.current?.scrollToOffset({ offset: 0, animated: false });
  }, [currentProduct.id]);

  const filteredItems = items.filter((item) => item.id !== currentProduct.id);

  return (
    <View style={styles.section}>
      <View style={styles.headerRow}>
        <View style={styles.headerTextCol}>
          <Text style={styles.eyebrow}>RECOMMENDED FOR YOU</Text>
          <Text style={styles.title}>Similar Products</Text>
        </View>
        {currentProduct.category && onViewAllCategory ? (
          <TouchableOpacity
            style={styles.categoryTagBtn}
            onPress={onViewAllCategory}
            activeOpacity={0.85}
          >
            <Text style={styles.categoryTagText} numberOfLines={1}>
              View All in {currentProduct.category} →
            </Text>
          </TouchableOpacity>
        ) : currentProduct.category ? (
          <View style={styles.categoryTag}>
            <Text style={styles.categoryTagText} numberOfLines={1}>
              {currentProduct.category}
            </Text>
          </View>
        ) : null}
      </View>

      {loading && filteredItems.length === 0 ? (
        <View style={styles.stateCard}>
          <ActivityIndicator size="small" color="#0F2544" />
          <Text style={styles.stateText}>Loading similar products...</Text>
        </View>
      ) : error && filteredItems.length === 0 ? (
        <View style={styles.stateCard}>
          <Ionicons name="alert-circle-outline" size={24} color="#DC2626" />
          <Text style={styles.errorText}>{error}</Text>
          <TouchableOpacity
            style={styles.retryBtn}
            onPress={onRetry}
            activeOpacity={0.85}
          >
            <Text style={styles.retryBtnText}>Retry</Text>
          </TouchableOpacity>
        </View>
      ) : filteredItems.length === 0 ? (
        <View style={styles.stateCard}>
          <Ionicons name="sparkles-outline" size={22} color="#64748B" />
          <Text style={styles.stateText}>
            No other similar products in {currentProduct.category || 'this category'} right now.
          </Text>
        </View>
      ) : (
        <FlatList
          ref={listRef}
          horizontal
          data={filteredItems}
          keyExtractor={(item) => String(item.id)}
          showsHorizontalScrollIndicator={false}
          contentContainerStyle={[
            styles.listContent,
            { paddingHorizontal: layout.horizontalPadding, gap: layout.gridGap },
          ]}
          snapToInterval={cardWidth + layout.gridGap}
          decelerationRate="fast"
          snapToAlignment="start"
          initialNumToRender={4}
          maxToRenderPerBatch={4}
          windowSize={5}
          removeClippedSubviews={Platform.OS === 'android'}
          renderItem={({ item }) => (
            <SimilarProductCard
              item={item}
              cardWidth={cardWidth}
              cartLoaded={cartLoaded}
              qtyInCart={getProductInCartQty(item.id, null)}
              onOpenProduct={onOpenProduct}
              onAddToCart={(target) => addToCart(target, null)}
              onChangeQuantity={(pid, delta) => changeQuantity(pid, null, delta)}
            />
          )}
        />
      )}
    </View>
  );
}

const styles = StyleSheet.create({
  section: {
    marginTop: 18,
    paddingTop: 14,
    paddingBottom: 6,
    backgroundColor: '#FFFFFF',
    borderRadius: 18,
    borderWidth: 1,
    borderColor: '#E2E8F0',
  },
  headerRow: {
    paddingHorizontal: 14,
    marginBottom: 12,
    flexDirection: 'row',
    flexWrap: 'wrap',
    alignItems: 'center',
    justifyContent: 'space-between',
    gap: 10,
  },
  headerTextCol: {
    flex: 1,
    minWidth: 0,
  },
  eyebrow: {
    fontSize: 10,
    fontWeight: '800',
    letterSpacing: 0.7,
    color: '#EA580C',
  },
  title: {
    fontSize: 17,
    fontWeight: '900',
    color: '#0F2544',
    marginTop: 1,
  },
  categoryTag: {
    maxWidth: 150,
    backgroundColor: '#FFF7ED',
    borderWidth: 1,
    borderColor: '#FED7AA',
    borderRadius: 999,
    paddingHorizontal: 10,
    paddingVertical: 4,
  },
  categoryTagBtn: {
    maxWidth: 195,
    backgroundColor: '#FFF7ED',
    borderWidth: 1,
    borderColor: '#F97316',
    borderRadius: 999,
    paddingHorizontal: 11,
    paddingVertical: 5,
  },
  categoryTagText: {
    fontSize: 11,
    fontWeight: '800',
    color: '#9A3412',
  },
  listContent: {
    paddingHorizontal: 14,
    paddingBottom: 8,
    gap: 10,
  },
  card: {
    backgroundColor: '#FFFFFF',
    borderRadius: 16,
    borderWidth: 1,
    borderColor: '#E2E8F0',
    padding: 10,
    gap: 5,
  },
  imageBox: {
    height: 112,
    borderRadius: 12,
    backgroundColor: '#F8FAFC',
    alignItems: 'center',
    justifyContent: 'center',
    overflow: 'hidden',
    position: 'relative',
  },
  image: {
    width: '90%',
    height: '90%',
  },
  imageFallback: {
    flex: 1,
    alignItems: 'center',
    justifyContent: 'center',
  },
  discountBadge: {
    position: 'absolute',
    top: 6,
    left: 6,
    backgroundColor: '#F97316',
    borderRadius: 6,
    paddingHorizontal: 6,
    paddingVertical: 2,
  },
  discountBadgeText: {
    color: '#FFFFFF',
    fontSize: 9.5,
    fontWeight: '900',
  },
  metaLabel: {
    fontSize: 10,
    fontWeight: '800',
    color: '#EA580C',
    textTransform: 'uppercase',
    marginTop: 2,
  },
  nameText: {
    fontSize: 13,
    fontWeight: '800',
    color: '#0F172A',
    minHeight: 34,
    lineHeight: 17,
  },
  priceRow: {
    flexDirection: 'row',
    alignItems: 'center',
    gap: 6,
  },
  priceText: {
    fontSize: 14.5,
    fontWeight: '900',
    color: '#0F2544',
  },
  mrpText: {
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
  stockPillIn: {
    backgroundColor: '#DCFCE7',
  },
  stockPillOut: {
    backgroundColor: '#FEE2E2',
  },
  stockPillText: {
    fontSize: 9.5,
    fontWeight: '800',
  },
  stockPillTextIn: {
    color: '#166534',
  },
  stockPillTextOut: {
    color: '#991B1B',
  },
  ctaBtn: {
    marginTop: 4,
    backgroundColor: '#0F2544',
    borderRadius: 10,
    paddingVertical: 9,
    alignItems: 'center',
  },
  optionsBtn: {
    backgroundColor: '#EA580C',
  },
  outBtn: {
    backgroundColor: '#F1F5F9',
  },
  outBtnText: {
    color: '#64748B',
    fontSize: 11.5,
    fontWeight: '800',
  },
  disabledBtn: {
    opacity: 0.45,
  },
  ctaBtnText: {
    color: '#FFFFFF',
    fontSize: 11.5,
    fontWeight: '800',
  },
  stepperRow: {
    marginTop: 4,
    flexDirection: 'row',
    alignItems: 'center',
    justifyContent: 'space-between',
    backgroundColor: '#0F2544',
    borderRadius: 10,
    paddingHorizontal: 5,
    paddingVertical: 4,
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
  stateCard: {
    marginHorizontal: 14,
    marginBottom: 10,
    paddingVertical: 18,
    paddingHorizontal: 14,
    borderRadius: 12,
    backgroundColor: '#F8FAFC',
    borderWidth: 1,
    borderColor: '#E2E8F0',
    alignItems: 'center',
    gap: 8,
  },
  stateText: {
    fontSize: 12.5,
    color: '#64748B',
    fontWeight: '600',
    textAlign: 'center',
  },
  errorText: {
    fontSize: 12.5,
    color: '#991B1B',
    fontWeight: '700',
    textAlign: 'center',
  },
  retryBtn: {
    backgroundColor: '#0F2544',
    paddingHorizontal: 14,
    paddingVertical: 7,
    borderRadius: 8,
  },
  retryBtnText: {
    color: '#FFFFFF',
    fontSize: 12,
    fontWeight: '800',
  },
});

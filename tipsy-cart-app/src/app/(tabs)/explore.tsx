import { Ionicons, MaterialCommunityIcons } from '@expo/vector-icons';
import { Image as ExpoImage } from 'expo-image';
import { useFocusEffect, useRouter } from 'expo-router';
import React, { useCallback, useEffect, useMemo, useState } from 'react';
import {
  ActivityIndicator,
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
  TouchableOpacity,
  View,
} from 'react-native';
import { useSafeAreaInsets } from 'react-native-safe-area-context';

import { ProductCardGallery } from '@/components/product-card-gallery';
import { StoreHeader } from '@/components/store-header';
import { useStore } from '@/context/store-context';
import { useResponsiveLayout } from '@/hooks/use-responsive-layout';
import {
  CatalogProduct,
  Category,
  fetchSearchSuggestions,
  formatINR,
  getProductGalleryImages,
  normalizeCatalogLabel,
  optimizeThumbnailUrl,
  SearchSuggestionsResponse,
  Subcategory,
} from '@/services/catalog';
import { getCategoryVectorIcon } from '@/utils/category-icons';

const EXPLORE_PAGE_SIZE = 20;

export default function ExploreScreen() {
  const insets = useSafeAreaInsets();
  const layout = useResponsiveLayout();
  const cols = layout.productCols;
  const cardWidth = layout.getGridCardWidth(cols);
  const galleryCardWidth = Math.max(100, cardWidth - 20);
  const galleryHeight = layout.productGalleryHeight;
  const catGridCols = layout.categoryCols;
  const catGridCardWidth = layout.getGridCardWidth(catGridCols);
  const subCardWidth = layout.isTablet ? 108 : 92;
  const router = useRouter();
  const {
    categories,
    categoriesLoading,
    categoriesError,
    refreshCategories,
    products,
    productsLoading,
    productsError,
    refreshProducts,
    cartLoaded,
    addToCart,
    changeQuantity,
    getProductInCartQty,
    wishlistTogglingIds,
    isWishlisted,
    toggleWishlist,
  } = useStore();

  const [searchText, setSearchText] = useState('');
  const [selectedCategoryId, setSelectedCategoryId] = useState<number | null>(
    null
  );
  const [selectedSubcategoryId, setSelectedSubcategoryId] = useState<
    number | 'all' | null
  >(null);
  const [sortMode, setSortMode] = useState<
    'default' | 'price_asc' | 'price_desc' | 'discount'
  >('default');
  const [inStockOnly, setInStockOnly] = useState(false);
  const [refreshing, setRefreshing] = useState(false);
  const [visibleCount, setVisibleCount] = useState(EXPLORE_PAGE_SIZE);
  const [suggestionsLoading, setSuggestionsLoading] = useState(false);
  const [suggestionsError, setSuggestionsError] = useState('');
  const [suggestions, setSuggestions] =
    useState<SearchSuggestionsResponse | null>(null);

  const trimmedQuery = searchText.trim();

  useEffect(() => {
    if (trimmedQuery.length < 2) {
      const resetTimer = setTimeout(() => {
        setSuggestions(null);
        setSuggestionsError('');
        setSuggestionsLoading(false);
      }, 0);
      return () => clearTimeout(resetTimer);
    }

    let active = true;
    const timer = setTimeout(() => {
      async function loadSuggestions() {
        try {
          setSuggestionsLoading(true);
          setSuggestionsError('');
          const data = await fetchSearchSuggestions(trimmedQuery);
          if (active) {
            setSuggestions(data);
          }
        } catch {
          if (active) {
            setSuggestionsError('Could not load suggestions.');
          }
        } finally {
          if (active) {
            setSuggestionsLoading(false);
          }
        }
      }
      void loadSuggestions();
    }, 300);

    return () => {
      active = false;
      clearTimeout(timer);
    };
  }, [trimmedQuery]);

  const selectedCategory = useMemo(
    () => categories.find((c) => c.id === selectedCategoryId) ?? null,
    [categories, selectedCategoryId]
  );

  const selectedSubcategory = useMemo(() => {
    if (!selectedCategory || selectedSubcategoryId == null || selectedSubcategoryId === 'all') {
      return null;
    }
    return (
      selectedCategory.subcategories.find(
        (s) => s.id === selectedSubcategoryId
      ) ?? null
    );
  }, [selectedCategory, selectedSubcategoryId]);

  useFocusEffect(
    useCallback(() => {
      const sub = BackHandler.addEventListener('hardwareBackPress', () => {
        if (selectedSubcategory) {
          setSelectedSubcategoryId('all');
          return true;
        }
        if (selectedCategoryId !== null) {
          setSelectedCategoryId(null);
          setSelectedSubcategoryId(null);
          return true;
        }
        router.replace('/(tabs)');
        return true;
      });
      return () => sub.remove();
    }, [router, selectedCategoryId, selectedSubcategory])
  );

  const filteredCategories = useMemo(() => {
    if (!trimmedQuery) {
      return categories;
    }
    const q = trimmedQuery.toLowerCase();
    return categories.filter((cat) => {
      if (
        cat.name.toLowerCase().includes(q) ||
        cat.description.toLowerCase().includes(q)
      ) {
        return true;
      }
      return cat.subcategories.some((sub) =>
        sub.name.toLowerCase().includes(q)
      );
    });
  }, [categories, trimmedQuery]);

  const productCountByCategory = useMemo(() => {
    const map = new Map<string, number>();
    for (const p of products) {
      if (p.category_id != null) {
        const idKey = `id:${p.category_id}`;
        map.set(idKey, (map.get(idKey) ?? 0) + 1);
      }
      const slugKey = (p.category_slug || '').trim().toLowerCase();
      if (slugKey) {
        const k = `slug:${slugKey}`;
        map.set(k, (map.get(k) ?? 0) + 1);
      }
      const nameKey = normalizeCatalogLabel(p.category || '');
      if (nameKey) {
        const k = `name:${nameKey}`;
        map.set(k, (map.get(k) ?? 0) + 1);
      }
    }
    return map;
  }, [products]);

  const categoryProducts = useMemo(() => {
    if (!selectedCategory) {
      return [];
    }
    const q = trimmedQuery.toLowerCase();
    const filtered = products.filter((p) => {
      const catMatch =
        p.category_id === selectedCategory.id ||
        p.category_slug.toLowerCase() === selectedCategory.slug.toLowerCase() ||
        normalizeCatalogLabel(p.category) ===
          normalizeCatalogLabel(selectedCategory.name);
      if (!catMatch) {
        return false;
      }
      if (selectedSubcategory) {
        const subMatch =
          p.subcategory_id === selectedSubcategory.id ||
          (Boolean(p.subcategory_slug) &&
            p.subcategory_slug.toLowerCase() ===
              selectedSubcategory.slug.toLowerCase()) ||
          normalizeCatalogLabel(p.subcategory) ===
            normalizeCatalogLabel(selectedSubcategory.name);
        if (!subMatch) {
          return false;
        }
      }
      if (inStockOnly && !(p.is_available && p.stock > 0)) {
        return false;
      }
      if (
        q &&
        !p.name.toLowerCase().includes(q) &&
        !p.brand.toLowerCase().includes(q) &&
        !p.subcategory.toLowerCase().includes(q)
      ) {
        return false;
      }
      return true;
    });

    if (sortMode === 'price_asc') {
      return [...filtered].sort((a, b) => a.price - b.price);
    }
    if (sortMode === 'price_desc') {
      return [...filtered].sort((a, b) => b.price - a.price);
    }
    if (sortMode === 'discount') {
      return [...filtered].sort(
        (a, b) => b.discount_percentage - a.discount_percentage
      );
    }
    return filtered;
  }, [
    products,
    selectedCategory,
    selectedSubcategory,
    trimmedQuery,
    inStockOnly,
    sortMode,
  ]);

  const handleRefresh = useCallback(async () => {
    setRefreshing(true);
    try {
      await Promise.all([refreshCategories(), refreshProducts()]);
    } finally {
      setRefreshing(false);
    }
  }, [refreshCategories, refreshProducts]);

  const handleSelectParentCategory = useCallback((cat: Category) => {
    setSelectedCategoryId(cat.id);
    setSelectedSubcategoryId('all');
    setSortMode('default');
    setInStockOnly(false);
    setVisibleCount(EXPLORE_PAGE_SIZE);
  }, []);

  const handleSelectSubcategory = useCallback((sub: Subcategory | 'all') => {
    setSelectedSubcategoryId(sub === 'all' ? 'all' : sub.id);
    setVisibleCount(EXPLORE_PAGE_SIZE);
  }, []);

  const submitSearchToHome = useCallback((queryOverride?: string) => {
    Keyboard.dismiss();
    const q = (queryOverride ?? trimmedQuery).trim();
    if (!q) {
      return;
    }
    router.push({
      pathname: '/(tabs)',
      params: { q },
    });
  }, [router, trimmedQuery]);

  const openSuggestedCategory = useCallback((categoryName: string) => {
    const matched = categories.find(
      (c) =>
        normalizeCatalogLabel(c.name) === normalizeCatalogLabel(categoryName)
    );
    if (matched) {
      handleSelectParentCategory(matched);
      return;
    }
    router.push({
      pathname: '/(tabs)',
      params: { categoryName },
    });
  }, [categories, handleSelectParentCategory, router]);

  const paginatedCategoryProducts = useMemo(
    () => categoryProducts.slice(0, visibleCount),
    [categoryProducts, visibleCount]
  );

  const hasMoreCategoryProducts = categoryProducts.length > visibleCount;

  const showCategoryProductsGrid = Boolean(
    selectedCategory &&
      (selectedSubcategory ||
        selectedSubcategoryId === 'all' ||
        selectedCategory.subcategories.length === 0)
  );

  const renderProductCard = useCallback(({ item }: { item: CatalogProduct }) => {
    const galleryImages = getProductGalleryImages(item);
    const qtyInCart = getProductInCartQty(item.id, null);
    const wishlisted = isWishlisted(item.id);
    const wishlistBusy = Boolean(wishlistTogglingIds[item.id]);
    const inStock = item.is_available && item.stock > 0;
    const showDiscount =
      item.original_price > item.price && item.discount_percentage > 0;
    const openDetail = () =>
      router.push({
        pathname: '/product/[id]',
        params: { id: String(item.id) },
      });

    return (
      <TouchableOpacity
        style={[styles.productCard, { width: cardWidth }]}
        activeOpacity={0.9}
        onPress={openDetail}
      >
        <View style={[styles.productImageBox, { height: galleryHeight }]}>
          <ProductCardGallery
            images={galleryImages}
            height={galleryHeight}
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
          <TouchableOpacity
            style={styles.wishlistBtn}
            disabled={wishlistBusy}
            onPress={() => void toggleWishlist(item, null)}
          >
            <Ionicons
              name={wishlisted ? 'heart' : 'heart-outline'}
              size={15}
              color={wishlisted ? '#EF4444' : '#475569'}
            />
          </TouchableOpacity>
        </View>

        <Text style={styles.productSubLabel} numberOfLines={1}>
          {item.subcategory || item.category}
        </Text>
        <Text style={styles.productName} numberOfLines={2}>
          {item.name}
        </Text>

        <View style={styles.priceRow}>
          <Text style={styles.productPrice}>{formatINR(item.price)}</Text>
          {showDiscount ? (
            <Text style={styles.productOrigPrice}>
              {formatINR(item.original_price)}
            </Text>
          ) : null}
        </View>

        <View
          style={[
            styles.stockPill,
            inStock ? styles.stockPillIn : styles.stockPillOut,
          ]}
        >
          <Text
            style={[
              styles.stockPillText,
              inStock ? styles.stockPillTextIn : styles.stockPillTextOut,
            ]}
          >
            {inStock ? 'IN STOCK' : 'OUT OF STOCK'}
          </Text>
        </View>

        {item.is_variable ? (
          <TouchableOpacity
            style={[styles.addBtn, styles.optionsBtn]}
            onPress={() =>
              router.push({
                pathname: '/product/[id]',
                params: { id: String(item.id) },
              })
            }
          >
            <Text style={styles.addBtnText}>Select Options</Text>
          </TouchableOpacity>
        ) : qtyInCart > 0 ? (
          <View style={styles.stepperRow}>
            <TouchableOpacity
              style={styles.stepperBtn}
              disabled={!cartLoaded}
              onPress={() => changeQuantity(item.id, null, -1)}
            >
              <Ionicons name="remove" size={14} color="#FFFFFF" />
            </TouchableOpacity>
            <Text style={styles.stepperQtyText}>{qtyInCart}</Text>
            <TouchableOpacity
              style={[
                styles.stepperBtn,
                (!cartLoaded || !inStock || qtyInCart >= item.stock) &&
                  styles.disabledBtn,
              ]}
              disabled={!cartLoaded || !inStock || qtyInCart >= item.stock}
              onPress={() => changeQuantity(item.id, null, 1)}
            >
              <Ionicons name="add" size={14} color="#FFFFFF" />
            </TouchableOpacity>
          </View>
        ) : (
          <TouchableOpacity
            style={[
              styles.addBtn,
              (!inStock || !cartLoaded) && styles.disabledBtn,
            ]}
            disabled={!inStock || !cartLoaded}
            onPress={() => addToCart(item, null)}
          >
            <Text style={styles.addBtnText}>Add to Cart</Text>
          </TouchableOpacity>
        )}
      </TouchableOpacity>
    );
  }, [addToCart, cardWidth, cartLoaded, changeQuantity, galleryCardWidth, galleryHeight, getProductInCartQty, isWishlisted, router, toggleWishlist, wishlistTogglingIds]);

  const categoryHeaderNode = selectedCategory ? (
    <View style={styles.drilldownWrap}>
      <View style={styles.drilldownHeaderBar}>
        <TouchableOpacity
          style={styles.backPill}
          onPress={() => {
            setSelectedCategoryId(null);
            setSelectedSubcategoryId(null);
          }}
          activeOpacity={0.85}
        >
          <Ionicons name="arrow-back" size={16} color="#0F2544" />
          <Text style={styles.backPillText}>All Categories</Text>
        </TouchableOpacity>

        <TouchableOpacity
          style={styles.viewAllChip}
          onPress={() => handleSelectSubcategory('all')}
          activeOpacity={0.85}
        >
          <Text style={styles.viewAllChipText}>View All</Text>
        </TouchableOpacity>
      </View>

      <View style={styles.categoryBanner}>
        <ExpoImage
          source={{
            uri: optimizeThumbnailUrl(selectedCategory.image_url, 240) || undefined,
          }}
          style={styles.bannerImage}
          contentFit="cover"
          cachePolicy="memory-disk"
          recyclingKey={selectedCategory.image_url}
        />
        <View style={styles.bannerCopy}>
          <Text style={styles.bannerEyebrow}>CATEGORY</Text>
          <Text style={styles.bannerTitle}>{selectedCategory.name}</Text>
          {selectedCategory.description ? (
            <Text style={styles.bannerDesc} numberOfLines={2}>
              {selectedCategory.description}
            </Text>
          ) : null}
        </View>
      </View>

      {selectedCategory.subcategories.length > 0 ? (
        <View style={styles.subSection}>
          <View style={styles.subSectionHeader}>
            <Text style={styles.subSectionTitle}>Shop by Subcategory</Text>
            <Text style={styles.subSectionCount}>
              {selectedCategory.subcategories.length} subcategories
            </Text>
          </View>

          <ScrollView
            horizontal
            showsHorizontalScrollIndicator={false}
            contentContainerStyle={styles.subScrollContent}
          >
            {selectedCategory.subcategories.map((sub) => {
              const isActive = selectedSubcategory?.id === sub.id;
              const subImg = optimizeThumbnailUrl(
                sub.image_url || selectedCategory.image_url,
                200
              );
              const iconName = getCategoryVectorIcon(sub.slug || sub.name);
              return (
                <TouchableOpacity
                  key={sub.id}
                  style={[
                    styles.subCard,
                    { width: subCardWidth },
                    isActive && styles.subCardActive,
                  ]}
                  onPress={() => handleSelectSubcategory(sub)}
                  activeOpacity={0.85}
                >
                  <View style={styles.subImgWrap}>
                    {subImg ? (
                      <ExpoImage
                        source={{ uri: subImg }}
                        style={styles.subImg}
                        contentFit="cover"
                        cachePolicy="memory-disk"
                        recyclingKey={subImg}
                      />
                    ) : (
                      <MaterialCommunityIcons
                        name={iconName}
                        size={26}
                        color="#0F2544"
                      />
                    )}
                  </View>
                  <Text
                    style={[
                      styles.subCardName,
                      isActive && styles.subCardNameActive,
                    ]}
                    numberOfLines={2}
                  >
                    {sub.name}
                  </Text>
                </TouchableOpacity>
              );
            })}
          </ScrollView>
        </View>
      ) : null}

      {showCategoryProductsGrid ? (
        <View style={styles.productsSection}>
          <ScrollView
            horizontal
            showsHorizontalScrollIndicator={false}
            contentContainerStyle={styles.filterChipsRow}
          >
            {(
              [
                { key: 'default', label: 'Relevance' },
                { key: 'price_asc', label: 'Price: Low-High' },
                { key: 'price_desc', label: 'Price: High-Low' },
                { key: 'discount', label: 'Top Discount' },
              ] as const
            ).map((opt) => (
              <TouchableOpacity
                key={opt.key}
                style={[
                  styles.filterChip,
                  sortMode === opt.key && styles.filterChipActive,
                ]}
                onPress={() => setSortMode(opt.key)}
              >
                <Text
                  style={[
                    styles.filterChipText,
                    sortMode === opt.key && styles.filterChipTextActive,
                  ]}
                >
                  {opt.label}
                </Text>
              </TouchableOpacity>
            ))}
            <TouchableOpacity
              style={[styles.filterChip, inStockOnly && styles.filterChipActive]}
              onPress={() => setInStockOnly((v) => !v)}
            >
              <Text
                style={[
                  styles.filterChipText,
                  inStockOnly && styles.filterChipTextActive,
                ]}
              >
                In Stock Only
              </Text>
            </TouchableOpacity>
          </ScrollView>

          <View style={styles.subSectionHeader}>
            <Text style={styles.subSectionTitle}>
              {selectedSubcategory
                ? selectedSubcategory.name
                : `All ${selectedCategory.name}`}
            </Text>
            <Text style={styles.subSectionCount}>
              {categoryProducts.length} items
            </Text>
          </View>
        </View>
      ) : null}
    </View>
  ) : null;

  return (
    <View style={[styles.safeArea, { paddingTop: insets.top }]}>
      <StatusBar barStyle="dark-content" />

      <StoreHeader
        searchValue={searchText}
        onChangeSearch={setSearchText}
        onSubmitSearch={() => submitSearchToHome()}
        suggestions={suggestions}
        suggestionsLoading={suggestionsLoading}
        suggestionsError={suggestionsError}
        onSelectCategory={openSuggestedCategory}
        onSelectProduct={(productId) =>
          router.push({
            pathname: '/product/[id]',
            params: {
              id: String(productId),
              ...(trimmedQuery ? { q: trimmedQuery } : {}),
            },
          })
        }
        onPressLogo={() => router.push('/(tabs)')}
      />

      {selectedCategory ? (
        <FlatList
          key={`explore-grid-${cols}`}
          style={styles.container}
          data={showCategoryProductsGrid ? paginatedCategoryProducts : []}
          keyExtractor={(item) => String(item.id)}
          renderItem={renderProductCard}
          numColumns={cols}
          columnWrapperStyle={
            cols > 1 ? [styles.productsGrid, { gap: layout.gridGap }] : undefined
          }
          contentContainerStyle={[
            styles.contentContainer,
            {
              paddingHorizontal: layout.horizontalPadding,
              maxWidth: layout.catalogMaxWidth,
              width: '100%',
              alignSelf: 'center',
            },
          ]}
          showsVerticalScrollIndicator={false}
          keyboardShouldPersistTaps="handled"
          initialNumToRender={8}
          maxToRenderPerBatch={8}
          windowSize={5}
          removeClippedSubviews={Platform.OS === 'android'}
          onEndReachedThreshold={0.4}
          onEndReached={() => {
            if (hasMoreCategoryProducts) {
              setVisibleCount((prev) => prev + EXPLORE_PAGE_SIZE);
            }
          }}
          refreshControl={
            <RefreshControl
              refreshing={refreshing}
              onRefresh={() => void handleRefresh()}
              colors={['#0F2544', '#F97316']}
              tintColor="#0F2544"
            />
          }
          ListHeaderComponent={categoryHeaderNode ?? undefined}
          ListEmptyComponent={
            showCategoryProductsGrid ? (
              productsLoading && products.length === 0 ? (
                <View style={styles.stateCard}>
                  <ActivityIndicator size="large" color="#0F2544" />
                  <Text style={styles.stateTitle}>Loading products...</Text>
                </View>
              ) : productsError && products.length === 0 ? (
                <View style={styles.stateCard}>
                  <Ionicons name="alert-circle-outline" size={32} color="#DC2626" />
                  <Text style={styles.stateTitle}>Could not load products</Text>
                  <Text style={styles.stateText}>{productsError}</Text>
                  <TouchableOpacity
                    style={styles.retryBtn}
                    onPress={() => void refreshProducts()}
                  >
                    <Text style={styles.retryBtnText}>Retry</Text>
                  </TouchableOpacity>
                </View>
              ) : (
                <View style={styles.stateCard}>
                  <Ionicons name="cube-outline" size={32} color="#64748B" />
                  <Text style={styles.stateTitle}>No products found</Text>
                  <Text style={styles.stateText}>
                    No active products in this selection right now.
                  </Text>
                </View>
              )
            ) : undefined
          }
          ListFooterComponent={
            showCategoryProductsGrid && hasMoreCategoryProducts ? (
              <Pressable
                style={styles.loadMoreBtn}
                onPress={() => setVisibleCount((prev) => prev + EXPLORE_PAGE_SIZE)}
              >
                <Text style={styles.loadMoreBtnText}>
                  Load More ({categoryProducts.length - paginatedCategoryProducts.length} remaining)
                </Text>
              </Pressable>
            ) : undefined
          }
        />
      ) : (
        <ScrollView
          style={styles.container}
          contentContainerStyle={[
            styles.contentContainer,
            {
              maxWidth: layout.catalogMaxWidth,
              width: '100%',
              alignSelf: 'center',
            },
          ]}
          showsVerticalScrollIndicator={false}
          keyboardShouldPersistTaps="handled"
          refreshControl={
            <RefreshControl
              refreshing={refreshing}
              onRefresh={() => void handleRefresh()}
              colors={['#0F2544', '#F97316']}
              tintColor="#0F2544"
            />
          }
        >
          <View>
            <View style={styles.catalogSubheader}>
              <View style={styles.headerTextCol}>
                <Text style={styles.brandTag}>TIPSYCART CATALOG</Text>
                <Text style={styles.pageTitle}>All Categories</Text>
                <Text style={styles.pageSubtitle}>
                  {categories.length > 0
                    ? `${categories.length} active categories • Tap a category to browse`
                    : 'Browse TipsyCart categories'}
                </Text>
              </View>
              <TouchableOpacity
                style={styles.browseAllPill}
                onPress={() => router.push('/(tabs)')}
                activeOpacity={0.85}
              >
                <Text style={styles.browseAllPillText}>Home →</Text>
              </TouchableOpacity>
            </View>

            {categoriesLoading && categories.length === 0 ? (
              <View style={styles.stateCard}>
                <ActivityIndicator size="large" color="#0F2544" />
                <Text style={styles.stateTitle}>Loading categories...</Text>
                <Text style={styles.stateText}>
                  Fetching live store categories from TipsyCart.
                </Text>
              </View>
            ) : categoriesError && categories.length === 0 ? (
              <View style={styles.stateCard}>
                <Ionicons
                  name="alert-circle-outline"
                  size={34}
                  color="#DC2626"
                />
                <Text style={styles.stateTitle}>Could not load categories</Text>
                <Text style={styles.stateText}>{categoriesError}</Text>
                <TouchableOpacity
                  style={styles.retryBtn}
                  onPress={() => void refreshCategories()}
                >
                  <Text style={styles.retryBtnText}>Retry</Text>
                </TouchableOpacity>
              </View>
            ) : filteredCategories.length === 0 ? (
              <View style={styles.stateCard}>
                <Ionicons
                  name="folder-open-outline"
                  size={34}
                  color="#64748B"
                />
                <Text style={styles.stateTitle}>No categories found</Text>
                <Text style={styles.stateText}>
                  {trimmedQuery
                    ? `"${trimmedQuery}" did not match any category.`
                    : 'No categories available right now.'}
                </Text>
                {trimmedQuery ? (
                  <TouchableOpacity
                    style={styles.retryBtn}
                    onPress={() => submitSearchToHome()}
                  >
                    <Text style={styles.retryBtnText}>
                      Search Products Instead
                    </Text>
                  </TouchableOpacity>
                ) : null}
              </View>
            ) : (
              <View
                style={[
                  styles.catGrid3Col,
                  { paddingHorizontal: layout.horizontalPadding, gap: layout.gridGap },
                ]}
              >
                {filteredCategories.map((cat) => {
                  const imageUri = optimizeThumbnailUrl(cat.image_url, 240);
                  const iconName = getCategoryVectorIcon(cat.slug || cat.name);
                  const count =
                    productCountByCategory.get(`id:${cat.id}`) ??
                    productCountByCategory.get(
                      `slug:${cat.slug.toLowerCase()}`
                    ) ??
                    productCountByCategory.get(
                      `name:${normalizeCatalogLabel(cat.name)}`
                    ) ??
                    0;

                  return (
                    <TouchableOpacity
                      key={cat.id}
                      style={[styles.catGridCard, { width: catGridCardWidth }]}
                      onPress={() => handleSelectParentCategory(cat)}
                      activeOpacity={0.85}
                    >
                      <View style={styles.catGridMediaBox}>
                        {imageUri ? (
                          <ExpoImage
                            source={{ uri: imageUri }}
                            style={styles.catGridImage}
                            contentFit="cover"
                            cachePolicy="memory-disk"
                            recyclingKey={imageUri}
                          />
                        ) : (
                          <MaterialCommunityIcons
                            name={iconName}
                            size={28}
                            color="#0F2544"
                          />
                        )}
                        <View style={styles.catVectorBadge}>
                          <MaterialCommunityIcons
                            name={iconName}
                            size={11}
                            color="#FFFFFF"
                          />
                        </View>
                      </View>

                      <Text style={styles.catGridTitle} numberOfLines={2}>
                        {cat.name}
                      </Text>
                      {count > 0 ? (
                        <Text style={styles.catGridCount}>{count} items</Text>
                      ) : null}
                    </TouchableOpacity>
                  );
                })}
              </View>
            )}
          </View>
        </ScrollView>
      )}
    </View>
  );
}

const styles = StyleSheet.create({
  safeArea: {
    flex: 1,
    backgroundColor: '#F8FAFC',
  },
  container: {
    flex: 1,
    backgroundColor: '#F8FAFC',
  },
  contentContainer: {
    paddingBottom: 36,
  },
  catalogSubheader: {
    backgroundColor: '#FFFFFF',
    paddingHorizontal: 16,
    paddingVertical: 14,
    borderBottomWidth: 1,
    borderBottomColor: '#E2E8F0',
    flexDirection: 'row',
    alignItems: 'center',
    justifyContent: 'space-between',
    gap: 12,
  },
  headerTextCol: {
    flex: 1,
  },
  brandTag: {
    fontSize: 10.5,
    fontWeight: '800',
    letterSpacing: 1,
    color: '#F97316',
    marginBottom: 3,
  },
  pageTitle: {
    fontSize: 21,
    fontWeight: '900',
    color: '#0F2544',
  },
  pageSubtitle: {
    fontSize: 12,
    color: '#64748B',
    marginTop: 2,
  },
  browseAllPill: {
    backgroundColor: '#0F2544',
    borderRadius: 999,
    paddingHorizontal: 14,
    paddingVertical: 8,
  },
  browseAllPillText: {
    fontSize: 12,
    fontWeight: '800',
    color: '#FFFFFF',
  },
  stateCard: {
    marginHorizontal: 16,
    marginTop: 20,
    backgroundColor: '#FFFFFF',
    borderRadius: 18,
    padding: 24,
    borderWidth: 1,
    borderColor: '#E2E8F0',
    alignItems: 'center',
    gap: 8,
  },
  stateTitle: {
    fontSize: 17,
    fontWeight: '800',
    color: '#0F2544',
    textAlign: 'center',
  },
  stateText: {
    fontSize: 13,
    color: '#64748B',
    textAlign: 'center',
  },
  retryBtn: {
    marginTop: 6,
    backgroundColor: '#0F2544',
    paddingHorizontal: 18,
    paddingVertical: 10,
    borderRadius: 12,
  },
  retryBtnText: {
    color: '#FFFFFF',
    fontSize: 13.5,
    fontWeight: '800',
  },
  catGrid3Col: {
    paddingHorizontal: 14,
    paddingTop: 14,
    flexDirection: 'row',
    flexWrap: 'wrap',
    gap: 10,
  },
  catGridCard: {
    backgroundColor: '#FFFFFF',
    borderRadius: 14,
    borderWidth: 1,
    borderColor: '#E2E8F0',
    padding: 8,
    alignItems: 'center',
    gap: 5,
  },
  catGridMediaBox: {
    position: 'relative',
    width: '100%',
    height: 68,
    borderRadius: 10,
    backgroundColor: '#F8FAFC',
    alignItems: 'center',
    justifyContent: 'center',
    overflow: 'hidden',
  },
  catGridImage: {
    width: '100%',
    height: '100%',
  },
  catGridTitle: {
    fontSize: 11.5,
    fontWeight: '800',
    color: '#0F2544',
    textAlign: 'center',
    lineHeight: 14,
  },
  catGridCount: {
    fontSize: 10,
    fontWeight: '600',
    color: '#64748B',
  },
  filterChipsRow: {
    gap: 8,
    paddingVertical: 2,
  },
  filterChip: {
    backgroundColor: '#FFFFFF',
    borderWidth: 1,
    borderColor: '#E2E8F0',
    borderRadius: 999,
    paddingHorizontal: 12,
    paddingVertical: 6,
  },
  filterChipActive: {
    backgroundColor: '#0F2544',
    borderColor: '#0F2544',
  },
  filterChipText: {
    fontSize: 11.5,
    fontWeight: '700',
    color: '#0F2544',
  },
  filterChipTextActive: {
    color: '#FFFFFF',
  },
  categoryList: {
    paddingHorizontal: 16,
    paddingTop: 14,
    gap: 10,
  },
  categoryRowCard: {
    backgroundColor: '#FFFFFF',
    borderRadius: 16,
    padding: 12,
    borderWidth: 1,
    borderColor: '#E2E8F0',
    flexDirection: 'row',
    alignItems: 'center',
    gap: 12,
  },
  catMediaBox: {
    position: 'relative',
    width: 54,
    height: 54,
  },
  categoryImage: {
    width: 54,
    height: 54,
    borderRadius: 12,
    backgroundColor: '#F8FAFC',
  },
  categoryImageFallback: {
    width: 54,
    height: 54,
    borderRadius: 12,
    backgroundColor: '#EFF6FF',
    alignItems: 'center',
    justifyContent: 'center',
  },
  catVectorBadge: {
    position: 'absolute',
    bottom: -2,
    right: -2,
    width: 20,
    height: 20,
    borderRadius: 10,
    backgroundColor: '#0F2544',
    borderWidth: 1.5,
    borderColor: '#FFFFFF',
    alignItems: 'center',
    justifyContent: 'center',
  },
  categoryInfo: {
    flex: 1,
    gap: 4,
  },
  categoryName: {
    fontSize: 15,
    fontWeight: '800',
    color: '#0F2544',
  },
  categoryMetaRow: {
    flexDirection: 'row',
    flexWrap: 'wrap',
    gap: 6,
  },
  categoryMetaPill: {
    fontSize: 11,
    fontWeight: '700',
    color: '#0F2544',
    backgroundColor: '#EFF6FF',
    paddingHorizontal: 8,
    paddingVertical: 2,
    borderRadius: 6,
  },
  drilldownWrap: {
    paddingVertical: 14,
    gap: 14,
  },
  drilldownHeaderBar: {
    flexDirection: 'row',
    alignItems: 'center',
    justifyContent: 'space-between',
  },
  backPill: {
    flexDirection: 'row',
    alignItems: 'center',
    gap: 6,
    backgroundColor: '#FFFFFF',
    borderWidth: 1,
    borderColor: '#E2E8F0',
    borderRadius: 999,
    paddingHorizontal: 12,
    paddingVertical: 7,
  },
  backPillText: {
    fontSize: 12.5,
    fontWeight: '800',
    color: '#0F2544',
  },
  viewAllChip: {
    backgroundColor: '#FFF7ED',
    borderWidth: 1,
    borderColor: '#FED7AA',
    borderRadius: 999,
    paddingHorizontal: 12,
    paddingVertical: 7,
  },
  viewAllChipText: {
    fontSize: 12,
    fontWeight: '800',
    color: '#EA580C',
  },
  categoryBanner: {
    backgroundColor: '#0F2544',
    borderRadius: 18,
    padding: 14,
    flexDirection: 'row',
    alignItems: 'center',
    gap: 12,
  },
  bannerImage: {
    width: 64,
    height: 64,
    borderRadius: 14,
    backgroundColor: '#FFFFFF',
  },
  bannerCopy: {
    flex: 1,
    gap: 3,
  },
  bannerEyebrow: {
    fontSize: 10,
    fontWeight: '800',
    color: '#FBBF24',
    letterSpacing: 0.8,
  },
  bannerTitle: {
    fontSize: 17,
    fontWeight: '900',
    color: '#FFFFFF',
  },
  bannerDesc: {
    fontSize: 11.5,
    color: '#E2E8F0',
    lineHeight: 15,
  },
  subSection: {
    gap: 10,
  },
  subSectionHeader: {
    flexDirection: 'row',
    alignItems: 'center',
    justifyContent: 'space-between',
  },
  subSectionTitle: {
    fontSize: 16,
    fontWeight: '900',
    color: '#0F2544',
  },
  subSectionCount: {
    fontSize: 12,
    fontWeight: '700',
    color: '#64748B',
  },
  subScrollContent: {
    gap: 10,
    paddingVertical: 2,
  },
  subCard: {
    width: 92,
    backgroundColor: '#FFFFFF',
    borderRadius: 14,
    borderWidth: 1,
    borderColor: '#E2E8F0',
    padding: 8,
    alignItems: 'center',
    gap: 6,
  },
  subCardActive: {
    borderColor: '#F97316',
    backgroundColor: '#FFF7ED',
  },
  subImgWrap: {
    width: '100%',
    height: 64,
    borderRadius: 10,
    backgroundColor: '#F8FAFC',
    alignItems: 'center',
    justifyContent: 'center',
    overflow: 'hidden',
  },
  subImg: {
    width: '100%',
    height: '100%',
  },
  subCardName: {
    fontSize: 11.5,
    fontWeight: '800',
    color: '#0F2544',
    textAlign: 'center',
    lineHeight: 15,
  },
  subCardNameActive: {
    color: '#EA580C',
  },
  productsSection: {
    gap: 10,
  },
  productsGrid: {
    justifyContent: 'flex-start',
    gap: 10,
    marginBottom: 10,
  },
  loadMoreBtn: {
    marginTop: 6,
    marginBottom: 16,
    backgroundColor: '#FFFFFF',
    borderWidth: 1,
    borderColor: '#CBD5E1',
    borderRadius: 12,
    paddingVertical: 12,
    alignItems: 'center',
  },
  loadMoreBtnText: {
    color: '#0F2544',
    fontSize: 13,
    fontWeight: '800',
  },
  productCard: {
    backgroundColor: '#FFFFFF',
    borderRadius: 16,
    borderWidth: 1,
    borderColor: '#E2E8F0',
    padding: 10,
    gap: 5,
  },
  productImageBox: {
    height: 110,
    borderRadius: 12,
    backgroundColor: '#F8FAFC',
    alignItems: 'center',
    justifyContent: 'center',
    overflow: 'hidden',
  },
  productImage: {
    width: '90%',
    height: '90%',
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
  wishlistBtn: {
    position: 'absolute',
    top: 6,
    right: 6,
    width: 26,
    height: 26,
    borderRadius: 13,
    backgroundColor: 'rgba(255, 255, 255, 0.92)',
    alignItems: 'center',
    justifyContent: 'center',
  },
  productSubLabel: {
    fontSize: 10,
    fontWeight: '800',
    color: '#EA580C',
    textTransform: 'uppercase',
  },
  productName: {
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
  productPrice: {
    fontSize: 15,
    fontWeight: '900',
    color: '#0F2544',
  },
  productOrigPrice: {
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
  addBtn: {
    marginTop: 4,
    backgroundColor: '#0F2544',
    borderRadius: 10,
    paddingVertical: 9,
    alignItems: 'center',
  },
  optionsBtn: {
    backgroundColor: '#EA580C',
  },
  disabledBtn: {
    opacity: 0.45,
  },
  addBtnText: {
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
});

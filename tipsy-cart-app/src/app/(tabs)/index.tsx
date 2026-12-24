
import React, { useCallback, useEffect, useMemo, useState } from "react";
import { Image as ExpoImage } from "expo-image";
import { Ionicons, MaterialCommunityIcons } from "@expo/vector-icons";
import {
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
} from "react-native";
import { useSafeAreaInsets } from "react-native-safe-area-context";
import { useFocusEffect, useLocalSearchParams, useRouter } from "expo-router";
import { useStore } from "@/context/store-context";
import { HomepageSections } from "@/components/homepage-sections";
import { ProductCardGallery } from "@/components/product-card-gallery";
import { StoreHeader } from "@/components/store-header";
import { getStoredUser } from "@/services/auth-storage";
import { getCategoryVectorIcon } from "@/utils/category-icons";
import {
  CatalogProduct,
  fetchSearchSuggestions,
  formatINR,
  getProductGalleryImages,
  normalizeCatalogLabel,
  optimizeThumbnailUrl,
  searchProducts,
  SearchResponse,
  SearchSuggestionsResponse,
} from "@/services/catalog";
import {
  HomepageDealProduct,
  parseStoreTargetUrl,
} from "@/services/homepage";

const PAGE_SIZE = 20;

function formatPrice(price: number) {
  return formatINR(price);
}

export default function HomeScreen() {
  const insets = useSafeAreaInsets();
  const { width: screenWidth } = useWindowDimensions();
  const galleryCardWidth = Math.max(120, Math.floor((screenWidth - 28 - 10) / 2 - 20));
  const router = useRouter();
  const params = useLocalSearchParams<{
    categorySlug?: string;
    categoryName?: string;
    subcategory?: string;
    q?: string;
  }>();

  const {
    categories,
    categoriesLoading,
    categoriesError,
    refreshCategories,
    products,
    productsLoading,
    productsError,
    refreshProducts,
    homepage,
    homepageLoading,
    homepageError,
    refreshHomepage,
    cartLoaded,
    refreshCart,
    addToCart,
    changeQuantity,
    getProductInCartQty,
    wishlistTogglingIds,
    isWishlisted,
    toggleWishlist,
  } = useStore();

  const [welcomeName, setWelcomeName] = useState<string | null>(null);
  useEffect(() => {
    let active = true;
    void getStoredUser().then((u) => {
      if (active && u) {
        const first =
          u.first_name?.trim().split(/\s+/)[0] ||
          u.username?.trim().split(/\s+/)[0] ||
          null;
        setWelcomeName(first);
      }
    });
    return () => {
      active = false;
    };
  }, []);

  const [search, setSearch] = useState("");
  const [selectedCategorySlug, setSelectedCategorySlug] = useState("all");
  const [selectedSubcategory, setSelectedSubcategory] = useState("");
  const [sortMode, setSortMode] = useState<"default" | "discount" | "newest">("default");
  const [maxPriceFilter, setMaxPriceFilter] = useState<number | null>(null);
  const [refreshing, setRefreshing] = useState(false);

  const [suggestions, setSuggestions] =
    useState<SearchSuggestionsResponse | null>(null);
  const [suggestionsLoading, setSuggestionsLoading] = useState(false);
  const [remoteSearch, setRemoteSearch] = useState<SearchResponse | null>(
    null
  );
  const [remoteSearchLoading, setRemoteSearchLoading] = useState(false);

  useEffect(() => {
    const syncTimer = setTimeout(() => {
      if (typeof params.q === "string") {
        setSearch(params.q);
      }
      if (typeof params.categorySlug === "string" && params.categorySlug) {
        setSelectedCategorySlug(params.categorySlug);
      } else if (typeof params.categoryName === "string" && params.categoryName) {
        const match = categories.find(
          (c) =>
            c.name.toLowerCase() === params.categoryName!.trim().toLowerCase()
        );
        setSelectedCategorySlug(match ? match.slug : params.categoryName.trim());
      }
      if (typeof params.subcategory === "string") {
        setSelectedSubcategory(params.subcategory);
      } else if (params.categorySlug || params.categoryName) {
        setSelectedSubcategory("");
      }
    }, 0);
    return () => clearTimeout(syncTimer);
  }, [
    params.categorySlug,
    params.categoryName,
    params.subcategory,
    params.q,
    categories,
  ]);

  const selectedCategoryObj = useMemo(() => {
    if (selectedCategorySlug === "all") {
      return null;
    }
    const key = selectedCategorySlug.toLowerCase();
    const normKey = normalizeCatalogLabel(selectedCategorySlug);
    return (
      categories.find(
        (c) =>
          c.slug.toLowerCase() === key ||
          c.name.toLowerCase() === key ||
          normalizeCatalogLabel(c.name) === normKey
      ) ?? null
    );
  }, [categories, selectedCategorySlug]);

  const selectedSubcategoryObj = useMemo(() => {
    const raw = selectedSubcategory.trim();
    if (!raw || !selectedCategoryObj) {
      return null;
    }
    const key = raw.toLowerCase();
    const normKey = normalizeCatalogLabel(raw);
    return (
      selectedCategoryObj.subcategories.find(
        (sub) =>
          sub.slug.toLowerCase() === key ||
          sub.name.toLowerCase() === key ||
          normalizeCatalogLabel(sub.name) === normKey
      ) ?? null
    );
  }, [selectedCategoryObj, selectedSubcategory]);

  const trimmedSearch = search.trim();
  const paginationFilterKey = `${trimmedSearch}|${selectedCategorySlug}|${selectedSubcategory}|${sortMode}|${maxPriceFilter ?? ""}`;
  const [paginationState, setPaginationState] = useState({
    filterKey: paginationFilterKey,
    visibleCount: PAGE_SIZE,
  });
  const visibleCount =
    paginationState.filterKey === paginationFilterKey
      ? paginationState.visibleCount
      : PAGE_SIZE;

  useEffect(() => {
    if (trimmedSearch.length < 2) {
      const resetTimer = setTimeout(() => {
        setSuggestions(null);
        setRemoteSearch(null);
        setSuggestionsLoading(false);
        setRemoteSearchLoading(false);
      }, 0);
      return () => clearTimeout(resetTimer);
    }

    let active = true;
    const timer = setTimeout(() => {
      async function runLiveSearch() {
        setSuggestionsLoading(true);
        setRemoteSearchLoading(true);
        const [suggResult, searchResult] = await Promise.allSettled([
          fetchSearchSuggestions(trimmedSearch),
          searchProducts(trimmedSearch, selectedCategoryObj?.slug || undefined),
        ]);

        if (!active) {
          return;
        }

        if (suggResult.status === "fulfilled") {
          setSuggestions(suggResult.value);
        }
        if (searchResult.status === "fulfilled") {
          setRemoteSearch(searchResult.value);
        } else {
          setRemoteSearch(null);
        }

        setSuggestionsLoading(false);
        setRemoteSearchLoading(false);
      }

      void runLiveSearch();
    }, 320);

    return () => {
      active = false;
      clearTimeout(timer);
    };
  }, [trimmedSearch, selectedCategoryObj?.slug]);

  const filteredProducts = useMemo(() => {
    const query = trimmedSearch.toLowerCase();
    const useRemote = query.length >= 2 && remoteSearch !== null;
    const baseList = useRemote ? remoteSearch.results : products;

    const filtered = baseList.filter((product) => {
      const matchesSearch =
        useRemote ||
        !query ||
        product.name.toLowerCase().includes(query) ||
        product.description.toLowerCase().includes(query) ||
        product.category.toLowerCase().includes(query) ||
        product.subcategory.toLowerCase().includes(query) ||
        product.brand.toLowerCase().includes(query);

      let matchesCategory = true;
      if (selectedCategorySlug !== "all") {
        if (selectedCategoryObj) {
          matchesCategory =
            product.category_id === selectedCategoryObj.id ||
            product.category_slug.toLowerCase() ===
              selectedCategoryObj.slug.toLowerCase() ||
            normalizeCatalogLabel(product.category) ===
              normalizeCatalogLabel(selectedCategoryObj.name);
        } else {
          const target = selectedCategorySlug.toLowerCase();
          const normTarget = normalizeCatalogLabel(selectedCategorySlug);
          matchesCategory =
            product.category_slug.toLowerCase() === target ||
            normalizeCatalogLabel(product.category) === normTarget;
        }
      }

      let matchesSubcategory = true;
      if (selectedSubcategory.trim()) {
        if (selectedSubcategoryObj) {
          matchesSubcategory =
            product.subcategory_id === selectedSubcategoryObj.id ||
            (Boolean(product.subcategory_slug) &&
              product.subcategory_slug.toLowerCase() ===
                selectedSubcategoryObj.slug.toLowerCase()) ||
            normalizeCatalogLabel(product.subcategory) ===
              normalizeCatalogLabel(selectedSubcategoryObj.name);
        } else {
          const subKey = selectedSubcategory.trim().toLowerCase();
          const normSub = normalizeCatalogLabel(selectedSubcategory);
          matchesSubcategory =
            (Boolean(product.subcategory_slug) &&
              product.subcategory_slug.toLowerCase() === subKey) ||
            normalizeCatalogLabel(product.subcategory) === normSub;
        }
      }

      const matchesMaxPrice =
        maxPriceFilter === null || product.price <= maxPriceFilter;

      const matchesSortDiscount =
        sortMode !== "discount" ||
        product.discount_percentage > 0 ||
        product.original_price > product.price;

      return (
        matchesSearch &&
        matchesCategory &&
        matchesSubcategory &&
        matchesMaxPrice &&
        matchesSortDiscount
      );
    });

    if (sortMode === "discount") {
      return [...filtered].sort(
        (a, b) => b.discount_percentage - a.discount_percentage
      );
    }
    if (sortMode === "newest") {
      return [...filtered].sort((a, b) => b.id - a.id);
    }
    return filtered;
  }, [
    products,
    remoteSearch,
    trimmedSearch,
    selectedCategorySlug,
    selectedCategoryObj,
    selectedSubcategory,
    selectedSubcategoryObj,
    maxPriceFilter,
    sortMode,
  ]);

  const paginatedProducts = useMemo(
    () => filteredProducts.slice(0, visibleCount),
    [filteredProducts, visibleCount]
  );

  const hasMoreProducts = filteredProducts.length > visibleCount;

  useFocusEffect(
    useCallback(() => {
      void refreshCart(undefined, { throttleMs: 3000 });
      void getStoredUser().then((u) => {
        if (!u) {
          setWelcomeName(null);
          return;
        }
        const first =
          u.first_name?.trim().split(/\s+/)[0] ||
          u.username?.trim().split(/\s+/)[0] ||
          null;
        setWelcomeName(first);
      });
    }, [refreshCart])
  );

  useFocusEffect(
    useCallback(() => {
      const sub = BackHandler.addEventListener("hardwareBackPress", () => {
        if (selectedSubcategory) {
          setSelectedSubcategory("");
          return true;
        }
        if (selectedCategorySlug !== "all") {
          setSelectedCategorySlug("all");
          return true;
        }
        if (
          trimmedSearch.length > 0 ||
          sortMode !== "default" ||
          maxPriceFilter !== null
        ) {
          setSelectedCategorySlug("all");
          setSelectedSubcategory("");
          setSortMode("default");
          setMaxPriceFilter(null);
          setSearch("");
          return true;
        }
        return false;
      });
      return () => sub.remove();
    }, [
      selectedSubcategory,
      selectedCategorySlug,
      trimmedSearch,
      sortMode,
      maxPriceFilter,
    ])
  );

  async function handleRefresh() {
    setRefreshing(true);
    try {
      await Promise.all([
        refreshHomepage(),
        refreshCategories(),
        refreshProducts(),
        refreshCart(),
      ]);
    } finally {
      setRefreshing(false);
    }
  }

  function handleSelectCategory(slug: string) {
    setSelectedCategorySlug(slug);
    setSelectedSubcategory("");
  }

  function resetAllFilters() {
    setSelectedCategorySlug("all");
    setSelectedSubcategory("");
    setSortMode("default");
    setMaxPriceFilter(null);
    setSearch("");
  }

  function buildCatalogAdapterFromDeal(deal: HomepageDealProduct): CatalogProduct {
    const existing = products.find((p) => p.id === deal.id);
    if (existing) {
      return existing;
    }
    const priceNum = Number(deal.price_raw || deal.price || 0);
    const origNum = Math.max(
      priceNum,
      Number(deal.original_price_raw || deal.original_price || priceNum)
    );
    return {
      id: deal.id,
      product_number: "",
      product_type: deal.is_variable ? "variable" : "simple",
      is_variable: deal.is_variable,
      name: deal.name,
      description: "",
      category: deal.category,
      subcategory: deal.subcategory,
      category_id: null,
      category_slug: deal.category_slug,
      subcategory_id: null,
      subcategory_slug: deal.subcategory_slug,
      brand: deal.brand,
      image_url: deal.image_url,
      gallery_images: deal.gallery_images,
      unit_type: "none",
      unit: deal.unit,
      unit_value: deal.unit,
      pack_size: deal.pack_size,
      pieces_count: deal.pieces_count,
      unit_selector_label: "Select Option",
      price: priceNum,
      original_price: origNum,
      min_price: Number(deal.min_price || priceNum),
      max_price: Number(deal.max_price || priceNum),
      price_range_display: deal.has_price_range
        ? `₹${deal.min_price} – ₹${deal.max_price}`
        : formatPrice(priceNum),
      discount_enabled: deal.has_discount,
      discount_type: "percentage",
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

  function handleNavigateTarget(rawTarget: string) {
    const parsed = parseStoreTargetUrl(rawTarget);
    if (parsed.type === "categories") {
      router.push("/(tabs)/explore");
      return;
    }
    if (parsed.type === "wishlist") {
      router.push("/wishlist");
      return;
    }
    if (parsed.type === "orders") {
      router.push("/orders");
      return;
    }
    if (parsed.type === "product") {
      router.push({
        pathname: "/product/[id]",
        params: { id: String(parsed.productId) },
      });
      return;
    }
    setSelectedCategorySlug(parsed.categorySlug || "all");
    setSelectedSubcategory(parsed.subcategory || "");
    setSortMode(parsed.sort || "default");
    setMaxPriceFilter(parsed.maxPrice ?? null);
    setSearch(parsed.searchQuery || "");
  }

  const openProductDetail = useCallback((item: CatalogProduct) => {
    Keyboard.dismiss();
    router.push({
      pathname: "/product/[id]",
      params: {
        id: String(item.id),
        ...(trimmedSearch ? { q: trimmedSearch } : {}),
      },
    });
  }, [router, trimmedSearch]);

  const handleViewAllCategories = useCallback(() => {
    router.push("/(tabs)/explore");
  }, [router]);

  const handleViewDeals = useCallback(() => {
    router.push("/(tabs)/deals");
  }, [router]);

  const handleOpenInfoRoute = useCallback(
    (route: "/about" | "/contact" | "/faqs" | "/help" | "/track-order") => {
      router.push(route);
    },
    [router]
  );

  const handleOpenDealProduct = useCallback(
    (id: number, variantId?: number | null) => {
      router.push({
        pathname: "/product/[id]",
        params: {
          id: String(id),
          ...(variantId != null ? { variantId: String(variantId) } : {}),
        },
      });
    },
    [router]
  );

  const handleRetryHomepage = useCallback(() => {
    void refreshHomepage();
  }, [refreshHomepage]);

  const keyExtractorProduct = useCallback((item: CatalogProduct) => String(item.id), []);

  const renderProduct = useCallback(({ item }: { item: CatalogProduct }) => {
    const qtyInCart = getProductInCartQty(item.id, null);
    const wishlisted = isWishlisted(item.id);
    const wishlistBusy = Boolean(wishlistTogglingIds[item.id]);
    const galleryImages = getProductGalleryImages(item);
    const showDiscount =
      item.original_price > item.price && item.discount_percentage > 0;
    const priceDisplay =
      item.is_variable && item.price_range_display
        ? item.price_range_display
        : formatPrice(item.price);
    const inStock = item.is_available && item.stock > 0;

    return (
      <Pressable
        style={styles.productCard}
        onPress={() => openProductDetail(item)}
      >
        <View style={styles.productIcon}>
          <ProductCardGallery
            images={galleryImages}
            height={112}
            width={galleryCardWidth}
            fallbackIconSize={30}
            onPress={() => openProductDetail(item)}
          />
          {showDiscount ? (
            <View style={styles.cardDiscountBadge}>
              <Text style={styles.cardDiscountText}>
                {Math.round(item.discount_percentage)}% OFF
              </Text>
            </View>
          ) : null}

          <Pressable
            style={[
              styles.cardWishlistBtn,
              wishlisted && styles.cardWishlistBtnActive,
            ]}
            disabled={wishlistBusy}
            hitSlop={8}
            onPress={(e) => {
              e.stopPropagation();
              void toggleWishlist(item, null);
            }}
          >
            <Ionicons
              name={wishlisted ? "heart" : "heart-outline"}
              size={16}
              color={wishlisted ? "#EF4444" : "#475569"}
            />
          </Pressable>
        </View>

        <Text style={styles.productCategory} numberOfLines={1}>
          {item.subcategory || item.category || "Catalog"}
        </Text>

        {(item.brand || item.pack_size) ? (
          <Text style={styles.productBrand} numberOfLines={1}>
            {[item.brand, item.pack_size].filter(Boolean).join(" • ")}
          </Text>
        ) : null}

        <Text style={styles.productName} numberOfLines={2}>
          {item.name}
        </Text>

        <Text style={styles.productDescription} numberOfLines={2}>
          {item.description || "Quality essentials from TipsyCart."}
        </Text>

        <View style={styles.cardPriceRow}>
          <Text style={styles.productPrice}>{priceDisplay}</Text>
          {showDiscount ? (
            <Text style={styles.cardOriginalPrice}>
              {formatPrice(item.original_price)}
            </Text>
          ) : null}
        </View>

        {item.colours?.length ? (
          <View style={styles.swatchRow}>
            {item.colours.slice(0, 6).map((c) => (
              <View
                key={`${item.id}-clr-${c.id}`}
                style={[
                  styles.swatchDot,
                  { backgroundColor: c.color_code || "#CBD5E1" },
                ]}
              />
            ))}
            {item.colours.length > 6 ? (
              <Text style={styles.swatchMore}>+{item.colours.length - 6}</Text>
            ) : null}
          </View>
        ) : null}

        <View style={styles.stockRow}>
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
              {inStock ? "IN STOCK" : "OUT OF STOCK"}
            </Text>
          </View>
          {inStock && item.stock <= 5 ? (
            <Text style={styles.stockText}>Only {item.stock} left</Text>
          ) : null}
        </View>

        {item.is_variable ? (
          <Pressable
            style={[
              styles.addButton,
              styles.optionsButton,
              !inStock && styles.disabledButton,
            ]}
            onPress={() => openProductDetail(item)}
          >
            <Text style={styles.addButtonText}>
              {inStock
                ? qtyInCart > 0
                  ? `Options (${qtyInCart} in cart)`
                  : "Select Options"
                : "View Details"}
            </Text>
          </Pressable>
        ) : qtyInCart > 0 ? (
          <View style={styles.stepperRow}>
            <Pressable
              style={styles.stepperBtn}
              disabled={!cartLoaded}
              onPress={() => changeQuantity(item.id, null, -1)}
              hitSlop={4}
            >
              <Ionicons name="remove" size={15} color="#FFFFFF" />
            </Pressable>
            <Text style={styles.stepperQtyText}>{qtyInCart}</Text>
            <Pressable
              style={[
                styles.stepperBtn,
                (!cartLoaded || !inStock || qtyInCart >= item.stock) &&
                  styles.disabledButton,
              ]}
              disabled={!cartLoaded || !inStock || qtyInCart >= item.stock}
              onPress={() => changeQuantity(item.id, null, 1)}
              hitSlop={4}
            >
              <Ionicons name="add" size={15} color="#FFFFFF" />
            </Pressable>
          </View>
        ) : (
          <Pressable
            style={[
              styles.addButton,
              (!inStock || !cartLoaded) && styles.disabledButton,
            ]}
            disabled={!inStock || !cartLoaded}
            onPress={() => addToCart(item, null)}
          >
            <View style={styles.addBtnInner}>
              <Ionicons name="cart-outline" size={14} color="#FFFFFF" />
              <Text style={styles.addButtonText}>Add to Cart</Text>
            </View>
          </Pressable>
        )}
      </Pressable>
    );
  }, [addToCart, cartLoaded, changeQuantity, galleryCardWidth, getProductInCartQty, isWishlisted, openProductDetail, toggleWishlist, wishlistTogglingIds]);

  const isCatalogFiltered = Boolean(
    trimmedSearch ||
      selectedCategorySlug !== "all" ||
      selectedSubcategory ||
      sortMode !== "default" ||
      maxPriceFilter !== null
  );

  return (
    <View
      style={[
        styles.safeArea,
        {
          paddingTop: insets.top,
        },
      ]}
    >
      <StatusBar barStyle="dark-content" />

      <StoreHeader
        searchValue={search}
        onChangeSearch={setSearch}
        onSubmitSearch={() => Keyboard.dismiss()}
        suggestions={suggestions}
        remoteSearch={remoteSearch}
        suggestionsLoading={suggestionsLoading || remoteSearchLoading}
        onSelectCategory={(catNameOrSlug) => {
          const match = categories.find(
            (cat) =>
              cat.slug.toLowerCase() === catNameOrSlug.toLowerCase() ||
              cat.name.toLowerCase() === catNameOrSlug.toLowerCase()
          );
          handleSelectCategory(match ? match.slug : catNameOrSlug);
          setSearch("");
        }}
        onSelectProduct={(productId) =>
          router.push({
            pathname: "/product/[id]",
            params: {
              id: String(productId),
              ...(trimmedSearch ? { q: trimmedSearch } : {}),
            },
          })
        }
        onPressLogo={resetAllFilters}
      />

      {categories.length > 0 ? (
        <View style={styles.topCategoryRailWrap}>
          <ScrollView
            horizontal
            showsHorizontalScrollIndicator={false}
            contentContainerStyle={styles.categoryRow}
          >
            <Pressable
              onPress={() => handleSelectCategory("all")}
              style={[
                styles.categoryChip,
                selectedCategorySlug === "all" && styles.categoryChipActive,
              ]}
            >
              <MaterialCommunityIcons
                name="apps"
                size={15}
                color={selectedCategorySlug === "all" ? "#FFFFFF" : "#0F2544"}
              />
              <Text
                style={[
                  styles.categoryText,
                  selectedCategorySlug === "all" && styles.categoryTextActive,
                ]}
              >
                All
              </Text>
            </Pressable>

            {categories.map((cat) => {
              const isActive =
                selectedCategorySlug.toLowerCase() === cat.slug.toLowerCase() ||
                selectedCategorySlug.toLowerCase() === cat.name.toLowerCase();
              const iconName = getCategoryVectorIcon(cat.slug || cat.name);
              return (
                <Pressable
                  key={cat.id}
                  onPress={() => handleSelectCategory(cat.slug)}
                  style={[
                    styles.categoryChip,
                    isActive && styles.categoryChipActive,
                  ]}
                >
                  <MaterialCommunityIcons
                    name={iconName}
                    size={15}
                    color={isActive ? "#FFFFFF" : "#F97316"}
                  />
                  <Text
                    style={[
                      styles.categoryText,
                      isActive && styles.categoryTextActive,
                    ]}
                  >
                    {cat.name}
                  </Text>
                </Pressable>
              );
            })}
          </ScrollView>
        </View>
      ) : null}

      <FlatList
        data={isCatalogFiltered ? paginatedProducts : []}
        keyExtractor={keyExtractorProduct}
        renderItem={renderProduct}
        numColumns={2}
        columnWrapperStyle={styles.productRow}
        contentContainerStyle={styles.listContent}
        showsVerticalScrollIndicator={false}
        keyboardShouldPersistTaps="handled"
        initialNumToRender={10}
        maxToRenderPerBatch={10}
        windowSize={7}
        removeClippedSubviews={Platform.OS === "android"}
        onEndReachedThreshold={0.4}
        onEndReached={() => {
          if (hasMoreProducts) {
            setPaginationState((prev) => ({
              filterKey: paginationFilterKey,
              visibleCount:
                (prev.filterKey === paginationFilterKey
                  ? prev.visibleCount
                  : PAGE_SIZE) + PAGE_SIZE,
            }));
          }
        }}
        refreshControl={
          <RefreshControl
            refreshing={refreshing}
            onRefresh={() => void handleRefresh()}
            colors={["#0F2544", "#F97316"]}
            tintColor="#0F2544"
          />
        }
        ListHeaderComponent={
          <View>
            {!isCatalogFiltered ? (
              <HomepageSections
                homepage={homepage}
                homepageLoading={homepageLoading}
                homepageError={homepageError}
                onRetryHomepage={handleRetryHomepage}
                categories={categories}
                categoriesLoading={categoriesLoading}
                categoriesError={categoriesError}
                selectedCategorySlug={selectedCategorySlug}
                onSelectCategory={handleSelectCategory}
                onViewAllCategories={handleViewAllCategories}
                onViewDeals={handleViewDeals}
                onNavigateTarget={handleNavigateTarget}
                onOpenInfoRoute={handleOpenInfoRoute}
                onOpenProduct={handleOpenDealProduct}
                onQuickAddDeal={(deal) =>
                  addToCart(buildCatalogAdapterFromDeal(deal), null)
                }
                onToggleDealWishlist={(deal) =>
                  void toggleWishlist(buildCatalogAdapterFromDeal(deal), null)
                }
                isWishlisted={isWishlisted}
                wishlistTogglingIds={wishlistTogglingIds}
                storeProducts={products}
                getProductInCartQty={getProductInCartQty}
                onChangeQuantity={changeQuantity}
                cartLoaded={cartLoaded}
                userName={welcomeName}
              />
            ) : null}

            {(sortMode !== "default" || maxPriceFilter !== null) ? (
              <View style={styles.activeFilterBar}>
                <View style={styles.activeFilterChipsRow}>
                  {maxPriceFilter !== null ? (
                    <View style={styles.activeFilterChip}>
                      <Text style={styles.activeFilterText}>
                        Under ₹{maxPriceFilter}
                      </Text>
                    </View>
                  ) : null}
                  {sortMode === "discount" ? (
                    <View style={styles.activeFilterChip}>
                      <Text style={styles.activeFilterText}>
                        Top Discounted Deals
                      </Text>
                    </View>
                  ) : null}
                  {sortMode === "newest" ? (
                    <View style={styles.activeFilterChip}>
                      <Text style={styles.activeFilterText}>New Arrivals</Text>
                    </View>
                  ) : null}
                </View>
                <Pressable onPress={resetAllFilters}>
                  <Text style={styles.activeFilterClear}>Reset</Text>
                </Pressable>
              </View>
            ) : null}

            {categoriesError && categories.length === 0 ? (
              <View style={styles.catErrorBanner}>
                <Text style={styles.catErrorText}>{categoriesError}</Text>
                <Pressable onPress={() => void refreshCategories()}>
                  <Text style={styles.catRetryText}>Retry</Text>
                </Pressable>
              </View>
            ) : null}

            {selectedCategoryObj && selectedCategoryObj.subcategories.length > 0 ? (
              <ScrollView
                horizontal
                showsHorizontalScrollIndicator={false}
                contentContainerStyle={styles.subcategoryRow}
              >
                <Pressable
                  onPress={() => setSelectedSubcategory("")}
                  style={[
                    styles.subcategoryCard,
                    !selectedSubcategory && styles.subcategoryCardActive,
                  ]}
                >
                  <View style={styles.subcategoryCardImgBox}>
                    {selectedCategoryObj.image_url ? (
                      <ExpoImage
                        source={{ uri: optimizeThumbnailUrl(selectedCategoryObj.image_url, 160) }}
                        style={styles.subcategoryCardImg}
                        contentFit="cover"
                        cachePolicy="memory-disk"
                        recyclingKey={selectedCategoryObj.image_url}
                      />
                    ) : (
                      <MaterialCommunityIcons
                        name={getCategoryVectorIcon(selectedCategoryObj.slug || selectedCategoryObj.name)}
                        size={22}
                        color="#0F2544"
                      />
                    )}
                  </View>
                  <Text
                    style={[
                      styles.subcategoryCardText,
                      !selectedSubcategory && styles.subcategoryCardTextActive,
                    ]}
                    numberOfLines={2}
                  >
                    All {selectedCategoryObj.name}
                  </Text>
                </Pressable>

                {selectedCategoryObj.subcategories.map((sub) => {
                  const activeSub = selectedSubcategoryObj
                    ? selectedSubcategoryObj.id === sub.id
                    : selectedSubcategory.toLowerCase() === sub.name.toLowerCase() ||
                      selectedSubcategory.toLowerCase() === sub.slug.toLowerCase();
                  const subImgUri = optimizeThumbnailUrl(
                    sub.image_url || selectedCategoryObj.image_url,
                    160
                  );
                  return (
                    <Pressable
                      key={sub.id}
                      onPress={() => setSelectedSubcategory(sub.name)}
                      style={[
                        styles.subcategoryCard,
                        activeSub && styles.subcategoryCardActive,
                      ]}
                    >
                      <View style={styles.subcategoryCardImgBox}>
                        {subImgUri ? (
                          <ExpoImage
                            source={{ uri: subImgUri }}
                            style={styles.subcategoryCardImg}
                            contentFit="cover"
                            cachePolicy="memory-disk"
                            recyclingKey={subImgUri}
                          />
                        ) : (
                          <MaterialCommunityIcons
                            name={getCategoryVectorIcon(sub.slug || sub.name)}
                            size={22}
                            color="#0F2544"
                          />
                        )}
                      </View>
                      <Text
                        style={[
                          styles.subcategoryCardText,
                          activeSub && styles.subcategoryCardTextActive,
                        ]}
                        numberOfLines={2}
                      >
                        {sub.name}
                      </Text>
                    </Pressable>
                  );
                })}
              </ScrollView>
            ) : null}

            {isCatalogFiltered ? (
              <View style={styles.sectionHeader}>
                <Text style={styles.sectionTitle}>
                  {selectedSubcategoryObj?.name ||
                    selectedSubcategory ||
                    selectedCategoryObj?.name ||
                    (trimmedSearch ? `Results for "${trimmedSearch}"` : "Products")}
                </Text>
                <Text style={styles.productCount}>
                  {filteredProducts.length} items
                </Text>
              </View>
            ) : null}

            {productsLoading && products.length === 0 && !remoteSearch && (
              <View style={styles.skeletonGrid}>
                {[0, 1, 2, 3].map((idx) => (
                  <View key={idx} style={styles.skeletonProductCard}>
                    <View style={styles.skeletonProductImage} />
                    <View style={styles.skeletonLineShort} />
                    <View style={styles.skeletonLineLong} />
                    <View style={styles.skeletonButton} />
                  </View>
                ))}
              </View>
            )}

            {!productsLoading && !!productsError && products.length === 0 && !remoteSearch && (
              <View style={styles.errorBox}>
                <Text style={styles.errorText}>{productsError}</Text>
                <Pressable
                  style={styles.retryButton}
                  onPress={() => void refreshProducts()}
                >
                  <Text style={styles.retryButtonText}>Retry</Text>
                </Pressable>
              </View>
            )}

            {!productsLoading &&
              !productsError &&
              products.length === 0 &&
              !remoteSearch && (
                <Text style={styles.emptyMessage}>
                  No products are available right now.
                </Text>
              )}
          </View>
        }
        ListEmptyComponent={
          isCatalogFiltered &&
          !productsLoading &&
          (!productsError || remoteSearch !== null) &&
          (products.length > 0 || remoteSearch !== null) ? (
            <View style={styles.emptyFilterBox}>
              <Text style={styles.emptyMessage}>
                No products matched this search or category.
              </Text>
              {(selectedCategorySlug !== "all" ||
                selectedSubcategory ||
                trimmedSearch ||
                sortMode !== "default" ||
                maxPriceFilter !== null) ? (
                <Pressable
                  style={styles.resetFilterBtn}
                  onPress={resetAllFilters}
                >
                  <Text style={styles.resetFilterBtnText}>Reset Filters</Text>
                </Pressable>
              ) : null}
            </View>
          ) : undefined
        }
        ListFooterComponent={
          isCatalogFiltered && hasMoreProducts ? (
            <Pressable
              style={styles.loadMoreBtn}
              onPress={() =>
                setPaginationState((prev) => ({
                  filterKey: paginationFilterKey,
                  visibleCount:
                    (prev.filterKey === paginationFilterKey
                      ? prev.visibleCount
                      : PAGE_SIZE) + PAGE_SIZE,
                }))
              }
            >
              <Text style={styles.loadMoreBtnText}>
                Load More ({filteredProducts.length - paginatedProducts.length} remaining)
              </Text>
            </Pressable>
          ) : undefined
        }
      />
    </View>
  );
}

const styles = StyleSheet.create({
  flex: { flex: 1 },

  safeArea: {
    flex: 1,
    backgroundColor: "#F8FAFC",
  },

  modalSafeArea: {
    flex: 1,
    backgroundColor: "#F8FAFC",
  },

  header: {
    flexDirection: "row",
    alignItems: "center",
    justifyContent: "space-between",
    paddingHorizontal: 20,
    paddingVertical: 16,
    backgroundColor: "#F8FAFC",
    borderBottomWidth: 1,
    borderBottomColor: "#F1DFE8",
  },

  brandName: {
    fontSize: 25,
    fontWeight: "900",
    color: "#0F2544",
    letterSpacing: 0.2,
  },

  brandTagline: {
    fontSize: 11,
    color: "#64748B",
    marginTop: 3,
  },

  cartButton: {
    backgroundColor: "#F97316",
    paddingVertical: 11,
    paddingHorizontal: 15,
    borderRadius: 15,
    elevation: 2,
  },

  cartButtonText: {
    color: "#FFFFFF",
    fontWeight: "800",
    fontSize: 13,
  },

  listContent: {
    paddingHorizontal: 14,
    paddingTop: 8,
    paddingBottom: 28,
  },

  sectionSwitch: {
    flexDirection: "row",
    gap: 10,
    marginTop: 15,
    marginBottom: 2,
  },

  sectionSwitchCard: {
    flex: 1,
    minHeight: 76,
    flexDirection: "row",
    alignItems: "center",
    paddingHorizontal: 11,
    paddingVertical: 12,
    backgroundColor: "#FFFFFF",
    borderWidth: 1,
    borderColor: "#EEDCE5",
    borderRadius: 17,
    gap: 8,
  },

  sectionSwitchCardActive: {
    backgroundColor: "#FCE4EF",
    borderColor: "#F97316",
    borderWidth: 1.5,
  },

  grocerySwitchCardActive: {
    backgroundColor: "#EAF6E9",
    borderColor: "#55965C",
    borderWidth: 1.5,
  },

  sectionSwitchEmoji: {
    fontSize: 25,
  },

  sectionSwitchTextContainer: {
    flex: 1,
  },

  sectionSwitchTitle: {
    color: "#1E293B",
    fontWeight: "900",
    fontSize: 13,
  },

  sectionSwitchTitleActive: {
    color: "#B71F68",
  },

  grocerySwitchTitleActive: {
    color: "#32733D",
  },

  sectionSwitchSubtitle: {
    color: "#967E8C",
    fontSize: 9,
    marginTop: 4,
  },

  sectionSwitchSubtitleActive: {
    color: "#9E3C6C",
  },

  grocerySwitchSubtitleActive: {
    color: "#4D8053",
  },

  hero: {
    marginTop: 14,
    padding: 23,
    borderRadius: 24,
    backgroundColor: "#FCE4EF",
    borderWidth: 1,
    borderColor: "#F7D4E4",
  },

  groceryHero: {
    backgroundColor: "#EAF6E9",
    borderColor: "#D2E9D0",
  },

  heroEyebrow: {
    color: "#0F2544",
    fontSize: 10,
    fontWeight: "900",
    letterSpacing: 1.3,
  },

  groceryHeroEyebrow: {
    color: "#367A42",
  },

  heroTitle: {
    fontSize: 31,
    fontWeight: "900",
    color: "#55163A",
    lineHeight: 37,
    marginTop: 10,
  },

  groceryHeroTitle: {
    color: "#245C2D",
  },

  heroDescription: {
    color: "#77536A",
    fontSize: 13,
    lineHeight: 20,
    marginTop: 11,
  },

  groceryHeroDescription: {
    color: "#55765A",
  },

  trustRow: {
    flexDirection: "row",
    justifyContent: "space-around",
    paddingVertical: 17,
  },

  trustText: {
    color: "#8B3864",
    fontWeight: "700",
    fontSize: 12,
  },

  searchInput: {
    backgroundColor: "#FFFFFF",
    borderWidth: 1,
    borderColor: "#EED6E2",
    borderRadius: 15,
    paddingHorizontal: 16,
    paddingVertical: 14,
    color: "#0F2544",
    fontSize: 14,
    marginBottom: 21,
  },

  sectionTitle: {
    fontSize: 18,
    fontWeight: "900",
    color: "#0F2544",
  },

  topCategoryRailWrap: {
    backgroundColor: "#FFFFFF",
    borderBottomWidth: 1,
    borderBottomColor: "#E2E8F0",
    paddingVertical: 8,
  },

  categoryRow: {
    paddingHorizontal: 14,
    gap: 8,
  },

  categoryChip: {
    flexDirection: "row",
    alignItems: "center",
    gap: 6,
    borderWidth: 1,
    borderColor: "#E2E8F0",
    borderRadius: 999,
    paddingHorizontal: 13,
    paddingVertical: 7,
    backgroundColor: "#F8FAFC",
  },

  categoryChipActive: {
    backgroundColor: "#0F2544",
    borderColor: "#0F2544",
  },

  groceryCategoryChipActive: {
    backgroundColor: "#0F2544",
    borderColor: "#0F2544",
  },

  categoryText: {
    color: "#0F2544",
    fontSize: 12,
    fontWeight: "700",
  },

  categoryTextActive: {
    color: "#FFFFFF",
  },

  sectionHeader: {
    flexDirection: "row",
    justifyContent: "space-between",
    alignItems: "center",
    marginTop: 10,
    marginBottom: 14,
  },

  productCount: {
    color: "#967B8C",
    fontSize: 12,
  },

  productRow: {
    justifyContent: "space-between",
    gap: 10,
  },

  productCard: {
    width: "48.5%",
    backgroundColor: "#FFFFFF",
    borderRadius: 16,
    padding: 10,
    marginBottom: 12,
    borderWidth: 1,
    borderColor: "#E2E8F0",
    shadowColor: "#0F2544",
    shadowOpacity: 0.05,
    shadowRadius: 6,
    shadowOffset: { width: 0, height: 2 },
    elevation: 2,
  },

  productIcon: {
    height: 112,
    borderRadius: 12,
    backgroundColor: "#F8FAFC",
    alignItems: "center",
    justifyContent: "center",
    marginBottom: 9,
    overflow: "hidden",
  },

  groceryProductIcon: {
    backgroundColor: "#F0FDF4",
  },

  productImage: {
    width: "92%",
    height: "92%",
  },

  productEmoji: {
    fontSize: 45,
  },

  productCategory: {
    color: "#EA580C",
    fontSize: 10,
    fontWeight: "800",
    textTransform: "uppercase",
    letterSpacing: 0.3,
  },

  productBrand: {
    color: "#64748B",
    fontSize: 10.5,
    marginTop: 3,
    fontWeight: "600",
  },

  productName: {
    color: "#0F172A",
    fontWeight: "800",
    fontSize: 13.5,
    marginTop: 4,
    minHeight: 36,
    lineHeight: 18,
  },

  productDescription: {
    color: "#64748B",
    fontSize: 11,
    lineHeight: 15,
    marginTop: 4,
    minHeight: 30,
  },

  productPrice: {
    color: "#0F2544",
    fontSize: 15.5,
    fontWeight: "900",
  },

  swatchRow: {
    flexDirection: "row",
    alignItems: "center",
    gap: 4,
    marginTop: 6,
  },

  swatchDot: {
    width: 11,
    height: 11,
    borderRadius: 6,
    borderWidth: 1,
    borderColor: "#E2E8F0",
  },

  swatchMore: {
    fontSize: 9.5,
    fontWeight: "700",
    color: "#64748B",
    marginLeft: 2,
  },

  stockRow: {
    flexDirection: "row",
    alignItems: "center",
    gap: 6,
    marginTop: 6,
    flexWrap: "wrap",
  },

  stockPill: {
    paddingHorizontal: 6,
    paddingVertical: 2,
    borderRadius: 6,
  },

  stockPillIn: {
    backgroundColor: "#DCFCE7",
  },

  stockPillOut: {
    backgroundColor: "#FEE2E2",
  },

  stockPillText: {
    fontSize: 8.5,
    fontWeight: "900",
    letterSpacing: 0.4,
  },

  stockPillTextIn: {
    color: "#15803D",
  },

  stockPillTextOut: {
    color: "#B91C1C",
  },

  stockText: {
    color: "#0F2544",
    fontSize: 9.5,
    fontWeight: "700",
  },

  addButton: {
    backgroundColor: "#0F2544",
    borderRadius: 10,
    paddingVertical: 10,
    paddingHorizontal: 8,
    alignItems: "center",
    justifyContent: "center",
    marginTop: 10,
  },

  addBtnInner: {
    flexDirection: "row",
    alignItems: "center",
    justifyContent: "center",
    gap: 5,
  },

  addButtonText: {
    color: "#FFFFFF",
    fontSize: 11.5,
    fontWeight: "800",
  },

  stepperRow: {
    flexDirection: "row",
    alignItems: "center",
    justifyContent: "space-between",
    backgroundColor: "#0F2544",
    borderRadius: 10,
    paddingHorizontal: 6,
    paddingVertical: 5,
    marginTop: 10,
  },

  stepperBtn: {
    width: 28,
    height: 26,
    borderRadius: 8,
    backgroundColor: "#F97316",
    alignItems: "center",
    justifyContent: "center",
  },

  stepperQtyText: {
    color: "#FFFFFF",
    fontSize: 13,
    fontWeight: "900",
  },

  skeletonGrid: {
    flexDirection: "row",
    flexWrap: "wrap",
    justifyContent: "space-between",
    gap: 10,
    paddingVertical: 8,
  },

  skeletonProductCard: {
    width: "48.5%",
    backgroundColor: "#FFFFFF",
    borderRadius: 16,
    borderWidth: 1,
    borderColor: "#E2E8F0",
    padding: 10,
    gap: 8,
  },

  skeletonProductImage: {
    height: 112,
    borderRadius: 12,
    backgroundColor: "#E2E8F0",
  },

  skeletonLineShort: {
    height: 11,
    width: "55%",
    borderRadius: 6,
    backgroundColor: "#E2E8F0",
  },

  skeletonLineLong: {
    height: 14,
    width: "88%",
    borderRadius: 6,
    backgroundColor: "#E2E8F0",
  },

  skeletonButton: {
    height: 34,
    borderRadius: 10,
    backgroundColor: "#E2E8F0",
    marginTop: 4,
  },

  disabledButton: {
    opacity: 0.45,
  },

  statusContainer: {
    alignItems: "center",
    padding: 30,
  },

  statusText: {
    color: "#64748B",
    marginTop: 10,
  },

  errorBox: {
    padding: 16,
    backgroundColor: "#FFF0F0",
    borderRadius: 15,
    marginVertical: 12,
  },

  errorText: {
    color: "#A51D32",
    lineHeight: 20,
  },

  retryButton: {
    backgroundColor: "#F97316",
    alignSelf: "flex-start",
    paddingHorizontal: 18,
    paddingVertical: 10,
    borderRadius: 11,
    marginTop: 11,
  },

  retryButtonText: {
    color: "#FFFFFF",
    fontWeight: "800",
  },

  emptyMessage: {
    color: "#64748B",
    textAlign: "center",
    padding: 25,
    lineHeight: 21,
  },

  footer: {
    alignItems: "center",
    paddingVertical: 24,
    borderTopWidth: 1,
    borderTopColor: "#F1E1E9",
    marginTop: 14,
  },

  footerTrustGrid: {
    width: "100%",
    flexDirection: "row",
    flexWrap: "wrap",
    justifyContent: "space-between",
    gap: 8,
    marginBottom: 14,
  },

  footerTrustCard: {
    width: "48.5%",
    flexDirection: "row",
    alignItems: "center",
    gap: 7,
    backgroundColor: "#FFFFFF",
    borderWidth: 1,
    borderColor: "#E2E8F0",
    borderRadius: 12,
    paddingHorizontal: 10,
    paddingVertical: 9,
  },

  footerTrustIcon: {
    fontSize: 14,
  },

  footerTrustLabel: {
    fontSize: 11,
    fontWeight: "800",
    color: "#334155",
    flexShrink: 1,
  },

  footerBrandRow: {
    flexDirection: "row",
    alignItems: "center",
    gap: 8,
    marginTop: 2,
  },

  footerLogo: {
    width: 26,
    height: 26,
    borderRadius: 6,
  },

  footerWordmark: {
    fontSize: 18,
    fontWeight: "900",
  },

  footerTipsy: {
    color: "#1E3A8A",
  },

  footerCart: {
    color: "#F59E0B",
  },

  footerNewsletterWrap: {
    width: "100%",
    marginBottom: 8,
  },

  footerLinksRow: {
    flexDirection: "row",
    flexWrap: "wrap",
    justifyContent: "center",
    gap: 8,
    marginBottom: 16,
  },

  footerLinkPill: {
    backgroundColor: "#FFFFFF",
    borderWidth: 1,
    borderColor: "#E2E8F0",
    borderRadius: 999,
    paddingHorizontal: 11,
    paddingVertical: 6,
  },

  footerLinkText: {
    fontSize: 12,
    fontWeight: "700",
    color: "#0F2544",
  },

  footerTitle: {
    fontSize: 18,
    fontWeight: "900",
    color: "#0F2544",
  },

  footerText: {
    color: "#64748B",
    marginTop: 6,
    fontSize: 12,
  },

  footerSmall: {
    color: "#A28D99",
    marginTop: 9,
    fontSize: 10,
  },

  modalHeader: {
    flexDirection: "row",
    justifyContent: "space-between",
    alignItems: "center",
    paddingHorizontal: 20,
    paddingVertical: 17,
    borderBottomWidth: 1,
    borderBottomColor: "#F0E1E9",
  },

  modalTitleRow: {
    flexDirection: "row",
    alignItems: "center",
    gap: 10,
  },

  cartErrorBanner: {
    marginHorizontal: 20,
    marginTop: 10,
    marginBottom: 2,
  },

  modalTitle: {
    color: "#0F2544",
    fontSize: 23,
    fontWeight: "900",
  },

  closeButton: {
    color: "#8D5471",
    fontSize: 23,
    paddingHorizontal: 5,
  },

  modalLoader: {
    marginTop: 40,
  },

  emptyCart: {
    flex: 1,
    alignItems: "center",
    justifyContent: "center",
    padding: 25,
  },

  emptyCartEmoji: {
    fontSize: 55,
  },

  emptyCartTitle: {
    fontSize: 20,
    fontWeight: "900",
    color: "#0F2544",
    marginTop: 15,
  },

  emptyCartText: {
    color: "#64748B",
    textAlign: "center",
    marginTop: 8,
    marginBottom: 20,
  },

  cartList: {
    paddingHorizontal: 20,
    paddingBottom: 10,
  },

  cartItem: {
    paddingVertical: 18,
    borderBottomWidth: 1,
    borderBottomColor: "#F1E5EB",
    gap: 10,
  },

  cartItemInfo: {
    flex: 1,
  },

  cartItemName: {
    fontSize: 15,
    color: "#0F2544",
    fontWeight: "800",
  },

  cartItemPrice: {
    color: "#64748B",
    marginTop: 4,
    fontSize: 12,
  },

  cartItemSubtotal: {
    color: "#B71F68",
    fontWeight: "800",
    marginTop: 5,
  },

  quantityControls: {
    flexDirection: "row",
    alignItems: "center",
    gap: 14,
  },

  quantityButton: {
    width: 36,
    height: 36,
    borderRadius: 12,
    backgroundColor: "#FCE4EF",
    alignItems: "center",
    justifyContent: "center",
  },

  quantityButtonText: {
    fontSize: 20,
    color: "#B71F68",
    fontWeight: "900",
  },

  quantityValue: {
    color: "#0F2544",
    fontSize: 15,
    fontWeight: "800",
  },

  removeText: {
    color: "#C02D59",
    fontWeight: "700",
    fontSize: 12,
  },

  cartSummary: {
    paddingHorizontal: 20,
    paddingTop: 17,
    paddingBottom: 24,
    borderTopWidth: 1,
    borderTopColor: "#F0E1E9",
    backgroundColor: "#F8FAFC",
  },

  summaryRow: {
    flexDirection: "row",
    justifyContent: "space-between",
    alignItems: "center",
    marginBottom: 9,
  },

  summaryLabel: {
    color: "#64748B",
    fontSize: 14,
  },

  summaryValue: {
    color: "#0F2544",
    fontWeight: "800",
  },

  summaryTotal: {
    color: "#B71F68",
    fontSize: 20,
    fontWeight: "900",
  },

  summaryNote: {
    color: "#998692",
    fontSize: 11,
    lineHeight: 16,
    marginBottom: 14,
  },

  primaryButton: {
    backgroundColor: "#F97316",
    paddingVertical: 15,
    paddingHorizontal: 18,
    alignItems: "center",
    borderRadius: 15,
    marginTop: 9,
  },

  primaryButtonText: {
    color: "#FFFFFF",
    fontWeight: "900",
    fontSize: 14,
  },

  clearButton: {
    alignItems: "center",
    paddingVertical: 13,
  },

  clearButtonText: {
    color: "#B72D59",
    fontWeight: "800",
  },

  checkoutContent: {
    padding: 20,
    paddingBottom: 35,
  },

  checkoutIntro: {
    color: "#64748B",
    lineHeight: 20,
    marginBottom: 16,
  },

  savedAddressHeader: {
    flexDirection: "row",
    alignItems: "center",
    justifyContent: "space-between",
    marginTop: 4,
    marginBottom: 12,
  },

  savedAddressHeading: {
    color: "#0F2544",
    fontSize: 16,
    fontWeight: "900",
  },

  manageAddressText: {
    color: "#0F2544",
    fontSize: 12,
    fontWeight: "800",
  },

  addressLoading: {
    flexDirection: "row",
    alignItems: "center",
    gap: 10,
    paddingVertical: 15,
  },

  addressLoadingText: {
    color: "#64748B",
    fontSize: 12,
  },

  savedAddressList: {
    gap: 10,
    marginBottom: 12,
  },

  savedAddressCard: {
    backgroundColor: "#FFFFFF",
    borderWidth: 1,
    borderColor: "#E2E8F0",
    borderRadius: 14,
    padding: 14,
  },

  savedAddressCardActive: {
    borderColor: "#F97316",
    borderWidth: 2,
    backgroundColor: "#FFF4F8",
  },

  savedAddressTop: {
    flexDirection: "row",
    justifyContent: "space-between",
    alignItems: "center",
  },

  savedAddressName: {
    color: "#0F2544",
    fontWeight: "900",
    fontSize: 14,
    flex: 1,
  },

  addressRadio: {
    fontSize: 20,
    color: "#BBA4B1",
    marginLeft: 8,
  },

  addressRadioActive: {
    color: "#F97316",
  },

  defaultAddressBadge: {
    color: "#0F2544",
    fontSize: 9,
    fontWeight: "900",
    marginTop: 5,
    marginBottom: 3,
  },

  savedAddressDetails: {
    color: "#64748B",
    fontSize: 12,
    lineHeight: 18,
    marginTop: 4,
  },

  savedAddressPhone: {
    color: "#64748B",
    fontSize: 12,
    marginTop: 6,
  },

  noSavedAddress: {
    backgroundColor: "#FFF7ED",
    borderRadius: 13,
    padding: 14,
    marginBottom: 12,
  },

  noSavedAddressText: {
    color: "#64748B",
    fontSize: 12,
    lineHeight: 18,
  },

  addFirstAddressText: {
    color: "#0F2544",
    fontSize: 12,
    fontWeight: "900",
    marginTop: 10,
  },

  fieldLabel: {
    color: "#1E293B",
    fontSize: 13,
    fontWeight: "800",
    marginBottom: 7,
    marginTop: 12,
  },

  fieldInput: {
    backgroundColor: "#FFFAFC",
    borderWidth: 1,
    borderColor: "#E2E8F0",
    borderRadius: 13,
    paddingHorizontal: 14,
    paddingVertical: 13,
    color: "#0F2544",
    fontSize: 14,
  },

  multilineInput: {
    minHeight: 85,
    textAlignVertical: "top",
  },

  paymentOption: {
    padding: 15,
    borderWidth: 1,
    borderColor: "#E2E8F0",
    borderRadius: 13,
    marginTop: 9,
    backgroundColor: "#FFFFFF",
  },

  paymentOptionActive: {
    borderColor: "#F97316",
    backgroundColor: "#FFF7ED",
  },

  paymentOptionText: {
    color: "#1E293B",
    fontWeight: "700",
  },

  checkoutTotal: {
    flexDirection: "row",
    justifyContent: "space-between",
    alignItems: "center",
    paddingVertical: 18,
    marginTop: 12,
    borderTopWidth: 1,
    borderTopColor: "#F0E1E9",
  },

  checkoutDisclaimer: {
    color: "#998692",
    fontSize: 11,
    lineHeight: 17,
    marginTop: 14,
    textAlign: "center",
  },

  headerActions: {
    flexDirection: "row",
    alignItems: "center",
    gap: 8,
  },

  allCatsHeaderBtn: {
    backgroundColor: "#FFF7ED",
    borderWidth: 1,
    borderColor: "#FED7AA",
    paddingHorizontal: 11,
    paddingVertical: 8,
    borderRadius: 999,
  },

  allCatsHeaderText: {
    color: "#0F2544",
    fontSize: 12,
    fontWeight: "800",
  },

  searchWrapper: {
    flexDirection: "row",
    alignItems: "center",
    position: "relative",
    marginBottom: 10,
  },

  searchInputFlex: {
    flex: 1,
    marginBottom: 0,
    paddingRight: 40,
  },

  clearSearchBtn: {
    position: "absolute",
    right: 12,
    padding: 6,
  },

  clearSearchBtnText: {
    color: "#8A6D7E",
    fontSize: 15,
    fontWeight: "800",
  },

  liveSuggestionBox: {
    backgroundColor: "#FFFFFF",
    borderRadius: 14,
    padding: 10,
    borderWidth: 1,
    borderColor: "#F0D8E4",
    marginBottom: 14,
    gap: 8,
  },

  liveSuggestionRow: {
    flexDirection: "row",
    alignItems: "center",
    gap: 8,
  },

  liveSuggestionMeta: {
    fontSize: 12,
    color: "#64748B",
  },

  didYouMeanInline: {
    fontSize: 12.5,
    fontWeight: "800",
    color: "#0F2544",
  },

  suggestionChipScroll: {
    gap: 8,
  },

  suggestionMiniChip: {
    backgroundColor: "#FFF7ED",
    borderWidth: 1,
    borderColor: "#FED7AA",
    borderRadius: 999,
    paddingHorizontal: 10,
    paddingVertical: 5,
  },

  suggestionMiniChipText: {
    fontSize: 11.5,
    fontWeight: "700",
    color: "#8E2958",
  },

  categoryHeaderRow: {
    flexDirection: "row",
    alignItems: "center",
    justifyContent: "space-between",
    marginTop: 6,
  },

  seeAllCatsLink: {
    fontSize: 13,
    fontWeight: "800",
    color: "#0F2544",
  },

  catErrorBanner: {
    flexDirection: "row",
    alignItems: "center",
    justifyContent: "space-between",
    backgroundColor: "#FEF2F2",
    borderRadius: 10,
    paddingHorizontal: 12,
    paddingVertical: 8,
    marginVertical: 6,
  },

  catErrorText: {
    color: "#B91C1C",
    fontSize: 12,
    flex: 1,
  },

  catRetryText: {
    color: "#B91C1C",
    fontSize: 12,
    fontWeight: "800",
    marginLeft: 10,
  },

  subcategoryRow: {
    paddingVertical: 6,
    gap: 8,
    marginBottom: 4,
  },

  subcategoryChip: {
    backgroundColor: "#FFFFFF",
    borderWidth: 1,
    borderColor: "#E2E8F0",
    borderRadius: 999,
    paddingHorizontal: 12,
    paddingVertical: 6,
  },

  subcategoryChipActive: {
    backgroundColor: "#F97316",
    borderColor: "#F97316",
  },

  subcategoryChipText: {
    fontSize: 12,
    fontWeight: "700",
    color: "#0F2544",
  },

  subcategoryChipTextActive: {
    color: "#FFFFFF",
  },

  subcategoryCard: {
    width: 82,
    backgroundColor: "#FFFFFF",
    borderWidth: 1,
    borderColor: "#E2E8F0",
    borderRadius: 14,
    padding: 6,
    alignItems: "center",
    gap: 5,
  },

  subcategoryCardActive: {
    borderColor: "#F97316",
    backgroundColor: "#FFF7ED",
  },

  subcategoryCardImgBox: {
    width: 52,
    height: 52,
    borderRadius: 10,
    backgroundColor: "#F8FAFC",
    alignItems: "center",
    justifyContent: "center",
    overflow: "hidden",
  },

  subcategoryCardImg: {
    width: "100%",
    height: "100%",
  },

  subcategoryCardText: {
    fontSize: 10.5,
    fontWeight: "700",
    color: "#0F2544",
    textAlign: "center",
    lineHeight: 13,
  },

  subcategoryCardTextActive: {
    color: "#EA580C",
    fontWeight: "800",
  },

  cardDiscountBadge: {
    position: "absolute",
    top: 6,
    left: 6,
    backgroundColor: "#F97316",
    borderRadius: 6,
    paddingHorizontal: 6,
    paddingVertical: 2,
  },

  cardDiscountText: {
    color: "#FFFFFF",
    fontSize: 10,
    fontWeight: "800",
  },

  cardPriceRow: {
    flexDirection: "row",
    alignItems: "center",
    flexWrap: "wrap",
    gap: 6,
    marginTop: 6,
  },

  cardOriginalPrice: {
    fontSize: 12,
    color: "#998692",
    textDecorationLine: "line-through",
    fontWeight: "600",
  },

  outOfStockLabel: {
    color: "#B91C1C",
  },

  optionsButton: {
    backgroundColor: "#EA580C",
  },

  emptyFilterBox: {
    alignItems: "center",
    gap: 10,
    paddingVertical: 14,
  },

  resetFilterBtn: {
    backgroundColor: "#0F2544",
    borderRadius: 999,
    paddingHorizontal: 18,
    paddingVertical: 9,
  },

  resetFilterBtnText: {
    color: "#FFFFFF",
    fontSize: 13,
    fontWeight: "800",
  },

  loadMoreBtn: {
    marginTop: 8,
    marginBottom: 14,
    backgroundColor: "#0F2544",
    borderWidth: 1,
    borderColor: "#1E3A6D",
    borderRadius: 12,
    paddingVertical: 12,
    alignItems: "center",
  },

  loadMoreBtnText: {
    color: "#FFFFFF",
    fontSize: 13.5,
    fontWeight: "800",
  },

  cartItemVariant: {
    fontSize: 12,
    fontWeight: "700",
    color: "#0F2544",
    marginTop: 2,
  },

  wishlistHeaderBtn: {
    backgroundColor: "#FFF7ED",
    borderWidth: 1,
    borderColor: "#FED7AA",
    paddingHorizontal: 11,
    paddingVertical: 8,
    borderRadius: 999,
  },

  wishlistHeaderText: {
    color: "#F97316",
    fontSize: 13,
    fontWeight: "900",
  },

  notifHeaderBtn: {
    backgroundColor: "#FFF7ED",
    borderWidth: 1,
    borderColor: "#FED7AA",
    paddingHorizontal: 10,
    paddingVertical: 8,
    borderRadius: 999,
    position: "relative",
  },

  notifHeaderIcon: {
    fontSize: 14,
  },

  notifBadge: {
    position: "absolute",
    top: -4,
    right: -4,
    minWidth: 17,
    height: 17,
    borderRadius: 9,
    backgroundColor: "#F97316",
    alignItems: "center",
    justifyContent: "center",
    paddingHorizontal: 4,
  },

  notifBadgeText: {
    color: "#FFFFFF",
    fontSize: 9.5,
    fontWeight: "900",
  },

  cardWishlistBtn: {
    position: "absolute",
    top: 7,
    right: 7,
    width: 30,
    height: 30,
    borderRadius: 15,
    backgroundColor: "#FFFFFFEB",
    borderWidth: 1,
    borderColor: "#EED6E2",
    alignItems: "center",
    justifyContent: "center",
  },

  cardWishlistBtnActive: {
    backgroundColor: "#FFF7ED",
    borderColor: "#F97316",
  },

  cardWishlistIcon: {
    fontSize: 15,
    color: "#8A6D7E",
    lineHeight: 17,
  },

  cardWishlistIconActive: {
    color: "#F97316",
  },

  activeFilterBar: {
    flexDirection: "row",
    alignItems: "center",
    justifyContent: "space-between",
    backgroundColor: "#FFF7ED",
    borderWidth: 1,
    borderColor: "#FED7AA",
    borderRadius: 12,
    paddingHorizontal: 12,
    paddingVertical: 8,
    marginBottom: 8,
  },

  activeFilterChipsRow: {
    flexDirection: "row",
    flexWrap: "wrap",
    gap: 6,
    flex: 1,
  },

  activeFilterChip: {
    backgroundColor: "#0F2544",
    borderRadius: 999,
    paddingHorizontal: 10,
    paddingVertical: 4,
  },

  activeFilterText: {
    color: "#FFFFFF",
    fontSize: 11.5,
    fontWeight: "800",
  },

  activeFilterClear: {
    color: "#0F2544",
    fontSize: 12.5,
    fontWeight: "900",
    marginLeft: 10,
  },

  locationBar: {
    flexDirection: "row",
    alignItems: "center",
    justifyContent: "space-between",
    paddingHorizontal: 20,
    paddingVertical: 10,
    backgroundColor: "#FFF7ED",
    borderBottomWidth: 1,
    borderBottomColor: "#F3D1E2",
  },

  locationBarLeft: {
    flexDirection: "row",
    alignItems: "center",
    flex: 1,
    gap: 8,
  },

  locationBarPin: {
    fontSize: 16,
  },

  locationBarTextWrap: {
    flex: 1,
  },

  locationBarLabel: {
    fontSize: 9.5,
    fontWeight: "900",
    color: "#0F2544",
    letterSpacing: 0.7,
  },

  locationBarValue: {
    fontSize: 13,
    fontWeight: "800",
    color: "#0F2544",
    marginTop: 1,
  },

  locationBarAction: {
    fontSize: 12.5,
    fontWeight: "900",
    color: "#0F2544",
    marginLeft: 10,
  },

  checkoutPinBox: {
    flexDirection: "row",
    alignItems: "center",
    justifyContent: "space-between",
    backgroundColor: "#FFF7ED",
    borderWidth: 1,
    borderColor: "#FED7AA",
    borderRadius: 13,
    padding: 12,
    marginTop: 12,
    gap: 10,
  },

  checkoutPinInfo: {
    flex: 1,
  },

  checkoutPinLabel: {
    fontSize: 12.5,
    fontWeight: "900",
    color: "#0F2544",
  },

  checkoutPinCoords: {
    fontSize: 11.5,
    color: "#7A6170",
    marginTop: 2,
  },

  checkoutPinBtn: {
    backgroundColor: "#F97316",
    borderRadius: 10,
    paddingHorizontal: 12,
    paddingVertical: 8,
  },

  checkoutPinBtnText: {
    color: "#FFFFFF",
    fontSize: 12,
    fontWeight: "900",
  },

  couponBox: {
    marginTop: 18,
    padding: 13,
    backgroundColor: "#FFF7ED",
    borderWidth: 1,
    borderStyle: "dashed",
    borderColor: "#F97316",
    borderRadius: 13,
  },

  couponTitle: {
    fontSize: 13,
    fontWeight: "800",
    color: "#0F2544",
    marginBottom: 8,
  },

  welcomeCouponPill: {
    backgroundColor: "#FFFFFF",
    borderWidth: 1,
    borderColor: "#FED7AA",
    borderRadius: 9,
    paddingHorizontal: 10,
    paddingVertical: 7,
    marginBottom: 9,
  },

  welcomeCouponPillText: {
    color: "#0F2544",
    fontSize: 12,
    fontWeight: "700",
  },

  couponInputRow: {
    flexDirection: "row",
    alignItems: "center",
    gap: 8,
  },

  couponInput: {
    flex: 1,
    marginTop: 0,
    fontWeight: "800",
    backgroundColor: "#FFFFFF",
  },

  couponApplyBtn: {
    backgroundColor: "#0F2544",
    borderRadius: 11,
    paddingHorizontal: 16,
    paddingVertical: 14,
    justifyContent: "center",
    alignItems: "center",
  },

  couponApplyBtnText: {
    color: "#FFFFFF",
    fontSize: 13,
    fontWeight: "800",
  },

  couponRemoveBtn: {
    backgroundColor: "#FEE2E2",
    borderWidth: 1,
    borderColor: "#FCA5A5",
    borderRadius: 11,
    paddingHorizontal: 14,
    paddingVertical: 14,
    justifyContent: "center",
    alignItems: "center",
  },

  couponRemoveBtnText: {
    color: "#B91C1C",
    fontSize: 13,
    fontWeight: "800",
  },

  couponSuccessText: {
    color: "#15803D",
    fontSize: 12.5,
    fontWeight: "700",
    marginTop: 8,
  },

  couponErrorText: {
    color: "#B91C1C",
    fontSize: 12.5,
    fontWeight: "700",
    marginTop: 8,
  },

  checkoutSummaryBlock: {
    marginTop: 14,
    paddingTop: 12,
    borderTopWidth: 1,
    borderTopColor: "#F0E1E9",
    gap: 8,
  },

  checkoutTotalTight: {
    marginTop: 4,
    paddingVertical: 10,
  },

  discountLabel: {
    color: "#15803D",
    fontWeight: "700",
    fontSize: 13.5,
  },

  discountValue: {
    color: "#15803D",
    fontWeight: "900",
    fontSize: 14.5,
  },
});

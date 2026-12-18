
import React, { useCallback, useEffect, useMemo, useState } from "react";
import {
  ActivityIndicator,
  FlatList,
  Image,
  Pressable,
  RefreshControl,
  ScrollView,
  StatusBar,
  StyleSheet,
  Text,
  TextInput,
  View,
} from "react-native";
import { useSafeAreaInsets } from "react-native-safe-area-context";
import { useFocusEffect, useLocalSearchParams, useRouter } from "expo-router";
import { useStore } from "@/context/store-context";
import { HomepageSections } from "@/components/homepage-sections";
import { NewsletterCard } from "@/components/newsletter-card";
import {
  CatalogProduct,
  fetchSearchSuggestions,
  formatINR,
  resolveMediaUrl,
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
    cartCount,
    refreshCart,
    addToCart,
    getProductInCartQty,
    wishlistCount,
    wishlistTogglingIds,
    isWishlisted,
    toggleWishlist,
    unreadNotificationCount,
    selectedLocation,
    openCart,
    openLocationPicker,
  } = useStore();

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
    return (
      categories.find(
        (c) => c.slug.toLowerCase() === key || c.name.toLowerCase() === key
      ) ?? null
    );
  }, [categories, selectedCategorySlug]);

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
            product.category.trim().toLowerCase() ===
              selectedCategoryObj.name.trim().toLowerCase();
        } else {
          const target = selectedCategorySlug.toLowerCase();
          matchesCategory =
            product.category_slug.toLowerCase() === target ||
            product.category.trim().toLowerCase() === target;
        }
      }

      const matchesSubcategory =
        !selectedSubcategory ||
        product.subcategory.trim().toLowerCase() ===
          selectedSubcategory.trim().toLowerCase();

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
    }, [refreshCart])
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

  function openProductDetail(item: CatalogProduct) {
    router.push({
      pathname: "/product/[id]",
      params: {
        id: String(item.id),
        ...(trimmedSearch ? { q: trimmedSearch } : {}),
      },
    });
  }

  function renderProduct({ item }: { item: CatalogProduct }) {
    const qtyInCart = getProductInCartQty(item.id, null);
    const wishlisted = isWishlisted(item.id);
    const wishlistBusy = Boolean(wishlistTogglingIds[item.id]);
    const imageUri = resolveMediaUrl(item.image_url);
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
          {imageUri ? (
            <Image
              source={{ uri: imageUri }}
              style={styles.productImage}
              resizeMode="contain"
            />
          ) : (
            <Text style={styles.productEmoji}>🛍️</Text>
          )}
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
            <Text
              style={[
                styles.cardWishlistIcon,
                wishlisted && styles.cardWishlistIconActive,
              ]}
            >
              {wishlisted ? "♥" : "♡"}
            </Text>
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

        <Text
          style={[
            styles.stockText,
            !inStock && styles.outOfStockLabel,
          ]}
        >
          {inStock
            ? item.stock <= 5
              ? `Only ${item.stock} left`
              : `${item.stock} available`
            : "Out of stock"}
        </Text>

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
        ) : (
          <Pressable
            style={[
              styles.addButton,
              (!inStock || !cartLoaded) && styles.disabledButton,
            ]}
            disabled={!inStock || !cartLoaded}
            onPress={() => addToCart(item, null)}
          >
            <Text style={styles.addButtonText}>
              {qtyInCart > 0 ? `Add more (${qtyInCart})` : "+ Add to Cart"}
            </Text>
          </Pressable>
        )}
      </Pressable>
    );
  }

  return (
    <View
      style={[
        styles.safeArea,
        {
          paddingTop: insets.top + 8,
          paddingBottom: insets.bottom,
        },
      ]}
    >
      <StatusBar barStyle="dark-content" />

      <View style={styles.header}>
        <View>
          <Text style={styles.brandName}>
            {homepage?.store_setting?.store_name || "Tipsy Cart"}
          </Text>
          <Text style={styles.brandTagline}>
            {homepage?.store_setting?.tagline || "Care • Comfort • Confidence"}
          </Text>
        </View>

        <View style={styles.headerActions}>
          <Pressable
            style={styles.notifHeaderBtn}
            onPress={() => router.push("/notifications")}
          >
            <Text style={styles.notifHeaderIcon}>🔔</Text>
            {unreadNotificationCount > 0 ? (
              <View style={styles.notifBadge}>
                <Text style={styles.notifBadgeText}>
                  {unreadNotificationCount > 99 ? "99+" : unreadNotificationCount}
                </Text>
              </View>
            ) : null}
          </Pressable>

          <Pressable
            style={styles.wishlistHeaderBtn}
            onPress={() => router.push("/wishlist")}
          >
            <Text style={styles.wishlistHeaderText}>
              ♥{wishlistCount > 0 ? ` ${wishlistCount}` : ""}
            </Text>
          </Pressable>

          <Pressable
            style={styles.cartButton}
            onPress={openCart}
          >
            <Text style={styles.cartButtonText}>
              🛒 ({cartCount})
            </Text>
          </Pressable>
        </View>
      </View>

      <Pressable
        style={styles.locationBar}
        onPress={() => openLocationPicker({ returnToCheckout: false })}
      >
        <View style={styles.locationBarLeft}>
          <Text style={styles.locationBarPin}>📍</Text>
          <View style={styles.locationBarTextWrap}>
            <Text style={styles.locationBarLabel}>DELIVER TO</Text>
            <Text style={styles.locationBarValue} numberOfLines={1}>
              {selectedLocation?.display || "Select Kanpur Delivery Location"}
              {typeof selectedLocation?.distance_km === "number"
                ? ` • ${selectedLocation.distance_km} km`
                : ""}
            </Text>
          </View>
        </View>
        <Text style={styles.locationBarAction}>Change ›</Text>
      </Pressable>

      <FlatList
        data={paginatedProducts}
        keyExtractor={(item) => String(item.id)}
        renderItem={renderProduct}
        numColumns={2}
        columnWrapperStyle={styles.productRow}
        contentContainerStyle={styles.listContent}
        showsVerticalScrollIndicator={false}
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
            colors={["#D63384"]}
            tintColor="#D63384"
          />
        }
        ListHeaderComponent={
          <View>
            <View style={styles.searchWrapper}>
              <TextInput
                style={[styles.searchInput, styles.searchInputFlex]}
                placeholder="Search products, brands, flavours, colours..."
                placeholderTextColor="#A18B96"
                value={search}
                onChangeText={setSearch}
                autoCorrect={false}
                returnKeyType="search"
              />
              {search.length > 0 ? (
                <Pressable
                  style={styles.clearSearchBtn}
                  onPress={() => setSearch("")}
                >
                  <Text style={styles.clearSearchBtnText}>✕</Text>
                </Pressable>
              ) : null}
            </View>

            {trimmedSearch.length >= 2 && (suggestionsLoading || remoteSearchLoading || suggestions) ? (
              <View style={styles.liveSuggestionBox}>
                {suggestionsLoading || remoteSearchLoading ? (
                  <View style={styles.liveSuggestionRow}>
                    <ActivityIndicator size="small" color="#D63384" />
                    <Text style={styles.liveSuggestionMeta}>
                      Searching catalog...
                    </Text>
                  </View>
                ) : null}

                {(remoteSearch?.did_you_mean || suggestions?.did_you_mean) ? (
                  <Pressable
                    onPress={() =>
                      setSearch(
                        remoteSearch?.did_you_mean ||
                          suggestions?.did_you_mean ||
                          ""
                      )
                    }
                  >
                    <Text style={styles.didYouMeanInline}>
                      Did you mean:{" "}
                      {remoteSearch?.did_you_mean || suggestions?.did_you_mean}?
                    </Text>
                  </Pressable>
                ) : null}

                {suggestions?.categories?.length ? (
                  <ScrollView
                    horizontal
                    showsHorizontalScrollIndicator={false}
                    contentContainerStyle={styles.suggestionChipScroll}
                  >
                    {suggestions.categories.map((c, idx) => (
                      <Pressable
                        key={`${c.name}-${idx}`}
                        style={styles.suggestionMiniChip}
                        onPress={() => {
                          const match = categories.find(
                            (cat) =>
                              cat.name.toLowerCase() === c.name.toLowerCase()
                          );
                          handleSelectCategory(match ? match.slug : c.name);
                          setSearch("");
                        }}
                      >
                        <Text style={styles.suggestionMiniChipText}>
                          Category: {c.name}
                        </Text>
                      </Pressable>
                    ))}
                  </ScrollView>
                ) : null}

                {suggestions?.helpful_suggestions?.length ? (
                  <ScrollView
                    horizontal
                    showsHorizontalScrollIndicator={false}
                    contentContainerStyle={styles.suggestionChipScroll}
                  >
                    {suggestions.helpful_suggestions.map((term) => (
                      <Pressable
                        key={term}
                        style={styles.suggestionMiniChip}
                        onPress={() => setSearch(term)}
                      >
                        <Text style={styles.suggestionMiniChipText}>
                          Try: {term}
                        </Text>
                      </Pressable>
                    ))}
                  </ScrollView>
                ) : null}
              </View>
            ) : null}

            {!trimmedSearch &&
            selectedCategorySlug === "all" &&
            !selectedSubcategory &&
            sortMode === "default" &&
            maxPriceFilter === null ? (
              <HomepageSections
                homepage={homepage}
                homepageLoading={homepageLoading}
                homepageError={homepageError}
                onRetryHomepage={() => void refreshHomepage()}
                categories={categories}
                categoriesLoading={categoriesLoading}
                categoriesError={categoriesError}
                selectedCategorySlug={selectedCategorySlug}
                onSelectCategory={handleSelectCategory}
                onViewAllCategories={() => router.push("/(tabs)/explore")}
                onNavigateTarget={handleNavigateTarget}
                onOpenProduct={(id, variantId) =>
                  router.push({
                    pathname: "/product/[id]",
                    params: {
                      id: String(id),
                      ...(variantId != null ? { variantId: String(variantId) } : {}),
                    },
                  })
                }
                onQuickAddDeal={(deal) =>
                  addToCart(buildCatalogAdapterFromDeal(deal), null)
                }
                onToggleDealWishlist={(deal) =>
                  void toggleWishlist(buildCatalogAdapterFromDeal(deal), null)
                }
                isWishlisted={(id) => isWishlisted(id)}
                wishlistTogglingIds={wishlistTogglingIds}
                storeProducts={products}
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

            <View style={styles.categoryHeaderRow}>
              <Text style={styles.sectionTitle}>Shop by category</Text>
              {categoriesLoading ? (
                <ActivityIndicator size="small" color="#D63384" />
              ) : (
                <Pressable onPress={() => router.push("/(tabs)/explore")}>
                  <Text style={styles.seeAllCatsLink}>See all ›</Text>
                </Pressable>
              )}
            </View>

            {categoriesError && categories.length === 0 ? (
              <View style={styles.catErrorBanner}>
                <Text style={styles.catErrorText}>{categoriesError}</Text>
                <Pressable onPress={() => void refreshCategories()}>
                  <Text style={styles.catRetryText}>Retry</Text>
                </Pressable>
              </View>
            ) : null}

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
                return (
                  <Pressable
                    key={cat.id}
                    onPress={() => handleSelectCategory(cat.slug)}
                    style={[
                      styles.categoryChip,
                      isActive && styles.categoryChipActive,
                    ]}
                  >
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

            {selectedCategoryObj && selectedCategoryObj.subcategories.length > 0 ? (
              <ScrollView
                horizontal
                showsHorizontalScrollIndicator={false}
                contentContainerStyle={styles.subcategoryRow}
              >
                <Pressable
                  onPress={() => setSelectedSubcategory("")}
                  style={[
                    styles.subcategoryChip,
                    !selectedSubcategory && styles.subcategoryChipActive,
                  ]}
                >
                  <Text
                    style={[
                      styles.subcategoryChipText,
                      !selectedSubcategory && styles.subcategoryChipTextActive,
                    ]}
                  >
                    All {selectedCategoryObj.name}
                  </Text>
                </Pressable>

                {selectedCategoryObj.subcategories.map((sub) => {
                  const activeSub =
                    selectedSubcategory.toLowerCase() === sub.name.toLowerCase();
                  return (
                    <Pressable
                      key={sub.id}
                      onPress={() => setSelectedSubcategory(sub.name)}
                      style={[
                        styles.subcategoryChip,
                        activeSub && styles.subcategoryChipActive,
                      ]}
                    >
                      <Text
                        style={[
                          styles.subcategoryChipText,
                          activeSub && styles.subcategoryChipTextActive,
                        ]}
                      >
                        {sub.name}
                      </Text>
                    </Pressable>
                  );
                })}
              </ScrollView>
            ) : null}

            <View style={styles.sectionHeader}>
              <Text style={styles.sectionTitle}>
                {selectedSubcategory ||
                  selectedCategoryObj?.name ||
                  (trimmedSearch ? `Results for "${trimmedSearch}"` : "Our products")}
              </Text>
              <Text style={styles.productCount}>
                {filteredProducts.length} items
              </Text>
            </View>

            {productsLoading && products.length === 0 && !remoteSearch && (
              <View style={styles.statusContainer}>
                <ActivityIndicator size="large" color="#D63384" />
                <Text style={styles.statusText}>
                  Loading products...
                </Text>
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
                  Abhi koi product available nahi hai.
                </Text>
              )}
          </View>
        }
        ListEmptyComponent={
          !productsLoading &&
          (!productsError || remoteSearch !== null) &&
          (products.length > 0 || remoteSearch !== null) ? (
            <View style={styles.emptyFilterBox}>
              <Text style={styles.emptyMessage}>
                Is search ya category mein product nahi mila.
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
          <View>
            {hasMoreProducts ? (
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
            ) : null}
            <View style={styles.footer}>
              <View style={styles.footerNewsletterWrap}>
                <NewsletterCard />
              </View>

              <View style={styles.footerLinksRow}>
                {[
                  { label: "Track Order", route: "/track-order" as const },
                  { label: "Help", route: "/help" as const },
                  { label: "Contact", route: "/contact" as const },
                  { label: "FAQs", route: "/faqs" as const },
                  { label: "About", route: "/about" as const },
                  { label: "Shipping", route: "/shipping" as const },
                  { label: "Returns", route: "/returns" as const },
                  { label: "Privacy", route: "/privacy" as const },
                  { label: "Terms", route: "/terms" as const },
                ].map((link) => (
                  <Pressable
                    key={link.route}
                    style={styles.footerLinkPill}
                    onPress={() => router.push(link.route)}
                  >
                    <Text style={styles.footerLinkText}>{link.label}</Text>
                  </Pressable>
                ))}
              </View>

              <Text style={styles.footerTitle}>Tipsy Cart</Text>
              <Text style={styles.footerText}>
                Thoughtful essentials for everyday life.
              </Text>
              <Text style={styles.footerSmall}>
                Your comfort and privacy matter to us.
              </Text>
            </View>
          </View>
        }
      />
    </View>
  );
}

const styles = StyleSheet.create({
  flex: { flex: 1 },

  safeArea: {
    flex: 1,
    backgroundColor: "#FFF8FA",
  },

  modalSafeArea: {
    flex: 1,
    backgroundColor: "#FFF8FA",
  },

  header: {
    flexDirection: "row",
    alignItems: "center",
    justifyContent: "space-between",
    paddingHorizontal: 20,
    paddingVertical: 16,
    backgroundColor: "#FFF8FA",
    borderBottomWidth: 1,
    borderBottomColor: "#F1DFE8",
  },

  brandName: {
    fontSize: 25,
    fontWeight: "900",
    color: "#C21868",
    letterSpacing: 0.2,
  },

  brandTagline: {
    fontSize: 11,
    color: "#806676",
    marginTop: 3,
  },

  cartButton: {
    backgroundColor: "#D63384",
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
    paddingHorizontal: 20,
    paddingBottom: 35,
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
    borderColor: "#D63384",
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
    color: "#513347",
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
    color: "#B51D65",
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
    color: "#351B2A",
    fontSize: 14,
    marginBottom: 21,
  },

  sectionTitle: {
    fontSize: 18,
    fontWeight: "900",
    color: "#351B2A",
  },

  categoryRow: {
    paddingVertical: 14,
    gap: 9,
  },

  categoryChip: {
    borderWidth: 1,
    borderColor: "#E8CBD9",
    borderRadius: 22,
    paddingHorizontal: 17,
    paddingVertical: 10,
    backgroundColor: "#FFFFFF",
  },

  categoryChipActive: {
    backgroundColor: "#D63384",
    borderColor: "#D63384",
  },

  groceryCategoryChipActive: {
    backgroundColor: "#43894D",
    borderColor: "#43894D",
  },

  categoryText: {
    color: "#754B62",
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
    borderRadius: 20,
    padding: 12,
    marginBottom: 14,
    borderWidth: 1,
    borderColor: "#F0DFE8",
    elevation: 2,
  },

  productIcon: {
    height: 112,
    borderRadius: 15,
    backgroundColor: "#FFF0F6",
    alignItems: "center",
    justifyContent: "center",
    marginBottom: 11,
    overflow: "hidden",
  },

  groceryProductIcon: {
    backgroundColor: "#F0F8ED",
  },

  productImage: {
    width: "100%",
    height: "100%",
  },

  productEmoji: {
    fontSize: 45,
  },

  productCategory: {
    color: "#C02770",
    fontSize: 10,
    fontWeight: "800",
    textTransform: "uppercase",
  },

  productBrand: {
    color: "#8A7782",
    fontSize: 10,
    marginTop: 4,
    fontWeight: "700",
  },

  productName: {
    color: "#351B2A",
    fontWeight: "800",
    fontSize: 14,
    marginTop: 6,
    minHeight: 36,
  },

  productDescription: {
    color: "#8A7782",
    fontSize: 11,
    lineHeight: 15,
    marginTop: 5,
    minHeight: 30,
  },

  productPrice: {
    color: "#B71F68",
    fontSize: 17,
    fontWeight: "900",
    marginTop: 9,
  },

  stockText: {
    color: "#8C7C85",
    fontSize: 10,
    marginTop: 4,
  },

  addButton: {
    backgroundColor: "#D63384",
    borderRadius: 12,
    paddingVertical: 11,
    paddingHorizontal: 5,
    alignItems: "center",
    marginTop: 11,
  },

  addButtonText: {
    color: "#FFFFFF",
    fontSize: 11,
    fontWeight: "800",
  },

  disabledButton: {
    opacity: 0.45,
  },

  statusContainer: {
    alignItems: "center",
    padding: 30,
  },

  statusText: {
    color: "#806676",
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
    backgroundColor: "#D63384",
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
    color: "#806676",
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
    borderColor: "#F3DFE9",
    borderRadius: 999,
    paddingHorizontal: 11,
    paddingVertical: 6,
  },

  footerLinkText: {
    fontSize: 12,
    fontWeight: "700",
    color: "#9D174D",
  },

  footerTitle: {
    fontSize: 18,
    fontWeight: "900",
    color: "#C21868",
  },

  footerText: {
    color: "#806676",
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
    color: "#351B2A",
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
    color: "#351B2A",
    marginTop: 15,
  },

  emptyCartText: {
    color: "#806676",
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
    color: "#351B2A",
    fontWeight: "800",
  },

  cartItemPrice: {
    color: "#8A7782",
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
    color: "#351B2A",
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
    backgroundColor: "#FFF8FA",
  },

  summaryRow: {
    flexDirection: "row",
    justifyContent: "space-between",
    alignItems: "center",
    marginBottom: 9,
  },

  summaryLabel: {
    color: "#806676",
    fontSize: 14,
  },

  summaryValue: {
    color: "#351B2A",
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
    backgroundColor: "#D63384",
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
    color: "#806676",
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
    color: "#351B2A",
    fontSize: 16,
    fontWeight: "900",
  },

  manageAddressText: {
    color: "#C21868",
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
    color: "#806676",
    fontSize: 12,
  },

  savedAddressList: {
    gap: 10,
    marginBottom: 12,
  },

  savedAddressCard: {
    backgroundColor: "#FFFFFF",
    borderWidth: 1,
    borderColor: "#E9D4E0",
    borderRadius: 14,
    padding: 14,
  },

  savedAddressCardActive: {
    borderColor: "#D63384",
    borderWidth: 2,
    backgroundColor: "#FFF4F8",
  },

  savedAddressTop: {
    flexDirection: "row",
    justifyContent: "space-between",
    alignItems: "center",
  },

  savedAddressName: {
    color: "#351B2A",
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
    color: "#D63384",
  },

  defaultAddressBadge: {
    color: "#B51D65",
    fontSize: 9,
    fontWeight: "900",
    marginTop: 5,
    marginBottom: 3,
  },

  savedAddressDetails: {
    color: "#806676",
    fontSize: 12,
    lineHeight: 18,
    marginTop: 4,
  },

  savedAddressPhone: {
    color: "#806676",
    fontSize: 12,
    marginTop: 6,
  },

  noSavedAddress: {
    backgroundColor: "#FFF0F6",
    borderRadius: 13,
    padding: 14,
    marginBottom: 12,
  },

  noSavedAddressText: {
    color: "#806676",
    fontSize: 12,
    lineHeight: 18,
  },

  addFirstAddressText: {
    color: "#B51D65",
    fontSize: 12,
    fontWeight: "900",
    marginTop: 10,
  },

  fieldLabel: {
    color: "#513347",
    fontSize: 13,
    fontWeight: "800",
    marginBottom: 7,
    marginTop: 12,
  },

  fieldInput: {
    backgroundColor: "#FFFAFC",
    borderWidth: 1,
    borderColor: "#E9D4E0",
    borderRadius: 13,
    paddingHorizontal: 14,
    paddingVertical: 13,
    color: "#351B2A",
    fontSize: 14,
  },

  multilineInput: {
    minHeight: 85,
    textAlignVertical: "top",
  },

  paymentOption: {
    padding: 15,
    borderWidth: 1,
    borderColor: "#E9D4E0",
    borderRadius: 13,
    marginTop: 9,
    backgroundColor: "#FFFFFF",
  },

  paymentOptionActive: {
    borderColor: "#D63384",
    backgroundColor: "#FFF0F6",
  },

  paymentOptionText: {
    color: "#513347",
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
    backgroundColor: "#FFF0F6",
    borderWidth: 1,
    borderColor: "#F3C6D9",
    paddingHorizontal: 11,
    paddingVertical: 8,
    borderRadius: 999,
  },

  allCatsHeaderText: {
    color: "#B51D65",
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
    color: "#806676",
  },

  didYouMeanInline: {
    fontSize: 12.5,
    fontWeight: "800",
    color: "#B51D65",
  },

  suggestionChipScroll: {
    gap: 8,
  },

  suggestionMiniChip: {
    backgroundColor: "#FFF0F6",
    borderWidth: 1,
    borderColor: "#F3C6D9",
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
    color: "#B51D65",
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
    borderColor: "#E9D4E0",
    borderRadius: 999,
    paddingHorizontal: 12,
    paddingVertical: 6,
  },

  subcategoryChipActive: {
    backgroundColor: "#351B2A",
    borderColor: "#351B2A",
  },

  subcategoryChipText: {
    fontSize: 12,
    fontWeight: "700",
    color: "#513347",
  },

  subcategoryChipTextActive: {
    color: "#FFFFFF",
  },

  cardDiscountBadge: {
    position: "absolute",
    top: 8,
    left: 8,
    backgroundColor: "#DC2626",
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
    backgroundColor: "#0F5132",
  },

  emptyFilterBox: {
    alignItems: "center",
    gap: 10,
    paddingVertical: 14,
  },

  resetFilterBtn: {
    backgroundColor: "#D63384",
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
    backgroundColor: "#FFF0F6",
    borderWidth: 1,
    borderColor: "#F3C6D9",
    borderRadius: 14,
    paddingVertical: 12,
    alignItems: "center",
  },

  loadMoreBtnText: {
    color: "#B51D65",
    fontSize: 13.5,
    fontWeight: "800",
  },

  cartItemVariant: {
    fontSize: 12,
    fontWeight: "700",
    color: "#B51D65",
    marginTop: 2,
  },

  wishlistHeaderBtn: {
    backgroundColor: "#FFF0F6",
    borderWidth: 1,
    borderColor: "#F3C6D9",
    paddingHorizontal: 11,
    paddingVertical: 8,
    borderRadius: 999,
  },

  wishlistHeaderText: {
    color: "#D63384",
    fontSize: 13,
    fontWeight: "900",
  },

  notifHeaderBtn: {
    backgroundColor: "#FFF0F6",
    borderWidth: 1,
    borderColor: "#F3C6D9",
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
    backgroundColor: "#D63384",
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
    backgroundColor: "#FFF0F6",
    borderColor: "#D63384",
  },

  cardWishlistIcon: {
    fontSize: 15,
    color: "#8A6D7E",
    lineHeight: 17,
  },

  cardWishlistIconActive: {
    color: "#D63384",
  },

  activeFilterBar: {
    flexDirection: "row",
    alignItems: "center",
    justifyContent: "space-between",
    backgroundColor: "#FFF0F6",
    borderWidth: 1,
    borderColor: "#FBCFE8",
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
    backgroundColor: "#BE185D",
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
    color: "#9D174D",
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
    backgroundColor: "#FFF0F6",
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
    color: "#9D174D",
    letterSpacing: 0.7,
  },

  locationBarValue: {
    fontSize: 13,
    fontWeight: "800",
    color: "#351B2A",
    marginTop: 1,
  },

  locationBarAction: {
    fontSize: 12.5,
    fontWeight: "900",
    color: "#C21868",
    marginLeft: 10,
  },

  checkoutPinBox: {
    flexDirection: "row",
    alignItems: "center",
    justifyContent: "space-between",
    backgroundColor: "#FFF0F6",
    borderWidth: 1,
    borderColor: "#F3C6D9",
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
    color: "#351B2A",
  },

  checkoutPinCoords: {
    fontSize: 11.5,
    color: "#7A6170",
    marginTop: 2,
  },

  checkoutPinBtn: {
    backgroundColor: "#D63384",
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
    backgroundColor: "#FDF2F8",
    borderWidth: 1,
    borderStyle: "dashed",
    borderColor: "#F472B6",
    borderRadius: 13,
  },

  couponTitle: {
    fontSize: 13,
    fontWeight: "800",
    color: "#A51655",
    marginBottom: 8,
  },

  welcomeCouponPill: {
    backgroundColor: "#FFFFFF",
    borderWidth: 1,
    borderColor: "#FBCFE8",
    borderRadius: 9,
    paddingHorizontal: 10,
    paddingVertical: 7,
    marginBottom: 9,
  },

  welcomeCouponPillText: {
    color: "#9D174D",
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
    backgroundColor: "#A51655",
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

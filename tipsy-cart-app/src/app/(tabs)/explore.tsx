import React, { useEffect, useMemo, useState } from 'react';
import {
  ActivityIndicator,
  Image,
  RefreshControl,
  SafeAreaView,
  ScrollView,
  StatusBar,
  StyleSheet,
  Text,
  TextInput,
  TouchableOpacity,
  View,
} from 'react-native';
import { useRouter } from 'expo-router';

import { useStore } from '@/context/store-context';
import {
  Category,
  fetchSearchSuggestions,
  resolveMediaUrl,
  SearchSuggestionsResponse,
  Subcategory,
} from '@/services/catalog';

export default function ExploreScreen() {
  const router = useRouter();
  const {
    categories,
    categoriesLoading,
    categoriesError,
    refreshCategories,
    products,
    cartCount,
    openCart,
  } = useStore();

  const [searchText, setSearchText] = useState('');
  const [refreshing, setRefreshing] = useState(false);
  const [suggestionsLoading, setSuggestionsLoading] = useState(false);
  const [suggestionsError, setSuggestionsError] = useState('');
  const [suggestions, setSuggestions] = useState<SearchSuggestionsResponse | null>(
    null
  );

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
            setSuggestionsError('Suggestions load nahi ho sake.');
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
      const slugKey = (p.category_slug || '').toLowerCase();
      const nameKey = (p.category || '').toLowerCase();
      if (slugKey) {
        map.set(slugKey, (map.get(slugKey) ?? 0) + 1);
      }
      if (nameKey && nameKey !== slugKey) {
        map.set(nameKey, (map.get(nameKey) ?? 0) + 1);
      }
    }
    return map;
  }, [products]);

  const handleRefresh = async () => {
    setRefreshing(true);
    try {
      await refreshCategories();
    } finally {
      setRefreshing(false);
    }
  };

  const openCategoryInHome = (cat: Category, sub?: Subcategory) => {
    router.push({
      pathname: '/(tabs)',
      params: {
        categorySlug: cat.slug,
        categoryName: cat.name,
        ...(sub ? { subcategory: sub.name } : {}),
      },
    });
  };

  const submitSearchToHome = (queryOverride?: string) => {
    const q = (queryOverride ?? trimmedQuery).trim();
    if (!q) {
      return;
    }
    router.push({
      pathname: '/(tabs)',
      params: { q },
    });
  };

  const openSuggestedCategory = (categoryName: string) => {
    const matched = categories.find(
      (c) => c.name.toLowerCase() === categoryName.toLowerCase()
    );
    if (matched) {
      openCategoryInHome(matched);
      return;
    }
    router.push({
      pathname: '/(tabs)',
      params: { categoryName },
    });
  };

  const hasSuggestionContent =
    suggestions &&
    (suggestions.products.length > 0 ||
      suggestions.categories.length > 0 ||
      suggestions.colours.length > 0 ||
      Boolean(suggestions.did_you_mean) ||
      Boolean(suggestions.helpful_suggestions?.length));

  return (
    <SafeAreaView style={styles.safeArea}>
      <StatusBar barStyle="dark-content" />
      <ScrollView
        style={styles.container}
        contentContainerStyle={styles.contentContainer}
        showsVerticalScrollIndicator={false}
        keyboardShouldPersistTaps="handled"
        refreshControl={
          <RefreshControl
            refreshing={refreshing}
            onRefresh={() => void handleRefresh()}
            colors={['#0F5132']}
            tintColor="#0F5132"
          />
        }
      >
        <View style={styles.header}>
          <View style={styles.headerTopRow}>
            <View style={styles.headerTextCol}>
              <Text style={styles.brandTag}>TIPSYCART CATALOG</Text>
              <Text style={styles.pageTitle}>Categories & Search</Text>
              <Text style={styles.pageSubtitle}>
                {categories.length > 0
                  ? `${categories.length} live categories • Tap any category or subcategory`
                  : 'Browse TipsyCart categories and instant search'}
              </Text>
            </View>
            <View style={styles.headerActionsRow}>
              <TouchableOpacity
                style={styles.browseAllPill}
                onPress={() => router.push('/(tabs)')}
                activeOpacity={0.85}
              >
                <Text style={styles.browseAllPillText}>All Products</Text>
              </TouchableOpacity>
              <TouchableOpacity
                style={styles.cartHeaderPill}
                onPress={openCart}
                activeOpacity={0.85}
              >
                <Text style={styles.cartHeaderPillText}>
                  🛒 ({cartCount})
                </Text>
              </TouchableOpacity>
            </View>
          </View>

          <View style={styles.searchBarRow}>
            <Text style={styles.searchIcon}>🔍</Text>
            <TextInput
              style={styles.searchInput}
              placeholder="Search products, brands, flavours, colours..."
              placeholderTextColor="#9CA3AF"
              value={searchText}
              onChangeText={setSearchText}
              returnKeyType="search"
              onSubmitEditing={() => submitSearchToHome()}
            />
            {searchText.length > 0 ? (
              <TouchableOpacity
                style={styles.clearBtn}
                onPress={() => setSearchText('')}
              >
                <Text style={styles.clearBtnText}>✕</Text>
              </TouchableOpacity>
            ) : null}
            {trimmedQuery.length > 0 ? (
              <TouchableOpacity
                style={styles.goBtn}
                onPress={() => submitSearchToHome()}
              >
                <Text style={styles.goBtnText}>Go</Text>
              </TouchableOpacity>
            ) : null}
          </View>
        </View>

        {trimmedQuery.length >= 2 ? (
          <View style={styles.suggestionsCard}>
            <View style={styles.suggestionsHeader}>
              <Text style={styles.suggestionsTitle}>
                Suggestions for &ldquo;{trimmedQuery}&rdquo;
              </Text>
              <TouchableOpacity onPress={() => submitSearchToHome()}>
                <Text style={styles.viewAllResultsLink}>View All Results →</Text>
              </TouchableOpacity>
            </View>

            {suggestionsLoading ? (
              <View style={styles.suggestionLoadingRow}>
                <ActivityIndicator size="small" color="#0F5132" />
                <Text style={styles.suggestionMetaText}>
                  Searching live catalog...
                </Text>
              </View>
            ) : null}

            {suggestionsError ? (
              <Text style={styles.suggestionErrorText}>{suggestionsError}</Text>
            ) : null}

            {suggestions?.did_you_mean ? (
              <TouchableOpacity
                style={styles.didYouMeanBtn}
                onPress={() => setSearchText(suggestions.did_you_mean)}
              >
                <Text style={styles.didYouMeanText}>
                  Did you mean: <Text style={styles.boldText}>{suggestions.did_you_mean}</Text>?
                </Text>
              </TouchableOpacity>
            ) : null}

            {suggestions?.categories?.length ? (
              <View style={styles.suggestionGroup}>
                <Text style={styles.suggestionGroupLabel}>CATEGORIES</Text>
                <View style={styles.chipWrap}>
                  {suggestions.categories.map((cat, idx) => (
                    <TouchableOpacity
                      key={`${cat.name}-${idx}`}
                      style={styles.suggestionCatChip}
                      onPress={() => openSuggestedCategory(cat.name)}
                    >
                      <Text style={styles.suggestionCatChipText}>{cat.name}</Text>
                    </TouchableOpacity>
                  ))}
                </View>
              </View>
            ) : null}

            {suggestions?.products?.length ? (
              <View style={styles.suggestionGroup}>
                <Text style={styles.suggestionGroupLabel}>PRODUCTS</Text>
                {suggestions.products.map((item) => (
                  <TouchableOpacity
                    key={item.id}
                    style={styles.suggestionProductRow}
                    onPress={() =>
                      router.push({
                        pathname: '/product/[id]',
                        params: { id: String(item.id), q: trimmedQuery },
                      })
                    }
                    activeOpacity={0.85}
                  >
                    {item.image_url ? (
                      <Image
                        source={{ uri: resolveMediaUrl(item.image_url) }}
                        style={styles.suggestionThumb}
                        resizeMode="cover"
                      />
                    ) : (
                      <View style={styles.suggestionThumbFallback}>
                        <Text>🛍️</Text>
                      </View>
                    )}
                    <View style={styles.suggestionProductInfo}>
                      <Text style={styles.suggestionProductName} numberOfLines={1}>
                        {item.name}
                      </Text>
                      <Text style={styles.suggestionProductMeta} numberOfLines={1}>
                        {[item.brand, item.category, item.pack_size]
                          .filter(Boolean)
                          .join(' • ')}
                      </Text>
                    </View>
                    <Text style={styles.suggestionPrice}>₹{item.price}</Text>
                  </TouchableOpacity>
                ))}
              </View>
            ) : null}

            {suggestions?.colours?.length ? (
              <View style={styles.suggestionGroup}>
                <Text style={styles.suggestionGroupLabel}>COLOURS & VARIANTS</Text>
                <View style={styles.chipWrap}>
                  {suggestions.colours.map((col) => (
                    <TouchableOpacity
                      key={col.id}
                      style={styles.suggestionCatChip}
                      onPress={() =>
                        router.push({
                          pathname: '/product/[id]',
                          params: { id: String(col.product_id), q: trimmedQuery },
                        })
                      }
                    >
                      <View
                        style={[
                          styles.colourSwatchDot,
                          { backgroundColor: col.color_code || '#9CA3AF' },
                        ]}
                      />
                      <Text style={styles.suggestionCatChipText}>
                        {col.product_name} ({col.name})
                      </Text>
                    </TouchableOpacity>
                  ))}
                </View>
              </View>
            ) : null}

            {suggestions?.helpful_suggestions?.length ? (
              <View style={styles.suggestionGroup}>
                <Text style={styles.suggestionGroupLabel}>TRY SEARCHING</Text>
                <View style={styles.chipWrap}>
                  {suggestions.helpful_suggestions.map((term) => (
                    <TouchableOpacity
                      key={term}
                      style={styles.helpfulChip}
                      onPress={() => setSearchText(term)}
                    >
                      <Text style={styles.helpfulChipText}>{term}</Text>
                    </TouchableOpacity>
                  ))}
                </View>
              </View>
            ) : null}

            {!suggestionsLoading && !suggestionsError && suggestions && !hasSuggestionContent ? (
              <Text style={styles.suggestionMetaText}>
                No quick suggestions matched. Tap &ldquo;View All Results&rdquo; to search all products.
              </Text>
            ) : null}
          </View>
        ) : null}

        {categoriesLoading && categories.length === 0 ? (
          <View style={styles.stateCard}>
            <ActivityIndicator size="large" color="#0F5132" />
            <Text style={styles.stateTitle}>Loading categories...</Text>
            <Text style={styles.stateText}>
              Fetching live store categories from TipsyCart.
            </Text>
          </View>
        ) : categoriesError && categories.length === 0 ? (
          <View style={styles.stateCard}>
            <Text style={styles.stateEmoji}>⚠️</Text>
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
            <Text style={styles.stateEmoji}>🗂️</Text>
            <Text style={styles.stateTitle}>No categories found</Text>
            <Text style={styles.stateText}>
              {trimmedQuery
                ? `"${trimmedQuery}" se koi category match nahi hui.`
                : 'No categories available right now.'}
            </Text>
            {trimmedQuery ? (
              <TouchableOpacity
                style={styles.retryBtn}
                onPress={() => submitSearchToHome()}
              >
                <Text style={styles.retryBtnText}>Search Products Instead</Text>
              </TouchableOpacity>
            ) : null}
          </View>
        ) : (
          <View style={styles.categoryList}>
            {filteredCategories.map((cat) => {
              const imageUri = resolveMediaUrl(cat.image_url);
              const count =
                productCountByCategory.get(cat.slug.toLowerCase()) ??
                productCountByCategory.get(cat.name.toLowerCase()) ??
                0;

              return (
                <View key={cat.id} style={styles.categoryCard}>
                  <TouchableOpacity
                    style={styles.categoryTopRow}
                    onPress={() => openCategoryInHome(cat)}
                    activeOpacity={0.85}
                  >
                    {imageUri ? (
                      <Image
                        source={{ uri: imageUri }}
                        style={styles.categoryImage}
                        resizeMode="cover"
                      />
                    ) : (
                      <View style={styles.categoryImageFallback}>
                        <Text style={styles.categoryFallbackEmoji}>🛒</Text>
                      </View>
                    )}

                    <View style={styles.categoryInfo}>
                      <Text style={styles.categoryName}>{cat.name}</Text>
                      {cat.description ? (
                        <Text style={styles.categoryDesc} numberOfLines={2}>
                          {cat.description}
                        </Text>
                      ) : null}
                      <View style={styles.categoryMetaRow}>
                        {cat.subcategories.length > 0 ? (
                          <Text style={styles.categoryMetaPill}>
                            {cat.subcategories.length} subcategories
                          </Text>
                        ) : null}
                        {count > 0 ? (
                          <Text style={styles.categoryMetaPill}>
                            {count} items
                          </Text>
                        ) : null}
                      </View>
                    </View>

                    <Text style={styles.chevronText}>›</Text>
                  </TouchableOpacity>

                  {cat.subcategories.length > 0 ? (
                    <View style={styles.subcategoriesWrap}>
                      {cat.subcategories.map((sub) => (
                        <TouchableOpacity
                          key={sub.id}
                          style={styles.subcategoryChip}
                          onPress={() => openCategoryInHome(cat, sub)}
                          activeOpacity={0.82}
                        >
                          <Text style={styles.subcategoryChipText}>
                            {sub.name}
                          </Text>
                        </TouchableOpacity>
                      ))}
                    </View>
                  ) : null}
                </View>
              );
            })}
          </View>
        )}
      </ScrollView>
    </SafeAreaView>
  );
}

const styles = StyleSheet.create({
  safeArea: {
    flex: 1,
    backgroundColor: '#F5F7F5',
  },
  container: {
    flex: 1,
    backgroundColor: '#F5F7F5',
  },
  contentContainer: {
    paddingBottom: 32,
  },
  header: {
    backgroundColor: '#FFFFFF',
    paddingHorizontal: 16,
    paddingTop: 14,
    paddingBottom: 16,
    borderBottomWidth: 1,
    borderBottomColor: '#E5E7EB',
    gap: 12,
  },
  headerTopRow: {
    flexDirection: 'row',
    alignItems: 'flex-start',
    justifyContent: 'space-between',
    gap: 12,
  },
  headerTextCol: {
    flex: 1,
  },
  brandTag: {
    fontSize: 11,
    fontWeight: '800',
    letterSpacing: 1,
    color: '#0F5132',
    marginBottom: 4,
  },
  pageTitle: {
    fontSize: 22,
    fontWeight: '900',
    color: '#111827',
  },
  pageSubtitle: {
    fontSize: 12.5,
    color: '#6B7280',
    marginTop: 2,
  },
  headerActionsRow: {
    flexDirection: 'row',
    alignItems: 'center',
    gap: 8,
  },
  browseAllPill: {
    backgroundColor: '#ECFDF5',
    borderWidth: 1,
    borderColor: '#A7F3D0',
    borderRadius: 999,
    paddingHorizontal: 12,
    paddingVertical: 7,
  },
  browseAllPillText: {
    fontSize: 12,
    fontWeight: '800',
    color: '#0F5132',
  },
  cartHeaderPill: {
    backgroundColor: '#FDF2F8',
    borderWidth: 1,
    borderColor: '#FBCFE8',
    borderRadius: 999,
    paddingHorizontal: 12,
    paddingVertical: 7,
  },
  cartHeaderPillText: {
    fontSize: 12,
    fontWeight: '800',
    color: '#A51655',
  },
  searchBarRow: {
    flexDirection: 'row',
    alignItems: 'center',
    backgroundColor: '#F3F4F6',
    borderRadius: 14,
    borderWidth: 1,
    borderColor: '#E5E7EB',
    paddingHorizontal: 12,
    height: 46,
    gap: 8,
  },
  searchIcon: {
    fontSize: 15,
  },
  searchInput: {
    flex: 1,
    fontSize: 14,
    color: '#111827',
    fontWeight: '500',
  },
  clearBtn: {
    paddingHorizontal: 6,
    paddingVertical: 4,
  },
  clearBtnText: {
    fontSize: 14,
    fontWeight: '800',
    color: '#6B7280',
  },
  goBtn: {
    backgroundColor: '#0F5132',
    paddingHorizontal: 12,
    paddingVertical: 6,
    borderRadius: 9,
  },
  goBtnText: {
    color: '#FFFFFF',
    fontSize: 12,
    fontWeight: '800',
  },
  suggestionsCard: {
    marginHorizontal: 16,
    marginTop: 14,
    backgroundColor: '#FFFFFF',
    borderRadius: 16,
    padding: 14,
    borderWidth: 1,
    borderColor: '#D1FAE5',
    gap: 12,
  },
  suggestionsHeader: {
    flexDirection: 'row',
    alignItems: 'center',
    justifyContent: 'space-between',
    gap: 8,
  },
  suggestionsTitle: {
    fontSize: 13.5,
    fontWeight: '800',
    color: '#111827',
    flex: 1,
  },
  viewAllResultsLink: {
    fontSize: 12.5,
    fontWeight: '800',
    color: '#0F5132',
  },
  suggestionLoadingRow: {
    flexDirection: 'row',
    alignItems: 'center',
    gap: 8,
  },
  suggestionMetaText: {
    fontSize: 12.5,
    color: '#6B7280',
  },
  suggestionErrorText: {
    fontSize: 12.5,
    color: '#DC2626',
    fontWeight: '600',
  },
  didYouMeanBtn: {
    backgroundColor: '#FFFBEB',
    borderWidth: 1,
    borderColor: '#FDE68A',
    borderRadius: 10,
    paddingHorizontal: 10,
    paddingVertical: 7,
  },
  didYouMeanText: {
    fontSize: 12.5,
    color: '#92400E',
  },
  boldText: {
    fontWeight: '900',
  },
  suggestionGroup: {
    gap: 7,
  },
  suggestionGroupLabel: {
    fontSize: 10.5,
    fontWeight: '800',
    color: '#6B7280',
    letterSpacing: 0.6,
  },
  chipWrap: {
    flexDirection: 'row',
    flexWrap: 'wrap',
    gap: 8,
  },
  suggestionCatChip: {
    flexDirection: 'row',
    alignItems: 'center',
    gap: 6,
    backgroundColor: '#ECFDF5',
    borderWidth: 1,
    borderColor: '#A7F3D0',
    borderRadius: 999,
    paddingHorizontal: 11,
    paddingVertical: 6,
  },
  suggestionCatChipText: {
    fontSize: 12,
    fontWeight: '700',
    color: '#0F5132',
  },
  colourSwatchDot: {
    width: 11,
    height: 11,
    borderRadius: 6,
    borderWidth: 1,
    borderColor: '#D1D5DB',
  },
  helpfulChip: {
    backgroundColor: '#F3F4F6',
    borderRadius: 999,
    paddingHorizontal: 11,
    paddingVertical: 6,
  },
  helpfulChipText: {
    fontSize: 12,
    fontWeight: '700',
    color: '#374151',
  },
  suggestionProductRow: {
    flexDirection: 'row',
    alignItems: 'center',
    gap: 10,
    paddingVertical: 6,
    borderBottomWidth: 1,
    borderBottomColor: '#F3F4F6',
  },
  suggestionThumb: {
    width: 42,
    height: 42,
    borderRadius: 10,
    backgroundColor: '#F3F4F6',
  },
  suggestionThumbFallback: {
    width: 42,
    height: 42,
    borderRadius: 10,
    backgroundColor: '#ECFDF5',
    alignItems: 'center',
    justifyContent: 'center',
  },
  suggestionProductInfo: {
    flex: 1,
  },
  suggestionProductName: {
    fontSize: 13.5,
    fontWeight: '700',
    color: '#111827',
  },
  suggestionProductMeta: {
    fontSize: 11.5,
    color: '#6B7280',
    marginTop: 1,
  },
  suggestionPrice: {
    fontSize: 13.5,
    fontWeight: '900',
    color: '#0F5132',
  },
  stateCard: {
    marginHorizontal: 16,
    marginTop: 20,
    backgroundColor: '#FFFFFF',
    borderRadius: 18,
    padding: 24,
    borderWidth: 1,
    borderColor: '#E5E7EB',
    alignItems: 'center',
    gap: 8,
  },
  stateEmoji: {
    fontSize: 36,
  },
  stateTitle: {
    fontSize: 17,
    fontWeight: '800',
    color: '#111827',
    textAlign: 'center',
  },
  stateText: {
    fontSize: 13,
    color: '#6B7280',
    textAlign: 'center',
  },
  retryBtn: {
    marginTop: 6,
    backgroundColor: '#0F5132',
    paddingHorizontal: 18,
    paddingVertical: 10,
    borderRadius: 12,
  },
  retryBtnText: {
    color: '#FFFFFF',
    fontSize: 13.5,
    fontWeight: '800',
  },
  categoryList: {
    paddingHorizontal: 16,
    paddingTop: 14,
    gap: 12,
  },
  categoryCard: {
    backgroundColor: '#FFFFFF',
    borderRadius: 18,
    padding: 14,
    borderWidth: 1,
    borderColor: '#E5E7EB',
    gap: 10,
  },
  categoryTopRow: {
    flexDirection: 'row',
    alignItems: 'center',
    gap: 12,
  },
  categoryImage: {
    width: 62,
    height: 62,
    borderRadius: 14,
    backgroundColor: '#F3F4F6',
  },
  categoryImageFallback: {
    width: 62,
    height: 62,
    borderRadius: 14,
    backgroundColor: '#ECFDF5',
    alignItems: 'center',
    justifyContent: 'center',
  },
  categoryFallbackEmoji: {
    fontSize: 26,
  },
  categoryInfo: {
    flex: 1,
    gap: 3,
  },
  categoryName: {
    fontSize: 15.5,
    fontWeight: '900',
    color: '#111827',
  },
  categoryDesc: {
    fontSize: 12.5,
    color: '#6B7280',
    lineHeight: 17,
  },
  categoryMetaRow: {
    flexDirection: 'row',
    flexWrap: 'wrap',
    gap: 6,
    marginTop: 2,
  },
  categoryMetaPill: {
    fontSize: 11,
    fontWeight: '700',
    color: '#0F5132',
    backgroundColor: '#ECFDF5',
    paddingHorizontal: 8,
    paddingVertical: 2,
    borderRadius: 6,
  },
  chevronText: {
    fontSize: 24,
    fontWeight: '700',
    color: '#9CA3AF',
    paddingLeft: 4,
  },
  subcategoriesWrap: {
    flexDirection: 'row',
    flexWrap: 'wrap',
    gap: 8,
    paddingTop: 4,
    borderTopWidth: 1,
    borderTopColor: '#F3F4F6',
  },
  subcategoryChip: {
    backgroundColor: '#F9FAFB',
    borderWidth: 1,
    borderColor: '#E5E7EB',
    borderRadius: 999,
    paddingHorizontal: 11,
    paddingVertical: 6,
  },
  subcategoryChipText: {
    fontSize: 12,
    fontWeight: '700',
    color: '#374151',
  },
});

import React, { useEffect, useMemo, useState } from 'react';
import {
  ActivityIndicator,
  Image,
  RefreshControl,
  ScrollView,
  StatusBar,
  StyleSheet,
  Text,
  TouchableOpacity,
  View,
} from 'react-native';
import { useSafeAreaInsets } from 'react-native-safe-area-context';
import { useRouter } from 'expo-router';

import { StoreHeader } from '@/components/store-header';
import { useStore } from '@/context/store-context';
import {
  Category,
  fetchSearchSuggestions,
  resolveMediaUrl,
  SearchSuggestionsResponse,
  Subcategory,
} from '@/services/catalog';

export default function ExploreScreen() {
  const insets = useSafeAreaInsets();
  const router = useRouter();
  const {
    categories,
    categoriesLoading,
    categoriesError,
    refreshCategories,
    products,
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

      <ScrollView
        style={styles.container}
        contentContainerStyle={styles.contentContainer}
        showsVerticalScrollIndicator={false}
        keyboardShouldPersistTaps="handled"
        refreshControl={
          <RefreshControl
            refreshing={refreshing}
            onRefresh={() => void handleRefresh()}
            colors={['#BE185D']}
            tintColor="#BE185D"
          />
        }
      >
        <View style={styles.catalogSubheader}>
          <View style={styles.headerTextCol}>
            <Text style={styles.brandTag}>TIPSYCART CATALOG</Text>
            <Text style={styles.pageTitle}>All Categories</Text>
            <Text style={styles.pageSubtitle}>
              {categories.length > 0
                ? `${categories.length} live categories • Tap any category or subcategory`
                : 'Browse TipsyCart categories and instant search'}
            </Text>
          </View>
          <TouchableOpacity
            style={styles.browseAllPill}
            onPress={() => router.push('/(tabs)')}
            activeOpacity={0.85}
          >
            <Text style={styles.browseAllPillText}>All Products →</Text>
          </TouchableOpacity>
        </View>

        {categoriesLoading && categories.length === 0 ? (
          <View style={styles.stateCard}>
            <ActivityIndicator size="large" color="#BE185D" />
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
    </View>
  );
}

const styles = StyleSheet.create({
  safeArea: {
    flex: 1,
    backgroundColor: '#FFFAFD',
  },
  container: {
    flex: 1,
    backgroundColor: '#FFFAFD',
  },
  contentContainer: {
    paddingBottom: 32,
  },
  catalogSubheader: {
    backgroundColor: '#FFF7FA',
    paddingHorizontal: 16,
    paddingVertical: 14,
    borderBottomWidth: 1,
    borderBottomColor: '#F3E4EC',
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
    color: '#BE185D',
    marginBottom: 3,
  },
  pageTitle: {
    fontSize: 21,
    fontWeight: '900',
    color: '#1E293B',
  },
  pageSubtitle: {
    fontSize: 12,
    color: '#64748B',
    marginTop: 2,
  },
  browseAllPill: {
    backgroundColor: '#FFF0F6',
    borderWidth: 1,
    borderColor: '#FBCFE8',
    borderRadius: 999,
    paddingHorizontal: 12,
    paddingVertical: 7,
  },
  browseAllPillText: {
    fontSize: 12,
    fontWeight: '800',
    color: '#BE185D',
  },
  stateCard: {
    marginHorizontal: 16,
    marginTop: 20,
    backgroundColor: '#FFFFFF',
    borderRadius: 18,
    padding: 24,
    borderWidth: 1,
    borderColor: '#F3E4EC',
    alignItems: 'center',
    gap: 8,
  },
  stateEmoji: {
    fontSize: 36,
  },
  stateTitle: {
    fontSize: 17,
    fontWeight: '800',
    color: '#1E293B',
    textAlign: 'center',
  },
  stateText: {
    fontSize: 13,
    color: '#64748B',
    textAlign: 'center',
  },
  retryBtn: {
    marginTop: 6,
    backgroundColor: '#BE185D',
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
    borderColor: '#F3E4EC',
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
    backgroundColor: '#FFF7FA',
  },
  categoryImageFallback: {
    width: 62,
    height: 62,
    borderRadius: 14,
    backgroundColor: '#FFF0F6',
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
    color: '#1E293B',
  },
  categoryDesc: {
    fontSize: 12.5,
    color: '#64748B',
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
    color: '#9D174D',
    backgroundColor: '#FFF0F6',
    paddingHorizontal: 8,
    paddingVertical: 2,
    borderRadius: 6,
  },
  chevronText: {
    fontSize: 24,
    fontWeight: '700',
    color: '#BE185D',
    paddingLeft: 4,
  },
  subcategoriesWrap: {
    flexDirection: 'row',
    flexWrap: 'wrap',
    gap: 8,
    paddingTop: 4,
    borderTopWidth: 1,
    borderTopColor: '#F8ECF2',
  },
  subcategoryChip: {
    backgroundColor: '#FFFAFD',
    borderWidth: 1,
    borderColor: '#FBCFE8',
    borderRadius: 999,
    paddingHorizontal: 11,
    paddingVertical: 6,
  },
  subcategoryChipText: {
    fontSize: 12,
    fontWeight: '700',
    color: '#831843',
  },
});

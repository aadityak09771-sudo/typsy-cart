import { Ionicons } from '@expo/vector-icons';
import { useRouter } from 'expo-router';
import React, { useEffect, useState } from 'react';
import {
  ActivityIndicator,
  Image,
  Keyboard,
  Pressable,
  ScrollView,
  StyleSheet,
  Text,
  TextInput,
  View,
} from 'react-native';

import { useStore } from '@/context/store-context';
import { useResponsiveLayout } from '@/hooks/use-responsive-layout';
import {
  formatINR,
  optimizeThumbnailUrl,
  SearchResponse,
  SearchSuggestionsResponse,
} from '@/services/catalog';

const ROTATING_SEARCH_PLACEHOLDERS = [
  'Search groceries...',
  'Search fruits...',
  'Search beauty products...',
  'Search daily essentials...',
];

type StoreHeaderProps = {
  searchValue: string;
  onChangeSearch: (value: string) => void;
  onSubmitSearch?: () => void;
  searchPlaceholder?: string;
  suggestions?: SearchSuggestionsResponse | null;
  remoteSearch?: SearchResponse | null;
  suggestionsLoading?: boolean;
  suggestionsError?: string;
  onSelectCategory?: (categoryNameOrSlug: string) => void;
  onSelectProduct?: (productId: number) => void;
  onPressLogo?: () => void;
};

const RotatingSearchInput = React.memo(function RotatingSearchInput({
  searchValue,
  searchPlaceholder,
  onChangeSearch,
  onSubmitSearch,
}: {
  searchValue: string;
  searchPlaceholder?: string;
  onChangeSearch: (value: string) => void;
  onSubmitSearch?: () => void;
}) {
  const [placeholderIdx, setPlaceholderIdx] = useState(0);

  useEffect(() => {
    if (searchPlaceholder || searchValue.length > 0) {
      return;
    }
    const timer = setInterval(() => {
      setPlaceholderIdx(
        (prev) => (prev + 1) % ROTATING_SEARCH_PLACEHOLDERS.length
      );
    }, 2800);
    return () => clearInterval(timer);
  }, [searchPlaceholder, searchValue.length]);

  const activePlaceholder =
    searchPlaceholder ?? ROTATING_SEARCH_PLACEHOLDERS[placeholderIdx];

  return (
    <TextInput
      style={styles.searchInput}
      placeholder={activePlaceholder}
      placeholderTextColor="#64748B"
      value={searchValue}
      onChangeText={onChangeSearch}
      autoCorrect={false}
      returnKeyType="search"
      onSubmitEditing={() => {
        Keyboard.dismiss();
        onSubmitSearch?.();
      }}
    />
  );
});

/**
 * Clean Blinkit-inspired Navy & Orange mobile header:
 * Row 1: Original TipsyCart logo + "Tipsy Cart" + delivery location selector + notification icon.
 * Row 2: Search bar with rotating placeholders + live autocomplete dropdown.
 */
export const StoreHeader = React.memo(function StoreHeader({
  searchValue,
  onChangeSearch,
  onSubmitSearch,
  searchPlaceholder,
  suggestions,
  remoteSearch,
  suggestionsLoading = false,
  suggestionsError = '',
  onSelectCategory,
  onSelectProduct,
  onPressLogo,
}: StoreHeaderProps) {
  const router = useRouter();
  const layout = useResponsiveLayout();
  const [measuredHeaderWidth, setMeasuredHeaderWidth] = useState(0);
  const {
    unreadNotificationCount,
    wishlistCount,
    selectedLocation,
    openLocationPicker,
  } = useStore();

  const effectiveHeaderWidth =
    measuredHeaderWidth > 0
      ? measuredHeaderWidth
      : Math.max(
          220,
          Math.min(layout.width, layout.catalogMaxWidth) -
            layout.horizontalPadding * 2
        );
  const isStackedTopBar = effectiveHeaderWidth < 290;
  const isCompactHeader = effectiveHeaderWidth < 360;

  const trimmedQuery = searchValue.trim();
  const didYouMean =
    remoteSearch?.did_you_mean || suggestions?.did_you_mean || '';
  const hasSuggestions =
    trimmedQuery.length >= 2 &&
    (suggestionsLoading ||
      Boolean(suggestionsError) ||
      Boolean(didYouMean) ||
      Boolean(suggestions?.products?.length) ||
      Boolean(suggestions?.categories?.length) ||
      Boolean(suggestions?.colours?.length) ||
      Boolean(suggestions?.helpful_suggestions?.length));

  return (
    <View
      style={[
        styles.headerShell,
        {
          paddingHorizontal: layout.horizontalPadding,
          paddingTop: layout.isSmallPhone ? 6 : 8,
          paddingBottom: layout.isSmallPhone ? 8 : 10,
        },
      ]}
    >
      <View
        style={[
          styles.headerInner,
          layout.catalogMaxWidth < layout.width && {
            maxWidth: layout.catalogMaxWidth,
            alignSelf: 'center',
          },
        ]}
        onLayout={(e) => {
          const w = Math.floor(e.nativeEvent.layout.width);
          if (w > 0 && Math.abs(w - measuredHeaderWidth) >= 1) {
            setMeasuredHeaderWidth(w);
          }
        }}
      >
        <View
          style={[
            styles.topRow,
            isCompactHeader && { gap: 6 },
            isStackedTopBar && styles.topRowStacked,
          ]}
        >
          <Pressable
            style={styles.logoWrap}
            onPress={onPressLogo ?? (() => router.push('/(tabs)'))}
            hitSlop={6}
            accessibilityLabel="Tipsy Cart Home"
          >
            <Image
              source={require('@/assets/images/tipsycart-logo.png')}
              style={[
                styles.logoImg,
                isCompactHeader && { width: 26, height: 26 },
              ]}
              resizeMode="contain"
            />
            <Text
              style={[
                styles.brandText,
                isCompactHeader && { fontSize: 14 },
              ]}
              numberOfLines={1}
              maxFontSizeMultiplier={1.2}
            >
              <Text style={styles.brandNavy}>Tipsy </Text>
              <Text style={styles.brandOrange}>Cart</Text>
            </Text>
          </Pressable>

          {!isStackedTopBar ? (
            <Pressable
              style={[
                styles.locationPill,
                isCompactHeader && { paddingHorizontal: 8, paddingVertical: 4 },
                layout.isTablet && { maxWidth: 440 },
              ]}
              onPress={() => openLocationPicker({ returnToCheckout: false })}
              accessibilityLabel="Select delivery location"
            >
              <Ionicons name="location-sharp" size={14} color="#F97316" />
              <View style={styles.locTextWrap}>
                <Text style={styles.locSmall} numberOfLines={1} maxFontSizeMultiplier={1.15}>
                  Deliver to
                </Text>
                <Text
                  style={[
                    styles.locValue,
                    isCompactHeader && { fontSize: 11 },
                  ]}
                  numberOfLines={1}
                  maxFontSizeMultiplier={1.2}
                >
                  {selectedLocation?.display || 'Kanpur, UP'}
                  {typeof selectedLocation?.distance_km === 'number'
                    ? ` • ${selectedLocation.distance_km} km`
                    : ''}
                </Text>
              </View>
              <Ionicons name="chevron-down" size={13} color="#0F2544" />
            </Pressable>
          ) : null}

          <View style={[styles.actionsWrap, isCompactHeader && { gap: 6 }]}>
            <Pressable
              style={[
                styles.notifBtn,
                isCompactHeader && styles.notifBtnCompact,
                unreadNotificationCount > 0 && styles.notifBtnUnread,
              ]}
              onPress={() => router.push('/notifications')}
              hitSlop={6}
              accessibilityLabel="Notifications"
            >
              <Ionicons
                name={
                  unreadNotificationCount > 0
                    ? 'notifications'
                    : 'notifications-outline'
                }
                size={isCompactHeader ? 17 : 18}
                color="#0F2544"
              />
              {unreadNotificationCount > 0 ? (
                <View style={styles.badge}>
                  <Text style={styles.badgeText} maxFontSizeMultiplier={1.15}>
                    {unreadNotificationCount > 99 ? '99+' : unreadNotificationCount}
                  </Text>
                </View>
              ) : null}
            </Pressable>

            <Pressable
              style={[styles.notifBtn, isCompactHeader && styles.notifBtnCompact]}
              onPress={() => router.push('/wishlist')}
              hitSlop={6}
              accessibilityLabel="Wishlist"
            >
              <Ionicons
                name={wishlistCount > 0 ? 'heart' : 'heart-outline'}
                size={isCompactHeader ? 17 : 18}
                color={wishlistCount > 0 ? '#EF4444' : '#0F2544'}
              />
              {wishlistCount > 0 ? (
                <View style={[styles.badge, styles.wishlistBadge]}>
                  <Text style={styles.badgeText} maxFontSizeMultiplier={1.15}>
                    {wishlistCount > 99 ? '99+' : wishlistCount}
                  </Text>
                </View>
              ) : null}
            </Pressable>
          </View>
        </View>

        {isStackedTopBar ? (
          <Pressable
            style={[styles.locationPill, styles.locationPillStacked]}
            onPress={() => openLocationPicker({ returnToCheckout: false })}
            accessibilityLabel="Select delivery location"
          >
            <Ionicons name="location-sharp" size={14} color="#F97316" />
            <View style={styles.locTextWrap}>
              <Text style={styles.locSmall} numberOfLines={1} maxFontSizeMultiplier={1.15}>
                Deliver to
              </Text>
              <Text
                style={[styles.locValue, { fontSize: 11 }]}
                numberOfLines={1}
                maxFontSizeMultiplier={1.2}
              >
                {selectedLocation?.display || 'Kanpur, UP'}
                {typeof selectedLocation?.distance_km === 'number'
                  ? ` • ${selectedLocation.distance_km} km`
                  : ''}
              </Text>
            </View>
            <Ionicons name="chevron-down" size={13} color="#0F2544" />
          </Pressable>
        ) : null}

        <View
          style={[
            styles.searchBarRow,
            isCompactHeader && { height: 39, marginTop: 7 },
          ]}
        >
          <Ionicons name="search" size={17} color="#0F2544" style={styles.searchIcon} />
          <RotatingSearchInput
            searchValue={searchValue}
            searchPlaceholder={searchPlaceholder}
            onChangeSearch={onChangeSearch}
            onSubmitSearch={onSubmitSearch}
          />
          {searchValue.length > 0 ? (
            <Pressable
              style={styles.clearBtn}
              onPress={() => onChangeSearch('')}
              hitSlop={8}
              accessibilityLabel="Clear search"
            >
              <Ionicons name="close-circle" size={18} color="#94A3B8" />
            </Pressable>
          ) : null}
        </View>

        {hasSuggestions ? (
          <View
            style={[
              styles.dropdownBox,
              { maxHeight: Math.max(200, Math.round(layout.height * 0.45)) },
            ]}
          >
            <ScrollView
              nestedScrollEnabled
              keyboardShouldPersistTaps="handled"
              showsVerticalScrollIndicator={false}
            >
              {suggestionsLoading ? (
                <View style={styles.loadingRow}>
                  <ActivityIndicator size="small" color="#F97316" />
                  <Text style={styles.metaText}>Searching products...</Text>
                </View>
              ) : null}

              {suggestionsError ? (
                <Text style={styles.errorText}>{suggestionsError}</Text>
              ) : null}

              {didYouMean ? (
                <Pressable
                  style={styles.didYouMeanPill}
                  onPress={() => onChangeSearch(didYouMean)}
                >
                  <Ionicons name="sparkles-outline" size={14} color="#C2410C" />
                  <Text style={styles.didYouMeanText}>
                    Did you mean: <Text style={styles.bold}>{didYouMean}</Text>?
                  </Text>
                </Pressable>
              ) : null}

              {suggestions?.categories?.length ? (
                <ScrollView
                  horizontal
                  showsHorizontalScrollIndicator={false}
                  contentContainerStyle={styles.chipScroll}
                  style={{ marginTop: didYouMean ? 8 : 0 }}
                >
                  {suggestions.categories.map((cat, idx) => (
                    <Pressable
                      key={`${cat.name}-${idx}`}
                      style={styles.catChip}
                      onPress={() => {
                        Keyboard.dismiss();
                        if (onSelectCategory) {
                          onSelectCategory(cat.name);
                        } else {
                          router.push({
                            pathname: '/(tabs)',
                            params: { categoryName: cat.name },
                          });
                        }
                      }}
                    >
                      <Ionicons name="folder-outline" size={13} color="#0F2544" />
                      <Text style={styles.catChipText}>{cat.name}</Text>
                    </Pressable>
                  ))}
                </ScrollView>
              ) : null}

              {suggestions?.products?.length ? (
                <View style={[styles.productsList, { marginTop: 6 }]}>
                  {suggestions.products.slice(0, 5).map((item) => (
                    <Pressable
                      key={item.id}
                      style={styles.productRow}
                      onPress={() => {
                        Keyboard.dismiss();
                        if (onSelectProduct) {
                          onSelectProduct(item.id);
                        } else {
                          router.push({
                            pathname: '/product/[id]',
                            params: { id: String(item.id), q: trimmedQuery },
                          });
                        }
                      }}
                    >
                      {item.image_url ? (
                        <Image
                          source={{ uri: optimizeThumbnailUrl(item.image_url, 120) }}
                          style={styles.thumbImg}
                          resizeMode="contain"
                        />
                      ) : (
                        <View style={styles.thumbFallback}>
                          <Ionicons
                            name="bag-handle-outline"
                            size={16}
                            color="#64748B"
                          />
                        </View>
                      )}
                      <View style={styles.productInfo}>
                        <Text style={styles.productName} numberOfLines={1}>
                          {item.name}
                        </Text>
                        <Text style={styles.productMeta} numberOfLines={1}>
                          {[item.category, item.pack_size || item.brand]
                            .filter(Boolean)
                            .join(' • ')}
                        </Text>
                      </View>
                      <Text style={styles.productPrice}>
                        {formatINR(Number(item.price || 0))}
                      </Text>
                    </Pressable>
                  ))}
                </View>
              ) : null}

              {suggestions?.helpful_suggestions?.length ? (
                <ScrollView
                  horizontal
                  showsHorizontalScrollIndicator={false}
                  contentContainerStyle={styles.chipScroll}
                  style={{ marginTop: 6 }}
                >
                  {suggestions.helpful_suggestions.slice(0, 4).map((term) => (
                    <Pressable
                      key={term}
                      style={styles.helperChip}
                      onPress={() => onChangeSearch(term)}
                    >
                      <Text style={styles.helperChipText}>{term}</Text>
                    </Pressable>
                  ))}
                </ScrollView>
              ) : null}
            </ScrollView>
          </View>
        ) : null}
      </View>
    </View>
  );
});

const styles = StyleSheet.create({
  headerShell: {
    backgroundColor: '#FFFFFF',
    paddingHorizontal: 14,
    paddingTop: 8,
    paddingBottom: 10,
    borderBottomWidth: 1,
    borderBottomColor: '#E2E8F0',
    zIndex: 20,
  },
  headerInner: {
    width: '100%',
  },
  topRow: {
    flexDirection: 'row',
    alignItems: 'center',
    justifyContent: 'space-between',
    gap: 8,
  },
  topRowStacked: {
    gap: 6,
  },
  logoWrap: {
    flexDirection: 'row',
    alignItems: 'center',
    gap: 6,
    flexShrink: 0,
  },
  logoImg: {
    width: 30,
    height: 30,
    borderRadius: 8,
  },
  brandText: {
    fontSize: 16,
    fontWeight: '900',
    letterSpacing: -0.3,
  },
  brandNavy: {
    color: '#0F2544',
  },
  brandOrange: {
    color: '#F97316',
  },
  locationPill: {
    flex: 1,
    minHeight: 36,
    flexDirection: 'row',
    alignItems: 'center',
    gap: 5,
    backgroundColor: '#F8FAFC',
    borderWidth: 1,
    borderColor: '#E2E8F0',
    borderRadius: 999,
    paddingHorizontal: 10,
    paddingVertical: 4,
    minWidth: 0,
  },
  locationPillStacked: {
    flex: 0,
    width: '100%',
    marginTop: 7,
    paddingHorizontal: 10,
    paddingVertical: 4,
  },
  locTextWrap: {
    flex: 1,
    minWidth: 0,
  },
  locSmall: {
    fontSize: 9,
    fontWeight: '700',
    color: '#64748B',
    textTransform: 'uppercase',
    letterSpacing: 0.4,
    lineHeight: 11,
  },
  locValue: {
    fontSize: 11.5,
    fontWeight: '800',
    color: '#0F2544',
    lineHeight: 14,
  },
  actionsWrap: {
    flexDirection: 'row',
    alignItems: 'center',
    gap: 8,
    paddingTop: 2,
    paddingRight: 3,
    flexShrink: 0,
  },
  notifBtn: {
    width: 34,
    height: 34,
    borderRadius: 17,
    backgroundColor: '#F1F5F9',
    borderWidth: 1,
    borderColor: '#E2E8F0',
    alignItems: 'center',
    justifyContent: 'center',
    flexShrink: 0,
  },
  notifBtnCompact: {
    width: 32,
    height: 32,
    borderRadius: 16,
  },
  notifBtnUnread: {
    backgroundColor: '#FFF7ED',
    borderColor: '#FED7AA',
  },
  wishlistBadge: {
    backgroundColor: '#0F2544',
  },
  badge: {
    position: 'absolute',
    top: -3,
    right: -3,
    minWidth: 17,
    height: 17,
    borderRadius: 999,
    backgroundColor: '#F97316',
    paddingHorizontal: 4,
    alignItems: 'center',
    justifyContent: 'center',
    borderWidth: 1.5,
    borderColor: '#FFFFFF',
  },
  badgeText: {
    color: '#FFFFFF',
    fontSize: 9,
    fontWeight: '900',
  },
  searchBarRow: {
    marginTop: 9,
    flexDirection: 'row',
    alignItems: 'center',
    backgroundColor: '#F1F5F9',
    borderWidth: 1,
    borderColor: '#E2E8F0',
    borderRadius: 14,
    paddingHorizontal: 12,
    height: 42,
  },
  searchIcon: {
    marginRight: 8,
  },
  searchInput: {
    flex: 1,
    fontSize: 13.5,
    color: '#0F172A',
    fontWeight: '500',
    paddingVertical: 0,
  },
  clearBtn: {
    paddingLeft: 6,
  },
  dropdownBox: {
    marginTop: 8,
    backgroundColor: '#FFFFFF',
    borderRadius: 14,
    borderWidth: 1,
    borderColor: '#E2E8F0',
    padding: 10,
    gap: 8,
    shadowColor: '#0F2544',
    shadowOpacity: 0.08,
    shadowRadius: 10,
    shadowOffset: { width: 0, height: 4 },
    elevation: 4,
  },
  loadingRow: {
    flexDirection: 'row',
    alignItems: 'center',
    gap: 8,
  },
  metaText: {
    fontSize: 12,
    color: '#475569',
    fontWeight: '600',
  },
  errorText: {
    fontSize: 12,
    color: '#DC2626',
    fontWeight: '600',
  },
  didYouMeanPill: {
    flexDirection: 'row',
    alignItems: 'center',
    gap: 6,
    backgroundColor: '#FFF7ED',
    borderWidth: 1,
    borderColor: '#FED7AA',
    borderRadius: 10,
    paddingHorizontal: 10,
    paddingVertical: 6,
  },
  didYouMeanText: {
    fontSize: 12,
    color: '#9A3412',
  },
  bold: {
    fontWeight: '800',
  },
  chipScroll: {
    gap: 8,
  },
  catChip: {
    flexDirection: 'row',
    alignItems: 'center',
    gap: 5,
    backgroundColor: '#EFF6FF',
    borderWidth: 1,
    borderColor: '#BFDBFE',
    borderRadius: 999,
    paddingHorizontal: 10,
    paddingVertical: 5,
  },
  catChipText: {
    fontSize: 11.5,
    fontWeight: '700',
    color: '#0F2544',
  },
  productsList: {
    gap: 6,
  },
  productRow: {
    flexDirection: 'row',
    alignItems: 'center',
    gap: 10,
    paddingVertical: 5,
    borderBottomWidth: 1,
    borderBottomColor: '#F1F5F9',
  },
  thumbImg: {
    width: 36,
    height: 36,
    borderRadius: 8,
    backgroundColor: '#F8FAFC',
  },
  thumbFallback: {
    width: 36,
    height: 36,
    borderRadius: 8,
    backgroundColor: '#F1F5F9',
    alignItems: 'center',
    justifyContent: 'center',
  },
  productInfo: {
    flex: 1,
    minWidth: 0,
  },
  productName: {
    fontSize: 12.5,
    fontWeight: '700',
    color: '#0F172A',
  },
  productMeta: {
    fontSize: 11,
    color: '#64748B',
    marginTop: 1,
  },
  productPrice: {
    fontSize: 12.5,
    fontWeight: '800',
    color: '#0F2544',
  },
  helperChip: {
    backgroundColor: '#F8FAFC',
    borderWidth: 1,
    borderColor: '#E2E8F0',
    borderRadius: 999,
    paddingHorizontal: 10,
    paddingVertical: 5,
  },
  helperChipText: {
    fontSize: 11.5,
    fontWeight: '600',
    color: '#475569',
  },
});

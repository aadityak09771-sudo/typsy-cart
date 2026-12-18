import React, { useState } from 'react';
import {
  ActivityIndicator,
  Image,
  Modal,
  Pressable,
  ScrollView,
  StyleSheet,
  Text,
  TextInput,
  View,
} from 'react-native';
import { useSafeAreaInsets } from 'react-native-safe-area-context';
import { usePathname, useRouter } from 'expo-router';

import { useStore } from '@/context/store-context';
import {
  resolveMediaUrl,
  SearchResponse,
  SearchSuggestionsResponse,
} from '@/services/catalog';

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

/**
 * Website-matched TipsyCart mobile header:
 * Row 1: Hamburger + small Logo + "Tipsy Cart" + compact "Deliver to" Kanpur pill + Bell / Wishlist icons.
 * Row 2: Rounded 38px search bar (#F8FAFC / #E2E8F0) + live autocomplete dropdown.
 */
export function StoreHeader({
  searchValue,
  onChangeSearch,
  onSubmitSearch,
  searchPlaceholder = 'Search groceries, daily essentials, cosmetics...',
  suggestions,
  remoteSearch,
  suggestionsLoading = false,
  suggestionsError = '',
  onSelectCategory,
  onSelectProduct,
  onPressLogo,
}: StoreHeaderProps) {
  const router = useRouter();
  const pathname = usePathname();
  const insets = useSafeAreaInsets();
  const [drawerVisible, setDrawerVisible] = useState(false);

  const {
    cartCount,
    wishlistCount,
    unreadNotificationCount,
    selectedLocation,
    addressesAuthRequired,
    notificationsAuthRequired,
    openLocationPicker,
  } = useStore();

  const isGuest = addressesAuthRequired && notificationsAuthRequired;

  const trimmedQuery = searchValue.trim();
  const didYouMean = remoteSearch?.did_you_mean || suggestions?.did_you_mean || '';
  const hasSuggestions =
    trimmedQuery.length >= 2 &&
    (suggestionsLoading ||
      Boolean(suggestionsError) ||
      Boolean(didYouMean) ||
      Boolean(suggestions?.products?.length) ||
      Boolean(suggestions?.categories?.length) ||
      Boolean(suggestions?.colours?.length) ||
      Boolean(suggestions?.helpful_suggestions?.length));

  function navigateFromDrawer(path: string) {
    setDrawerVisible(false);
    router.push(path as never);
  }

  return (
    <View style={styles.headerShell}>
      <View style={styles.topRow}>
        <Pressable
          style={styles.menuBtn}
          onPress={() => setDrawerVisible(true)}
          hitSlop={6}
          accessibilityLabel="Open navigation menu"
        >
          <View style={styles.menuBar} />
          <View style={styles.menuBar} />
          <View style={styles.menuBar} />
        </Pressable>

        <Pressable
          style={styles.logoWrap}
          onPress={onPressLogo ?? (() => router.push('/(tabs)'))}
          hitSlop={6}
        >
          <Image
            source={require('@/assets/images/tipsycart-logo.png')}
            style={styles.logoImg}
            resizeMode="contain"
          />
          <Text style={styles.brandText}>
            <Text style={styles.brandTipsy}>Tipsy </Text>
            <Text style={styles.brandCart}>Cart</Text>
          </Text>
        </Pressable>

        <Pressable
          style={styles.locationPill}
          onPress={() => openLocationPicker({ returnToCheckout: false })}
        >
          <Text style={styles.locPin}>📍</Text>
          <View style={styles.locTextWrap}>
            <Text style={styles.locSmall}>Deliver to</Text>
            <Text style={styles.locValue} numberOfLines={1}>
              {selectedLocation?.display || 'Kanpur, UP'}
              {typeof selectedLocation?.distance_km === 'number'
                ? ` • ${selectedLocation.distance_km}km`
                : ''}
            </Text>
          </View>
          <Text style={styles.locChevron}>⌄</Text>
        </Pressable>

        <View style={styles.actionsWrap}>
          <Pressable
            style={[
              styles.iconBtn,
              unreadNotificationCount > 0 && styles.iconBtnUnread,
            ]}
            onPress={() => router.push('/notifications')}
            hitSlop={6}
            accessibilityLabel="Notifications"
          >
            <Text style={styles.iconEmoji}>🔔</Text>
            {unreadNotificationCount > 0 ? (
              <View style={styles.badge}>
                <Text style={styles.badgeText}>
                  {unreadNotificationCount > 99 ? '99+' : unreadNotificationCount}
                </Text>
              </View>
            ) : null}
          </Pressable>

          <Pressable
            style={styles.iconBtn}
            onPress={() => router.push('/wishlist')}
            hitSlop={6}
            accessibilityLabel="Wishlist"
          >
            <Text style={[styles.iconEmoji, styles.heartIcon]}>
              {wishlistCount > 0 ? '♥' : '♡'}
            </Text>
            {wishlistCount > 0 ? (
              <View style={[styles.badge, styles.wishlistBadge]}>
                <Text style={styles.badgeText}>
                  {wishlistCount > 99 ? '99+' : wishlistCount}
                </Text>
              </View>
            ) : null}
          </Pressable>
        </View>
      </View>

      <View style={styles.searchBarRow}>
        <Text style={styles.searchIcon}>🔍</Text>
        <TextInput
          style={styles.searchInput}
          placeholder={searchPlaceholder}
          placeholderTextColor="#94A3B8"
          value={searchValue}
          onChangeText={onChangeSearch}
          autoCorrect={false}
          returnKeyType="search"
          onSubmitEditing={onSubmitSearch}
        />
        {searchValue.length > 0 ? (
          <Pressable
            style={styles.clearBtn}
            onPress={() => onChangeSearch('')}
            hitSlop={8}
            accessibilityLabel="Clear search"
          >
            <Text style={styles.clearBtnText}>✕</Text>
          </Pressable>
        ) : null}
      </View>

      {hasSuggestions ? (
        <View style={styles.dropdownBox}>
          {suggestionsLoading ? (
            <View style={styles.loadingRow}>
              <ActivityIndicator size="small" color="#BE185D" />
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
            >
              {suggestions.categories.map((cat, idx) => (
                <Pressable
                  key={`${cat.name}-${idx}`}
                  style={styles.catChip}
                  onPress={() => {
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
                  <Text style={styles.catChipText}>📂 {cat.name}</Text>
                </Pressable>
              ))}
            </ScrollView>
          ) : null}

          {suggestions?.products?.length ? (
            <View style={styles.productsList}>
              {suggestions.products.slice(0, 5).map((item) => (
                <Pressable
                  key={item.id}
                  style={styles.productRow}
                  onPress={() => {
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
                      source={{ uri: resolveMediaUrl(item.image_url) }}
                      style={styles.thumbImg}
                      resizeMode="contain"
                    />
                  ) : (
                    <View style={styles.thumbFallback}>
                      <Text>🛍️</Text>
                    </View>
                  )}
                  <View style={styles.productInfo}>
                    <Text style={styles.productName} numberOfLines={1}>
                      {item.name}
                    </Text>
                    <Text style={styles.productMeta} numberOfLines={1}>
                      {[item.brand, item.category, item.pack_size]
                        .filter(Boolean)
                        .join(' • ')}
                    </Text>
                  </View>
                  <Text style={styles.productPrice}>₹{item.price}</Text>
                </Pressable>
              ))}
            </View>
          ) : null}

          {suggestions?.colours?.length ? (
            <ScrollView
              horizontal
              showsHorizontalScrollIndicator={false}
              contentContainerStyle={styles.chipScroll}
            >
              {suggestions.colours.slice(0, 6).map((col) => (
                <Pressable
                  key={col.id}
                  style={styles.catChip}
                  onPress={() => {
                    if (onSelectProduct) {
                      onSelectProduct(col.product_id);
                    } else {
                      router.push({
                        pathname: '/product/[id]',
                        params: { id: String(col.product_id), q: trimmedQuery },
                      });
                    }
                  }}
                >
                  <View
                    style={[
                      styles.swatchDot,
                      { backgroundColor: col.color_code || '#BE185D' },
                    ]}
                  />
                  <Text style={styles.catChipText}>
                    {col.product_name} ({col.name})
                  </Text>
                </Pressable>
              ))}
            </ScrollView>
          ) : null}

          {suggestions?.helpful_suggestions?.length ? (
            <ScrollView
              horizontal
              showsHorizontalScrollIndicator={false}
              contentContainerStyle={styles.chipScroll}
            >
              {suggestions.helpful_suggestions.map((term) => (
                <Pressable
                  key={term}
                  style={styles.tryChip}
                  onPress={() => onChangeSearch(term)}
                >
                  <Text style={styles.tryChipText}>Try: {term}</Text>
                </Pressable>
              ))}
            </ScrollView>
          ) : null}

          {onSubmitSearch ? (
            <Pressable style={styles.viewAllFooter} onPress={onSubmitSearch}>
              <Text style={styles.viewAllText}>
                View all results for &ldquo;{trimmedQuery}&rdquo; →
              </Text>
            </Pressable>
          ) : null}
        </View>
      ) : null}

      <Modal
        visible={drawerVisible}
        transparent
        animationType="fade"
        onRequestClose={() => setDrawerVisible(false)}
      >
        <View style={styles.drawerBackdrop}>
          <View
            style={[
              styles.drawerPanel,
              {
                paddingTop: Math.max(insets.top, 10),
                paddingBottom: Math.max(insets.bottom, 16),
              },
            ]}
          >
            <View style={styles.drawerHead}>
              <View style={styles.drawerLogoWrap}>
                <Image
                  source={require('@/assets/images/tipsycart-logo.png')}
                  style={styles.drawerLogoImg}
                  resizeMode="contain"
                />
                <Text style={styles.drawerBrandText}>
                  <Text style={styles.brandTipsy}>Tipsy </Text>
                  <Text style={styles.brandCart}>Cart</Text>
                </Text>
              </View>
              <Pressable
                style={styles.drawerCloseBtn}
                onPress={() => setDrawerVisible(false)}
                accessibilityLabel="Close menu"
              >
                <Text style={styles.drawerCloseText}>×</Text>
              </Pressable>
            </View>

            <View style={styles.drawerLocSection}>
              <Pressable
                style={styles.drawerLocBtn}
                onPress={() => {
                  setDrawerVisible(false);
                  openLocationPicker({ returnToCheckout: false });
                }}
              >
                <Text style={styles.locPin}>📍</Text>
                <Text style={styles.drawerLocLabel} numberOfLines={1}>
                  Deliver to:{' '}
                  <Text style={styles.drawerLocBold}>
                    {selectedLocation?.display || 'Kanpur, UP'}
                  </Text>
                </Text>
                <Text style={styles.drawerLocChange}>Change</Text>
              </Pressable>
            </View>

            <ScrollView
              style={styles.drawerNav}
              showsVerticalScrollIndicator={false}
            >
              {[
                { label: '🏠  Home', path: '/(tabs)', active: pathname === '/' || pathname === '/(tabs)' },
                { label: '📂  All Categories', path: '/(tabs)/explore', active: pathname.includes('explore') },
                { label: '⚡  Deals & Offers', path: '/(tabs)/deals', active: pathname.includes('deals') },
                { label: `🛒  My Cart${cartCount > 0 ? ` (${cartCount})` : ''}`, path: '/(tabs)/cart', active: pathname.includes('cart') },
                { label: '❤️  My Wishlist', path: '/wishlist', active: pathname.includes('wishlist') },
                { label: '📦  My Orders', path: '/orders', active: pathname.includes('orders') },
                { label: '🔍  Track Order', path: '/track-order', active: pathname.includes('track-order') },
                { label: '👤  My Account', path: '/(tabs)/profile', active: pathname.includes('profile') },
                { label: 'ℹ️  About Us', path: '/about', active: pathname.includes('about') },
                { label: '📞  Contact Us', path: '/contact', active: pathname.includes('contact') },
                { label: '❓  Help & FAQs', path: '/faqs', active: pathname.includes('faqs') },
              ].map((navItem) => (
                <Pressable
                  key={navItem.label}
                  style={[
                    styles.drawerLink,
                    navItem.active && styles.drawerLinkActive,
                  ]}
                  onPress={() => navigateFromDrawer(navItem.path)}
                >
                  <Text
                    style={[
                      styles.drawerLinkText,
                      navItem.active && styles.drawerLinkTextActive,
                    ]}
                  >
                    {navItem.label}
                  </Text>
                </Pressable>
              ))}
            </ScrollView>

            <View style={styles.drawerFoot}>
              {isGuest ? (
                <>
                  <Pressable
                    style={styles.drawerLoginBtn}
                    onPress={() => navigateFromDrawer('/login')}
                  >
                    <Text style={styles.drawerLoginText}>Login</Text>
                  </Pressable>
                  <Pressable
                    style={styles.drawerRegisterBtn}
                    onPress={() => navigateFromDrawer('/register')}
                  >
                    <Text style={styles.drawerRegisterText}>Register</Text>
                  </Pressable>
                </>
              ) : (
                <Pressable
                  style={styles.drawerLoginBtn}
                  onPress={() => navigateFromDrawer('/(tabs)/profile')}
                >
                  <Text style={styles.drawerLoginText}>View My Account</Text>
                </Pressable>
              )}
            </View>
          </View>
          <Pressable
            style={styles.drawerBackdropDismiss}
            onPress={() => setDrawerVisible(false)}
          />
        </View>
      </Modal>
    </View>
  );
}

const styles = StyleSheet.create({
  headerShell: {
    backgroundColor: '#FFFFFF',
    borderBottomWidth: 1,
    borderBottomColor: '#F5E8EE',
    paddingHorizontal: 10,
    paddingTop: 7,
    paddingBottom: 9,
    gap: 7,
    shadowColor: '#0F172A',
    shadowOpacity: 0.05,
    shadowRadius: 8,
    elevation: 3,
    zIndex: 20,
  },
  topRow: {
    flexDirection: 'row',
    alignItems: 'center',
    justifyContent: 'space-between',
    gap: 5,
  },
  menuBtn: {
    width: 28,
    height: 30,
    alignItems: 'center',
    justifyContent: 'center',
    gap: 4,
    flexShrink: 0,
  },
  menuBar: {
    width: 17,
    height: 2,
    borderRadius: 2,
    backgroundColor: '#0F172A',
  },
  logoWrap: {
    flexDirection: 'row',
    alignItems: 'center',
    gap: 2,
    flexShrink: 0,
  },
  logoImg: {
    width: 24,
    height: 24,
  },
  brandText: {
    fontSize: 13.5,
    fontWeight: '900',
    letterSpacing: -0.3,
  },
  brandTipsy: {
    color: '#1E3A8A',
  },
  brandCart: {
    color: '#F59E0B',
  },
  locationPill: {
    flex: 1,
    minWidth: 0,
    flexDirection: 'row',
    alignItems: 'center',
    backgroundColor: '#F8FAFC',
    borderWidth: 1,
    borderColor: '#E2E8F0',
    borderRadius: 999,
    paddingHorizontal: 7,
    paddingVertical: 3.5,
    gap: 4,
  },
  locPin: {
    fontSize: 12,
  },
  locTextWrap: {
    flex: 1,
    minWidth: 0,
  },
  locSmall: {
    fontSize: 8.5,
    fontWeight: '700',
    color: '#64748B',
    lineHeight: 10,
  },
  locValue: {
    fontSize: 10.5,
    fontWeight: '700',
    color: '#0F172A',
    lineHeight: 12.5,
  },
  locChevron: {
    fontSize: 10.5,
    fontWeight: '800',
    color: '#64748B',
  },
  actionsWrap: {
    flexDirection: 'row',
    alignItems: 'center',
    gap: 2,
    flexShrink: 0,
  },
  iconBtn: {
    width: 32,
    height: 32,
    borderRadius: 16,
    alignItems: 'center',
    justifyContent: 'center',
    position: 'relative',
  },
  iconBtnUnread: {
    backgroundColor: '#FFF7ED',
    borderWidth: 1,
    borderColor: '#F97316',
  },
  iconEmoji: {
    fontSize: 17,
  },
  heartIcon: {
    fontSize: 19,
    color: '#0F172A',
  },
  badge: {
    position: 'absolute',
    top: 0,
    right: 0,
    minWidth: 15,
    height: 15,
    borderRadius: 8,
    backgroundColor: '#E11D48',
    alignItems: 'center',
    justifyContent: 'center',
    paddingHorizontal: 3,
    borderWidth: 1.5,
    borderColor: '#FFFFFF',
  },
  wishlistBadge: {
    backgroundColor: '#BE185D',
  },
  badgeText: {
    color: '#FFFFFF',
    fontSize: 9,
    fontWeight: '900',
  },
  searchBarRow: {
    flexDirection: 'row',
    alignItems: 'center',
    backgroundColor: '#F8FAFC',
    borderWidth: 1,
    borderColor: '#E2E8F0',
    borderRadius: 999,
    paddingHorizontal: 12,
    minHeight: 38,
    height: 38,
    gap: 6,
  },
  searchIcon: {
    fontSize: 14,
  },
  searchInput: {
    flex: 1,
    fontSize: 13,
    color: '#0F172A',
    paddingVertical: 0,
    fontWeight: '500',
  },
  clearBtn: {
    padding: 4,
  },
  clearBtnText: {
    fontSize: 13,
    fontWeight: '800',
    color: '#64748B',
  },
  drawerBackdrop: {
    flex: 1,
    flexDirection: 'row',
    backgroundColor: 'rgba(15, 23, 42, 0.5)',
  },
  drawerBackdropDismiss: {
    flex: 1,
  },
  drawerPanel: {
    width: '82%',
    maxWidth: 310,
    backgroundColor: '#FFFFFF',
    height: '100%',
    shadowColor: '#0F172A',
    shadowOpacity: 0.18,
    shadowRadius: 16,
    elevation: 14,
  },
  drawerHead: {
    flexDirection: 'row',
    alignItems: 'center',
    justifyContent: 'space-between',
    paddingHorizontal: 16,
    paddingVertical: 12,
    borderBottomWidth: 1,
    borderBottomColor: '#F1F5F9',
  },
  drawerLogoWrap: {
    flexDirection: 'row',
    alignItems: 'center',
    gap: 6,
  },
  drawerLogoImg: {
    width: 30,
    height: 30,
  },
  drawerBrandText: {
    fontSize: 18,
    fontWeight: '900',
  },
  drawerCloseBtn: {
    width: 34,
    height: 34,
    borderRadius: 17,
    borderWidth: 1,
    borderColor: '#E2E8F0',
    backgroundColor: '#F8FAFC',
    alignItems: 'center',
    justifyContent: 'center',
  },
  drawerCloseText: {
    fontSize: 20,
    lineHeight: 22,
    color: '#0F172A',
    fontWeight: '700',
  },
  drawerLocSection: {
    paddingHorizontal: 14,
    paddingVertical: 10,
    borderBottomWidth: 1,
    borderBottomColor: '#F1F5F9',
  },
  drawerLocBtn: {
    flexDirection: 'row',
    alignItems: 'center',
    gap: 7,
    paddingHorizontal: 11,
    paddingVertical: 9,
    borderRadius: 12,
    borderWidth: 1,
    borderColor: '#E2E8F0',
    backgroundColor: '#F8FAFC',
  },
  drawerLocLabel: {
    flex: 1,
    fontSize: 12.5,
    color: '#0F172A',
  },
  drawerLocBold: {
    fontWeight: '800',
  },
  drawerLocChange: {
    fontSize: 12,
    fontWeight: '800',
    color: '#E11D48',
  },
  drawerNav: {
    flex: 1,
    paddingHorizontal: 12,
    paddingTop: 8,
  },
  drawerLink: {
    paddingHorizontal: 12,
    paddingVertical: 11,
    borderRadius: 12,
    marginBottom: 3,
  },
  drawerLinkActive: {
    backgroundColor: '#FFF0F6',
  },
  drawerLinkText: {
    fontSize: 14,
    fontWeight: '700',
    color: '#1E293B',
  },
  drawerLinkTextActive: {
    color: '#E11D48',
    fontWeight: '800',
  },
  drawerFoot: {
    flexDirection: 'row',
    gap: 10,
    paddingHorizontal: 16,
    paddingTop: 12,
    borderTopWidth: 1,
    borderTopColor: '#F1F5F9',
  },
  drawerLoginBtn: {
    flex: 1,
    backgroundColor: '#E11D48',
    borderRadius: 12,
    paddingVertical: 10,
    alignItems: 'center',
  },
  drawerLoginText: {
    color: '#FFFFFF',
    fontSize: 13.5,
    fontWeight: '800',
  },
  drawerRegisterBtn: {
    flex: 1,
    backgroundColor: '#F8FAFC',
    borderWidth: 1,
    borderColor: '#CBD5E1',
    borderRadius: 12,
    paddingVertical: 10,
    alignItems: 'center',
  },
  drawerRegisterText: {
    color: '#0F172A',
    fontSize: 13.5,
    fontWeight: '800',
  },
  dropdownBox: {
    backgroundColor: '#FFFFFF',
    borderWidth: 1,
    borderColor: '#F1DCE6',
    borderRadius: 14,
    padding: 10,
    gap: 8,
  },
  loadingRow: {
    flexDirection: 'row',
    alignItems: 'center',
    gap: 8,
  },
  metaText: {
    fontSize: 12,
    color: '#64748B',
    fontWeight: '600',
  },
  errorText: {
    fontSize: 12,
    color: '#DC2626',
    fontWeight: '600',
  },
  didYouMeanPill: {
    backgroundColor: '#FFFBEB',
    borderWidth: 1,
    borderColor: '#FDE68A',
    borderRadius: 9,
    paddingHorizontal: 10,
    paddingVertical: 6,
  },
  didYouMeanText: {
    fontSize: 12,
    color: '#92400E',
  },
  bold: {
    fontWeight: '900',
  },
  chipScroll: {
    gap: 7,
  },
  catChip: {
    flexDirection: 'row',
    alignItems: 'center',
    gap: 5,
    backgroundColor: '#FFF0F6',
    borderWidth: 1,
    borderColor: '#FBCFE8',
    borderRadius: 999,
    paddingHorizontal: 10,
    paddingVertical: 5,
  },
  catChipText: {
    fontSize: 11.5,
    fontWeight: '700',
    color: '#9D174D',
  },
  swatchDot: {
    width: 10,
    height: 10,
    borderRadius: 5,
    borderWidth: 1,
    borderColor: 'rgba(0,0,0,0.2)',
  },
  tryChip: {
    backgroundColor: '#F8FAFC',
    borderWidth: 1,
    borderColor: '#E2E8F0',
    borderRadius: 999,
    paddingHorizontal: 10,
    paddingVertical: 5,
  },
  tryChipText: {
    fontSize: 11.5,
    fontWeight: '700',
    color: '#475569',
  },
  productsList: {
    gap: 4,
  },
  productRow: {
    flexDirection: 'row',
    alignItems: 'center',
    gap: 9,
    paddingVertical: 6,
    borderBottomWidth: 1,
    borderBottomColor: '#F8FAFC',
  },
  thumbImg: {
    width: 38,
    height: 38,
    borderRadius: 8,
    backgroundColor: '#FAFBFD',
    borderWidth: 1,
    borderColor: '#F1F5F9',
  },
  thumbFallback: {
    width: 38,
    height: 38,
    borderRadius: 8,
    backgroundColor: '#FFF0F6',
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
    fontSize: 10.5,
    color: '#64748B',
    marginTop: 1,
  },
  productPrice: {
    fontSize: 13,
    fontWeight: '900',
    color: '#BE185D',
  },
  viewAllFooter: {
    paddingTop: 4,
    alignItems: 'center',
  },
  viewAllText: {
    fontSize: 12,
    fontWeight: '800',
    color: '#BE185D',
  },
});

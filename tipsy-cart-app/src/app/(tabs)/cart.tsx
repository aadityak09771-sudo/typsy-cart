import React, { useCallback, useState } from 'react';
import {
  ActivityIndicator,
  BackHandler,
  FlatList,
  Image,
  KeyboardAvoidingView,
  Platform,
  Pressable,
  StatusBar,
  StyleSheet,
  Text,
  TextInput,
  View,
} from 'react-native';
import { useSafeAreaInsets } from 'react-native-safe-area-context';
import { useFocusEffect, useRouter } from 'expo-router';

import { StoreHeader } from '@/components/store-header';
import { useStore } from '@/context/store-context';
import { useResponsiveLayout } from '@/hooks/use-responsive-layout';
import { resolveMediaUrl } from '@/services/catalog';

function formatPrice(value: number) {
  return `₹${Number(value).toFixed(2)}`;
}

export default function CartTabScreen() {
  const insets = useSafeAreaInsets();
  const layout = useResponsiveLayout();
  const router = useRouter();
  const {
    homepage,
    cart,
    cartLoaded,
    cartLoading,
    cartError,
    cartCount,
    cartSubtotal,
    appliedCoupon,
    couponDiscountAmount,
    cartFinalTotal,
    couponApplying,
    couponError,
    applyCoupon,
    removeCoupon,
    refreshCart,
    changeQuantity,
    removeFromCart,
    clearCart,
    openCheckout,
    showToast,
  } = useStore();

  const [searchQuery, setSearchQuery] = useState('');

  useFocusEffect(
    useCallback(() => {
      const sub = BackHandler.addEventListener('hardwareBackPress', () => {
        router.replace('/(tabs)');
        return true;
      });
      return () => sub.remove();
    }, [router])
  );
  const [couponInput, setCouponInput] = useState('');

  async function handleApplyCoupon() {
    const code = couponInput.trim();
    if (!code) {
      showToast('Coupon Code', 'Please enter a valid coupon code.', 'info');
      return;
    }
    try {
      await applyCoupon(code);
    } catch {
      // couponError state renders below input
    }
  }

  function handleProceedToCheckout() {
    if (!cartLoaded || cart.length === 0) {
      showToast('Empty Cart', 'Please add products before proceeding to checkout.', 'info');
      return;
    }
    openCheckout();
  }

  return (
    <View style={[styles.safeArea, { paddingTop: insets.top }]}>
      <StatusBar barStyle="dark-content" />

      <StoreHeader
        searchValue={searchQuery}
        onChangeSearch={setSearchQuery}
        onSubmitSearch={() => {
          const q = searchQuery.trim();
          if (q) {
            router.push({ pathname: '/(tabs)', params: { q } });
          }
        }}
        onPressLogo={() => router.push('/(tabs)')}
      />

      <View style={styles.titleBarShell}>
        <View
          style={[
            styles.titleBar,
            {
              paddingHorizontal: layout.horizontalPadding,
              maxWidth: layout.readingMaxWidth,
            },
          ]}
        >
          <View style={styles.titleLeft}>
            <Text style={styles.titleText}>🛒 My Cart ({cartCount})</Text>
            {cartLoading ? <ActivityIndicator size="small" color="#0F2544" /> : null}
          </View>
          {cart.length > 0 ? (
            <Pressable onPress={() => clearCart()} hitSlop={8}>
              <Text style={styles.clearLink}>Clear All</Text>
            </Pressable>
          ) : null}
        </View>
      </View>

      {cartError ? (
        <View
          style={[
            styles.errorBanner,
            {
              maxWidth: layout.readingMaxWidth,
              width: '100%',
              alignSelf: 'center',
            },
          ]}
        >
          <Text style={styles.errorText}>{cartError}</Text>
          <Pressable onPress={() => void refreshCart()} disabled={cartLoading}>
            <Text style={styles.retryLink}>{cartLoading ? 'Syncing...' : 'Retry'}</Text>
          </Pressable>
        </View>
      ) : null}

      {!cartLoaded || (cartLoading && cart.length === 0) ? (
        <View style={styles.centerBox}>
          <ActivityIndicator size="large" color="#0F2544" />
          <Text style={styles.emptySub}>Loading your cart...</Text>
        </View>
      ) : cart.length === 0 ? (
        <View style={styles.centerBox}>
          <Text style={styles.emptyEmoji}>🛒</Text>
          <Text style={styles.emptyTitle}>
            {cartError ? 'Could not load cart' : 'Your cart is empty'}
          </Text>
          <Text style={styles.emptySub}>
            {cartError || 'Add products to start your Kanpur same-day delivery order.'}
          </Text>
          <Pressable
            style={styles.primaryBtn}
            onPress={() => router.push('/(tabs)')}
          >
            <Text style={styles.primaryBtnText}>Continue Shopping →</Text>
          </Pressable>
        </View>
      ) : (
        <KeyboardAvoidingView
          style={{ flex: 1 }}
          behavior={Platform.OS === 'ios' ? 'padding' : 'height'}
        >
        <FlatList
          data={cart}
          keyExtractor={(item) => item.key}
          keyboardShouldPersistTaps="handled"
          contentContainerStyle={[
            styles.listContent,
            {
              paddingHorizontal: layout.horizontalPadding,
              maxWidth: layout.readingMaxWidth,
              width: '100%',
              alignSelf: 'center',
            },
          ]}
          showsVerticalScrollIndicator={false}
          renderItem={({ item }) => {
            const imgUri = resolveMediaUrl(item.image_url);
            return (
              <View style={styles.cartCard}>
                <Pressable
                  style={styles.itemRow}
                  onPress={() =>
                    router.push({
                      pathname: '/product/[id]',
                      params: { id: String(item.id) },
                    })
                  }
                >
                  {imgUri ? (
                    <Image
                      source={{ uri: imgUri }}
                      style={styles.itemImg}
                      resizeMode="contain"
                    />
                  ) : (
                    <View style={styles.itemImgFallback}>
                      <Text style={styles.itemImgEmoji}>🛍️</Text>
                    </View>
                  )}

                  <View style={styles.itemInfo}>
                    <Text style={styles.itemName} numberOfLines={2}>
                      {item.name}
                    </Text>
                    {item.variant_title ? (
                      <Text style={styles.itemVariant}>{item.variant_title}</Text>
                    ) : null}
                    <Text style={styles.itemUnitPrice}>
                      {formatPrice(item.price)} each
                    </Text>
                    <Text style={styles.itemSubtotal}>
                      Total: {formatPrice(item.price * item.quantity)}
                    </Text>
                  </View>
                </Pressable>

                <View style={styles.itemActionsRow}>
                  <View style={styles.qtyControls}>
                    <Pressable
                      style={styles.qtyBtn}
                      onPress={() => changeQuantity(item.id, item.variant_id, -1)}
                    >
                      <Text style={styles.qtyBtnText}>−</Text>
                    </Pressable>
                    <Text style={styles.qtyValue}>{item.quantity}</Text>
                    <Pressable
                      style={styles.qtyBtn}
                      onPress={() => changeQuantity(item.id, item.variant_id, 1)}
                    >
                      <Text style={styles.qtyBtnText}>+</Text>
                    </Pressable>
                  </View>

                  <Pressable
                    onPress={() => removeFromCart(item.id, item.variant_id)}
                    hitSlop={8}
                  >
                    <Text style={styles.removeLink}>Remove</Text>
                  </Pressable>
                </View>
              </View>
            );
          }}
          ListFooterComponent={
            <View style={styles.summaryCard}>
              {homepage?.first_order_offer && !appliedCoupon ? (
                <Pressable
                  style={styles.welcomeHint}
                  onPress={() => setCouponInput(homepage.first_order_offer!.code)}
                >
                  <Text style={styles.welcomeHintText}>
                    🎁 Tap to fill welcome code:{' '}
                    <Text style={styles.welcomeCode}>
                      {homepage.first_order_offer.code}
                    </Text>
                  </Text>
                </Pressable>
              ) : null}

              <View style={styles.couponRow}>
                <TextInput
                  style={styles.couponInput}
                  value={couponInput}
                  onChangeText={setCouponInput}
                  placeholder="Enter coupon code"
                  placeholderTextColor="#94A3B8"
                  autoCapitalize="characters"
                  editable={!couponApplying}
                />
                {appliedCoupon ? (
                  <Pressable
                    style={styles.couponRemoveBtn}
                    onPress={() => {
                      removeCoupon();
                      setCouponInput('');
                    }}
                  >
                    <Text style={styles.couponRemoveText}>Remove</Text>
                  </Pressable>
                ) : (
                  <Pressable
                    style={[styles.couponApplyBtn, couponApplying && styles.disabled]}
                    disabled={couponApplying}
                    onPress={() => void handleApplyCoupon()}
                  >
                    {couponApplying ? (
                      <ActivityIndicator size="small" color="#FFFFFF" />
                    ) : (
                      <Text style={styles.couponApplyText}>Apply</Text>
                    )}
                  </Pressable>
                )}
              </View>

              {couponError ? <Text style={styles.couponErrText}>{couponError}</Text> : null}
              {appliedCoupon ? (
                <Text style={styles.couponOkText}>
                  ✓ Coupon {appliedCoupon.code} applied (-
                  {formatPrice(couponDiscountAmount)})
                </Text>
              ) : null}

              <View style={styles.summaryRow}>
                <Text style={styles.summaryLabel}>Items ({cartCount})</Text>
                <Text style={styles.summaryVal}>{formatPrice(cartSubtotal)}</Text>
              </View>

              {appliedCoupon && couponDiscountAmount > 0 ? (
                <View style={styles.summaryRow}>
                  <Text style={styles.discountLabel}>
                    Discount ({appliedCoupon.code})
                  </Text>
                  <Text style={styles.discountVal}>
                    -{formatPrice(couponDiscountAmount)}
                  </Text>
                </View>
              ) : null}

              <View style={[styles.summaryRow, styles.totalRow]}>
                <Text style={styles.totalLabel}>Payable Total</Text>
                <Text style={styles.totalVal}>{formatPrice(cartFinalTotal)}</Text>
              </View>

              <Text style={styles.summaryNote}>
                Delivery charge &amp; Kanpur 10 km location eligibility verified at
                checkout.
              </Text>

              <Pressable
                style={styles.checkoutBtn}
                onPress={handleProceedToCheckout}
              >
                <Text style={styles.checkoutBtnText}>Proceed to Checkout →</Text>
              </Pressable>
            </View>
          }
        />
        </KeyboardAvoidingView>
      )}
    </View>
  );
}

const styles = StyleSheet.create({
  safeArea: {
    flex: 1,
    backgroundColor: '#F8FAFC',
  },
  titleBarShell: {
    borderBottomWidth: 1,
    borderBottomColor: '#E2E8F0',
    backgroundColor: '#F8FAFC',
    alignItems: 'center',
  },
  titleBar: {
    width: '100%',
    flexDirection: 'row',
    alignItems: 'center',
    justifyContent: 'space-between',
    paddingHorizontal: 16,
    paddingVertical: 12,
    backgroundColor: '#F8FAFC',
  },
  titleLeft: {
    flexDirection: 'row',
    alignItems: 'center',
    gap: 8,
  },
  titleText: {
    fontSize: 18,
    fontWeight: '900',
    color: '#0F172A',
  },
  clearLink: {
    fontSize: 12.5,
    fontWeight: '800',
    color: '#B91C1C',
  },
  errorBanner: {
    marginHorizontal: 16,
    marginTop: 10,
    backgroundColor: '#FEF2F2',
    borderWidth: 1,
    borderColor: '#FECACA',
    borderRadius: 12,
    padding: 10,
    flexDirection: 'row',
    alignItems: 'center',
    justifyContent: 'space-between',
    gap: 10,
  },
  errorText: {
    flex: 1,
    fontSize: 12,
    fontWeight: '600',
    color: '#991B1B',
  },
  retryLink: {
    fontSize: 12,
    fontWeight: '800',
    color: '#0F2544',
  },
  centerBox: {
    flex: 1,
    alignItems: 'center',
    justifyContent: 'center',
    padding: 28,
    gap: 8,
  },
  emptyEmoji: {
    fontSize: 48,
  },
  emptyTitle: {
    fontSize: 19,
    fontWeight: '900',
    color: '#0F172A',
  },
  emptySub: {
    fontSize: 13,
    color: '#64748B',
    textAlign: 'center',
    lineHeight: 19,
  },
  primaryBtn: {
    marginTop: 8,
    backgroundColor: '#0F2544',
    borderRadius: 999,
    paddingHorizontal: 22,
    paddingVertical: 12,
  },
  primaryBtnText: {
    color: '#FFFFFF',
    fontSize: 14,
    fontWeight: '800',
  },
  listContent: {
    padding: 14,
    paddingBottom: 28,
    gap: 10,
  },
  cartCard: {
    backgroundColor: '#FFFFFF',
    borderWidth: 1,
    borderColor: '#E2E8F0',
    borderRadius: 16,
    padding: 12,
    gap: 10,
  },
  itemRow: {
    flexDirection: 'row',
    alignItems: 'center',
    gap: 12,
  },
  itemImg: {
    width: 64,
    height: 64,
    borderRadius: 12,
    backgroundColor: '#F8FAFC',
    borderWidth: 1,
    borderColor: '#E2E8F0',
  },
  itemImgFallback: {
    width: 64,
    height: 64,
    borderRadius: 12,
    backgroundColor: '#FFF7ED',
    alignItems: 'center',
    justifyContent: 'center',
  },
  itemImgEmoji: {
    fontSize: 24,
  },
  itemInfo: {
    flex: 1,
    gap: 2,
  },
  itemName: {
    fontSize: 14,
    fontWeight: '800',
    color: '#0F172A',
  },
  itemVariant: {
    fontSize: 11.5,
    fontWeight: '600',
    color: '#64748B',
  },
  itemUnitPrice: {
    fontSize: 11.5,
    color: '#64748B',
  },
  itemSubtotal: {
    fontSize: 13.5,
    fontWeight: '900',
    color: '#0F2544',
    marginTop: 2,
  },
  itemActionsRow: {
    flexDirection: 'row',
    alignItems: 'center',
    justifyContent: 'space-between',
    borderTopWidth: 1,
    borderTopColor: '#F8ECF2',
    paddingTop: 8,
  },
  qtyControls: {
    flexDirection: 'row',
    alignItems: 'center',
    gap: 12,
  },
  qtyBtn: {
    width: 32,
    height: 32,
    borderRadius: 10,
    backgroundColor: '#FFF7ED',
    borderWidth: 1,
    borderColor: '#FED7AA',
    alignItems: 'center',
    justifyContent: 'center',
  },
  qtyBtnText: {
    fontSize: 18,
    fontWeight: '900',
    color: '#0F2544',
    lineHeight: 20,
  },
  qtyValue: {
    fontSize: 14.5,
    fontWeight: '800',
    color: '#0F172A',
  },
  removeLink: {
    fontSize: 12.5,
    fontWeight: '700',
    color: '#B91C1C',
  },
  summaryCard: {
    backgroundColor: '#FFFFFF',
    borderWidth: 1,
    borderColor: '#E2E8F0',
    borderRadius: 18,
    padding: 14,
    gap: 10,
    marginTop: 4,
  },
  welcomeHint: {
    backgroundColor: '#FFF7ED',
    borderWidth: 1,
    borderColor: '#FED7AA',
    borderRadius: 10,
    paddingHorizontal: 10,
    paddingVertical: 7,
  },
  welcomeHintText: {
    fontSize: 12,
    color: '#0F2544',
    fontWeight: '600',
  },
  welcomeCode: {
    fontWeight: '900',
    color: '#0F2544',
  },
  couponRow: {
    flexDirection: 'row',
    gap: 8,
  },
  couponInput: {
    flex: 1,
    minWidth: 0,
    minHeight: 42,
    backgroundColor: '#F8FAFC',
    borderWidth: 1,
    borderColor: '#E2E8F0',
    borderRadius: 11,
    paddingHorizontal: 12,
    paddingVertical: 8,
    fontSize: 13,
    fontWeight: '700',
    color: '#0F172A',
  },
  couponApplyBtn: {
    backgroundColor: '#0F2544',
    borderRadius: 11,
    paddingHorizontal: 16,
    justifyContent: 'center',
    alignItems: 'center',
  },
  couponApplyText: {
    color: '#FFFFFF',
    fontSize: 13,
    fontWeight: '800',
  },
  couponRemoveBtn: {
    backgroundColor: '#FEE2E2',
    borderWidth: 1,
    borderColor: '#FCA5A5',
    borderRadius: 11,
    paddingHorizontal: 14,
    justifyContent: 'center',
    alignItems: 'center',
  },
  couponRemoveText: {
    color: '#B91C1C',
    fontSize: 12.5,
    fontWeight: '800',
  },
  couponErrText: {
    fontSize: 12,
    fontWeight: '700',
    color: '#B91C1C',
  },
  couponOkText: {
    fontSize: 12,
    fontWeight: '700',
    color: '#15803D',
  },
  summaryRow: {
    flexDirection: 'row',
    alignItems: 'center',
    justifyContent: 'space-between',
  },
  summaryLabel: {
    fontSize: 13.5,
    fontWeight: '600',
    color: '#475569',
  },
  summaryVal: {
    fontSize: 14,
    fontWeight: '800',
    color: '#0F172A',
  },
  discountLabel: {
    fontSize: 13,
    fontWeight: '700',
    color: '#15803D',
  },
  discountVal: {
    fontSize: 13.5,
    fontWeight: '900',
    color: '#15803D',
  },
  totalRow: {
    borderTopWidth: 1,
    borderTopColor: '#E2E8F0',
    paddingTop: 10,
  },
  totalLabel: {
    fontSize: 15.5,
    fontWeight: '900',
    color: '#0F172A',
  },
  totalVal: {
    fontSize: 17,
    fontWeight: '900',
    color: '#0F2544',
  },
  summaryNote: {
    fontSize: 11.5,
    color: '#64748B',
    lineHeight: 16,
  },
  checkoutBtn: {
    backgroundColor: '#0F2544',
    borderRadius: 14,
    paddingVertical: 14,
    alignItems: 'center',
    marginTop: 2,
  },
  checkoutBtnText: {
    color: '#FFFFFF',
    fontSize: 15,
    fontWeight: '900',
  },
  disabled: {
    opacity: 0.6,
  },
});

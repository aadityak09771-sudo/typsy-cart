import React, { useEffect, useRef, useState } from 'react';
import {
  ActivityIndicator,
  Alert,
  FlatList,
  KeyboardAvoidingView,
  Modal,
  Platform,
  Pressable,
  SafeAreaView,
  ScrollView,
  StyleSheet,
  Text,
  TextInput,
  View,
} from 'react-native';
import { useRouter } from 'expo-router';
import * as WebBrowser from 'expo-web-browser';

import { LocationPickerModal } from '@/components/location-picker-modal';
import { useStore } from '@/context/store-context';
import {
  API_BASE_URL,
  createRazorpayOrder,
  parseApiError,
  verifyRazorpayPayment,
} from '@/services/api';
import { getAuthToken } from '@/services/auth-storage';
import {
  CustomerAddressRecord,
  hasValidCoords,
  SelectedDeliveryLocation,
} from '@/services/location';

const GUEST_CHECKOUT_API_URL = `${API_BASE_URL}/orders/checkout/guest-order/`;
const MOBILE_CHECKOUT_API_URL = `${API_BASE_URL}/orders/checkout/mobile-order/`;
const RAZORPAY_CALLBACK_URL = 'tipsycartapp://payment-result';

type PaymentMethod = 'COD' | 'UPI';

type CheckoutForm = {
  full_name: string;
  phone: string;
  address: string;
  city: string;
  state: string;
  pincode: string;
};

type CheckoutCoords = {
  latitude: string;
  longitude: string;
};

const EMPTY_FORM: CheckoutForm = {
  full_name: '',
  phone: '',
  address: '',
  city: 'Kanpur',
  state: 'Uttar Pradesh',
  pincode: '',
};

const EMPTY_COORDS: CheckoutCoords = {
  latitude: '',
  longitude: '',
};

function formatPrice(value: number) {
  return `₹${Number(value).toFixed(2)}`;
}

function parsePaymentCallbackParams(url: string): Record<string, string> {
  const queryStart = url.indexOf('?');
  if (queryStart === -1) return {};
  const queryStr = url.slice(queryStart + 1).split('#')[0];
  const out: Record<string, string> = {};
  for (const part of queryStr.split('&')) {
    if (!part) continue;
    const eqIdx = part.indexOf('=');
    const rawKey = eqIdx === -1 ? part : part.slice(0, eqIdx);
    const rawVal = eqIdx === -1 ? '' : part.slice(eqIdx + 1);
    const key = decodeURIComponent(rawKey.replace(/\+/g, ' '));
    const val = decodeURIComponent(rawVal.replace(/\+/g, ' '));
    if (key) out[key] = val;
  }
  return out;
}

/**
 * Global Cart, Checkout, and Location Picker modals accessible from every screen.
 */
export function GlobalCartOverlay() {
  const router = useRouter();
  const {
    homepage,
    cart,
    cartLoaded,
    cartLoading,
    cartError,
    cartCount,
    cartSubtotal: subtotal,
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
    replaceCartEmpty,
    refreshNotifications,
    addresses,
    addressesLoading,
    addressesAuthRequired,
    refreshAddresses,
    selectedLocation,
    cartVisible,
    checkoutVisible,
    locationPickerVisible,
    reopenCheckoutAfterLocation,
    closeCart,
    openCheckout,
    closeCheckout,
    openLocationPicker,
    closeLocationPicker,
    clearReopenCheckoutAfterLocation,
  } = useStore();

  const [form, setForm] = useState<CheckoutForm>(EMPTY_FORM);
  const [checkoutCoords, setCheckoutCoords] = useState<CheckoutCoords>(EMPTY_COORDS);
  const [paymentMethod, setPaymentMethod] = useState<PaymentMethod>('COD');
  const [couponInput, setCouponInput] = useState('');
  const [submitting, setSubmitting] = useState(false);
  const [selectedAddressId, setSelectedAddressId] = useState<number | null>(null);
  const wasCheckoutOpenRef = useRef(false);

  useEffect(() => {
    if (!checkoutVisible) {
      wasCheckoutOpenRef.current = false;
      return;
    }
    if (wasCheckoutOpenRef.current) {
      return;
    }
    wasCheckoutOpenRef.current = true;

    const timer = setTimeout(() => {
      if (selectedLocation) {
        if (selectedLocation.address_id != null) {
          const matched = addresses.find((item) => item.id === selectedLocation.address_id);
          if (matched) {
            setSelectedAddressId(matched.id);
            const combined = matched.landmark
              ? `${matched.address_line}, ${matched.landmark}`
              : matched.address_line;
            setForm({
              full_name: matched.full_name,
              phone: matched.phone.replace(/\D/g, '').slice(0, 10),
              address: combined.slice(0, 255),
              city: matched.city,
              state: matched.state,
              pincode: matched.pincode,
            });
            setCheckoutCoords({
              latitude: matched.latitude ?? '',
              longitude: matched.longitude ?? '',
            });
          } else {
            setSelectedAddressId(selectedLocation.address_id);
            setForm((current) => ({
              full_name: selectedLocation.full_name || current.full_name,
              phone: selectedLocation.phone
                ? selectedLocation.phone.replace(/\D/g, '').slice(0, 10)
                : current.phone,
              address: selectedLocation.address_line || current.address,
              city: selectedLocation.city || current.city || 'Kanpur',
              state: selectedLocation.state || current.state || 'Uttar Pradesh',
              pincode: selectedLocation.pincode || current.pincode,
            }));
            setCheckoutCoords({
              latitude: selectedLocation.latitude || '',
              longitude: selectedLocation.longitude || '',
            });
          }
        } else {
          setSelectedAddressId(null);
          setForm((current) => ({
            full_name: selectedLocation.full_name || current.full_name,
            phone: selectedLocation.phone
              ? selectedLocation.phone.replace(/\D/g, '').slice(0, 10)
              : current.phone,
            address: selectedLocation.address_line || current.address,
            city: selectedLocation.city || current.city || 'Kanpur',
            state: selectedLocation.state || current.state || 'Uttar Pradesh',
            pincode: selectedLocation.pincode || current.pincode,
          }));
          setCheckoutCoords({
            latitude: selectedLocation.latitude || '',
            longitude: selectedLocation.longitude || '',
          });
        }
      } else if (addresses.length > 0) {
        const defaultAddress = addresses.find((item) => item.is_default) ?? addresses[0];
        if (defaultAddress) {
          setSelectedAddressId(defaultAddress.id);
          const combined = defaultAddress.landmark
            ? `${defaultAddress.address_line}, ${defaultAddress.landmark}`
            : defaultAddress.address_line;
          setForm({
            full_name: defaultAddress.full_name,
            phone: defaultAddress.phone.replace(/\D/g, '').slice(0, 10),
            address: combined.slice(0, 255),
            city: defaultAddress.city,
            state: defaultAddress.state,
            pincode: defaultAddress.pincode,
          });
          setCheckoutCoords({
            latitude: defaultAddress.latitude ?? '',
            longitude: defaultAddress.longitude ?? '',
          });
        }
      }
      void refreshAddresses();
    }, 0);

    return () => clearTimeout(timer);
  }, [checkoutVisible, selectedLocation, addresses, refreshAddresses]);

  function updateForm(field: keyof CheckoutForm, value: string) {
    setForm((current) => ({ ...current, [field]: value }));
    setSelectedAddressId(null);
  }

  function applySavedAddress(address: CustomerAddressRecord) {
    setSelectedAddressId(address.id);
    const combinedAddress = address.landmark
      ? `${address.address_line}, ${address.landmark}`
      : address.address_line;

    setForm({
      full_name: address.full_name,
      phone: address.phone.replace(/\D/g, '').slice(0, 10),
      address: combinedAddress.slice(0, 255),
      city: address.city,
      state: address.state,
      pincode: address.pincode,
    });
    setCheckoutCoords({
      latitude: address.latitude ?? '',
      longitude: address.longitude ?? '',
    });
  }

  function applySelectedDeliveryLocation(loc: SelectedDeliveryLocation) {
    setSelectedAddressId(loc.address_id);
    setForm((current) => ({
      full_name: loc.full_name || current.full_name,
      phone: loc.phone
        ? loc.phone.replace(/\D/g, '').slice(0, 10)
        : current.phone,
      address: loc.address_line || current.address,
      city: loc.city || current.city || 'Kanpur',
      state: loc.state || current.state || 'Uttar Pradesh',
      pincode: loc.pincode || current.pincode,
    }));
    setCheckoutCoords({
      latitude: loc.latitude || '',
      longitude: loc.longitude || '',
    });
  }

  function handleProceedToCheckout() {
    if (!cartLoaded || cart.length === 0) {
      Alert.alert('Empty cart', 'Checkout se pehle products add karo.');
      return;
    }

    if (selectedLocation) {
      if (selectedLocation.address_id != null) {
        const matched = addresses.find((item) => item.id === selectedLocation.address_id);
        if (matched) {
          applySavedAddress(matched);
        } else {
          applySelectedDeliveryLocation(selectedLocation);
        }
      } else {
        applySelectedDeliveryLocation(selectedLocation);
      }
    } else if (addresses.length > 0) {
      const defaultAddress = addresses.find((item) => item.is_default) ?? addresses[0];
      if (defaultAddress) {
        applySavedAddress(defaultAddress);
      }
    }

    openCheckout();
    void refreshAddresses();
  }

  function openAddressManager() {
    if (submitting) return;
    closeCheckout();
    router.push('/addresses');
  }

  function openLocationPickerFromCheckout() {
    if (submitting) return;
    openLocationPicker({ returnToCheckout: true });
  }

  function validateCheckout(): boolean {
    const name = form.full_name.trim();
    const phone = form.phone.replace(/\D/g, '');
    const address = form.address.trim();
    const city = form.city.trim();
    const state = form.state.trim();
    const pincode = form.pincode.trim();

    if (!name || !phone || !address || !city || !state || !pincode) {
      Alert.alert(
        'Missing details',
        'Please fill name, phone, address, city, state aur pincode.'
      );
      return false;
    }

    if (name.length > 150) {
      Alert.alert('Invalid name', 'Name 150 characters se chhota hona chahiye.');
      return false;
    }

    if (!/^[6-9]\d{9}$/.test(phone)) {
      Alert.alert(
        'Invalid phone',
        'Valid 10-digit Indian mobile number enter karo.'
      );
      return false;
    }

    if (!/^\d{6}$/.test(pincode)) {
      Alert.alert('Invalid pincode', '6-digit pincode enter karo.');
      return false;
    }

    if (address.length > 255) {
      Alert.alert('Address too long', 'Address 255 characters se chhota rakho.');
      return false;
    }

    return true;
  }

  async function handleContinueCheckout() {
    if (submitting) return;
    if (!validateCheckout()) return;

    if (!cartLoaded || cart.length === 0) {
      Alert.alert('Empty cart', 'Checkout se pehle products add karo.');
      return;
    }

    const token = await getAuthToken();
    const coordsPinned = hasValidCoords(
      checkoutCoords.latitude,
      checkoutCoords.longitude
    );
    const hasPinnedAddressRef =
      Boolean(token) && selectedAddressId !== null && coordsPinned;

    if (!coordsPinned && !hasPinnedAddressRef) {
      Alert.alert(
        'Delivery Pin Required',
        '10 km Kanpur delivery eligibility check karne ke liye pehle delivery location pin select karein.',
        [
          { text: 'Cancel', style: 'cancel' },
          { text: 'Select Location', onPress: openLocationPickerFromCheckout },
        ]
      );
      return;
    }

    const orderItems = cart.map((item) => ({
      product_id: item.id,
      ...(item.variant_id ? { variant_id: item.variant_id } : {}),
      quantity: item.quantity,
    }));

    setSubmitting(true);

    try {
      const baseDeliveryPayload = {
        full_name: form.full_name.trim(),
        phone: form.phone.replace(/\D/g, ''),
        address: form.address.trim(),
        city: form.city.trim(),
        state: form.state.trim(),
        pincode: form.pincode.trim(),
        ...(appliedCoupon?.code ? { coupon_code: appliedCoupon.code } : {}),
        ...(token && selectedAddressId !== null
          ? { delivery_address_id: selectedAddressId }
          : {}),
        ...(coordsPinned
          ? {
              delivery_latitude: checkoutCoords.latitude.trim(),
              delivery_longitude: checkoutCoords.longitude.trim(),
            }
          : {}),
        items: orderItems,
      };

      let result: any = null;

      if (paymentMethod === 'UPI') {
        let initRes;
        try {
          initRes = await createRazorpayOrder(
            {
              ...baseDeliveryPayload,
              callback_url: RAZORPAY_CALLBACK_URL,
              clear_cart: true,
            },
            token ?? undefined
          );
        } catch (rpErr) {
          const parsedErr = parseApiError(
            rpErr,
            'Online UPI / Razorpay gateway start nahi ho paaya.'
          );
          if (parsedErr.status === 503) {
            Alert.alert('Online Payment Unavailable', parsedErr.message);
            return;
          }
          throw new Error(parsedErr.message);
        }

        if (!initRes?.success || !initRes?.checkout_url) {
          throw new Error(
            initRes?.error || 'Razorpay checkout URL server se receive nahi hua.'
          );
        }

        const browserResult = await WebBrowser.openAuthSessionAsync(
          initRes.checkout_url,
          RAZORPAY_CALLBACK_URL
        );

        if (browserResult.type !== 'success' || !browserResult.url) {
          Alert.alert(
            'Payment Cancelled',
            'Online payment complete nahi hui. Aapka cart safe hai.'
          );
          return;
        }

        const cbParams = parsePaymentCallbackParams(browserResult.url);
        if (cbParams.status === 'cancelled') {
          Alert.alert(
            'Payment Cancelled',
            'Aapne payment cancel ki. Aapka cart safe hai.'
          );
          return;
        }

        if (cbParams.status !== 'success') {
          throw new Error(
            cbParams.error || 'UPI / Razorpay payment complete nahi ho paayi.'
          );
        }

        if (
          !cbParams.razorpay_order_id ||
          !cbParams.razorpay_payment_id ||
          !cbParams.razorpay_signature
        ) {
          throw new Error('Payment verification fields gateway se incomplete mile.');
        }

        try {
          result = await verifyRazorpayPayment(
            {
              razorpay_order_id: cbParams.razorpay_order_id,
              razorpay_payment_id: cbParams.razorpay_payment_id,
              razorpay_signature: cbParams.razorpay_signature,
            },
            token ?? undefined
          );
        } catch (verifyErr) {
          const parsedVerify = parseApiError(
            verifyErr,
            'Payment verification fail ho gaya. Agar amount kata ho to Payment ID support ke saath share karein.'
          );
          throw new Error(parsedVerify.message);
        }

        if (!result?.success || !result?.order_id) {
          throw new Error(
            result?.error || 'Server se payment verification confirmation nahi mila.'
          );
        }
      } else {
        const payload = {
          ...baseDeliveryPayload,
          payment_method: 'COD',
        };

        const checkoutUrl = token ? MOBILE_CHECKOUT_API_URL : GUEST_CHECKOUT_API_URL;
        const headers: Record<string, string> = {
          Accept: 'application/json',
          'Content-Type': 'application/json',
        };

        if (token) {
          headers.Authorization = `Token ${token}`;
        }

        const response = await fetch(checkoutUrl, {
          method: 'POST',
          headers,
          body: JSON.stringify(payload),
        });

        const responseText = await response.text();
        try {
          result = responseText ? JSON.parse(responseText) : null;
        } catch {
          throw new Error(
            'Server ka response samajh nahi aaya. Order status verify karke hi dobara try karo.'
          );
        }

        if (token && response.status === 401) {
          Alert.alert(
            'Login expired',
            'Aapka login session expire ho gaya hai. Please dobara login karke order place karo. Aapka cart safe hai.'
          );
          return;
        }

        if (!response.ok) {
          const message =
            typeof result?.error === 'string'
              ? result.error
              : typeof result?.message === 'string'
              ? result.message
              : `Order place nahi hua. Server error: ${response.status}`;
          throw new Error(message);
        }

        if (result?.success !== true || !result?.order_id) {
          throw new Error(
            'Server se order confirmation nahi mila. Dobara try karne se pehle order status verify karo.'
          );
        }
      }

      const orderId = result.order_id;
      const serverTotal = result.total_amount ?? result.total;
      const serverDiscount = Number(result.discount_amount ?? 0);
      const serverCouponCode =
        typeof result.coupon_code === 'string' ? result.coupon_code : '';
      const paidViaUpi = result.payment_method === 'UPI';
      const paymentRefLine =
        paidViaUpi &&
        typeof result.razorpay_payment_id === 'string' &&
        result.razorpay_payment_id
          ? `\nPayment: UPI Paid (${result.razorpay_payment_id})`
          : '';

      await replaceCartEmpty();
      setCouponInput('');
      void refreshNotifications();

      closeCheckout();
      setForm(EMPTY_FORM);
      setCheckoutCoords(EMPTY_COORDS);
      setSelectedAddressId(null);
      setPaymentMethod('COD');

      const discountLine =
        serverDiscount > 0
          ? `\nDiscount${serverCouponCode ? ` (${serverCouponCode})` : ''}: -${formatPrice(serverDiscount)}`
          : '';

      Alert.alert(
        paidViaUpi ? 'Payment verified & Order confirmed!' : 'Order received!',
        `Order number: #${orderId}${paymentRefLine}${discountLine}\nTotal: ${formatPrice(
          Number(serverTotal ?? 0)
        )}\nStatus: ${result.status ?? 'Pending'}\nPayment: ${
          paidViaUpi ? 'UPI / Razorpay (Paid)' : 'Cash on Delivery'
        }\n\n${result.message ?? 'Your order has been received.'}`,
        [
          { text: 'OK' },
          ...(token
            ? [
                {
                  text: 'View Order',
                  onPress: () =>
                    router.push({
                      pathname: '/orders',
                      params: { orderId: String(orderId) },
                    }),
                },
              ]
            : []),
        ]
      );
    } catch (error) {
      const errorMessage =
        error instanceof Error ? error.message : 'Network error. Please try again.';
      Alert.alert('Checkout failed', errorMessage);
    } finally {
      setSubmitting(false);
    }
  }

  return (
    <>
      <Modal
        visible={cartVisible}
        animationType="slide"
        presentationStyle="pageSheet"
        onRequestClose={closeCart}
      >
        <SafeAreaView style={styles.modalSafeArea}>
          <View style={styles.modalHeader}>
            <View style={styles.modalTitleRow}>
              <Text style={styles.modalTitle}>Your Cart</Text>
              {cartLoading && cartLoaded ? (
                <ActivityIndicator size="small" color="#D63384" />
              ) : null}
            </View>
            <Pressable onPress={closeCart}>
              <Text style={styles.closeButton}>✕</Text>
            </Pressable>
          </View>

          {cartError ? (
            <View style={styles.cartErrorBanner}>
              <Text style={styles.cartErrorText}>{cartError}</Text>
              <Pressable onPress={() => void refreshCart()} disabled={cartLoading}>
                <Text style={styles.retryInlineText}>
                  {cartLoading ? 'Syncing...' : 'Retry'}
                </Text>
              </Pressable>
            </View>
          ) : null}

          {!cartLoaded || (cartLoading && cart.length === 0) ? (
            <ActivityIndicator size="large" color="#D63384" style={styles.modalLoader} />
          ) : cart.length === 0 ? (
            <View style={styles.emptyCart}>
              <Text style={styles.emptyCartEmoji}>🛒</Text>
              <Text style={styles.emptyCartTitle}>
                {cartError ? 'Could not load cart' : 'Your cart is empty'}
              </Text>
              <Text style={styles.emptyCartText}>
                {cartError || 'Products add karo aur shopping continue karo.'}
              </Text>
              {cartError ? (
                <Pressable style={styles.retryButton} onPress={() => void refreshCart()}>
                  <Text style={styles.retryButtonText}>Retry Sync</Text>
                </Pressable>
              ) : null}
              <Pressable style={styles.primaryButton} onPress={closeCart}>
                <Text style={styles.primaryButtonText}>Continue Shopping</Text>
              </Pressable>
            </View>
          ) : (
            <>
              <FlatList
                data={cart}
                keyExtractor={(item) => item.key}
                contentContainerStyle={styles.cartList}
                renderItem={({ item }) => (
                  <View style={styles.cartItem}>
                    <View style={styles.cartItemInfo}>
                      <Text style={styles.cartItemName}>{item.name}</Text>
                      {item.variant_title ? (
                        <Text style={styles.cartItemVariant}>{item.variant_title}</Text>
                      ) : null}
                      <Text style={styles.cartItemPrice}>
                        {formatPrice(item.price)} each
                      </Text>
                      <Text style={styles.cartItemSubtotal}>
                        Total: {formatPrice(item.price * item.quantity)}
                      </Text>
                    </View>

                    <View style={styles.quantityControls}>
                      <Pressable
                        style={styles.quantityButton}
                        onPress={() => changeQuantity(item.id, item.variant_id, -1)}
                      >
                        <Text style={styles.quantityButtonText}>−</Text>
                      </Pressable>
                      <Text style={styles.quantityValue}>{item.quantity}</Text>
                      <Pressable
                        style={styles.quantityButton}
                        onPress={() => changeQuantity(item.id, item.variant_id, 1)}
                      >
                        <Text style={styles.quantityButtonText}>+</Text>
                      </Pressable>
                    </View>

                    <Pressable onPress={() => removeFromCart(item.id, item.variant_id)}>
                      <Text style={styles.removeText}>Remove</Text>
                    </Pressable>
                  </View>
                )}
              />

              <View style={styles.cartSummary}>
                <View style={styles.summaryRow}>
                  <Text style={styles.summaryLabel}>Items</Text>
                  <Text style={styles.summaryValue}>{cartCount}</Text>
                </View>

                <View style={styles.summaryRow}>
                  <Text style={styles.summaryLabel}>Subtotal</Text>
                  <Text style={styles.summaryTotal}>{formatPrice(subtotal)}</Text>
                </View>

                {appliedCoupon && couponDiscountAmount > 0 ? (
                  <View style={styles.summaryRow}>
                    <Text style={styles.discountLabel}>
                      Discount ({appliedCoupon.code})
                    </Text>
                    <Text style={styles.discountValue}>
                      -{formatPrice(couponDiscountAmount)}
                    </Text>
                  </View>
                ) : null}

                {appliedCoupon && couponDiscountAmount > 0 ? (
                  <View style={styles.summaryRow}>
                    <Text style={styles.summaryLabel}>Payable Total</Text>
                    <Text style={styles.summaryTotal}>{formatPrice(cartFinalTotal)}</Text>
                  </View>
                ) : null}

                <Text style={styles.summaryNote}>
                  Coupon codes &amp; final payable total are verified at checkout.
                </Text>

                <Pressable style={styles.primaryButton} onPress={handleProceedToCheckout}>
                  <Text style={styles.primaryButtonText}>Proceed to Checkout</Text>
                </Pressable>

                <Pressable style={styles.clearButton} onPress={() => clearCart()}>
                  <Text style={styles.clearButtonText}>Clear Cart</Text>
                </Pressable>
              </View>
            </>
          )}
        </SafeAreaView>
      </Modal>

      <Modal
        visible={checkoutVisible}
        animationType="slide"
        presentationStyle="pageSheet"
        onRequestClose={() => {
          if (!submitting) closeCheckout();
        }}
      >
        <SafeAreaView style={styles.modalSafeArea}>
          <KeyboardAvoidingView
            style={styles.flex}
            behavior={Platform.OS === 'ios' ? 'padding' : undefined}
          >
            <View style={styles.modalHeader}>
              <Text style={styles.modalTitle}>Delivery Details</Text>
              <Pressable
                onPress={() => {
                  if (!submitting) closeCheckout();
                }}
              >
                <Text style={styles.closeButton}>✕</Text>
              </Pressable>
            </View>

            <ScrollView
              keyboardShouldPersistTaps="handled"
              contentContainerStyle={styles.checkoutContent}
            >
              <Text style={styles.checkoutIntro}>
                Enter your details to continue with your order.
              </Text>

              <View style={styles.savedAddressHeader}>
                <Text style={styles.savedAddressHeading}>📍 Saved Addresses</Text>
                <Pressable onPress={openAddressManager}>
                  <Text style={styles.manageAddressText}>+ Add / Manage</Text>
                </Pressable>
              </View>

              {addressesLoading ? (
                <View style={styles.addressLoading}>
                  <ActivityIndicator size="small" color="#D63384" />
                  <Text style={styles.addressLoadingText}>
                    Loading saved addresses...
                  </Text>
                </View>
              ) : addresses.length > 0 ? (
                <View style={styles.savedAddressList}>
                  {addresses.map((address) => {
                    const selected = selectedAddressId === address.id;
                    const pinned = hasValidCoords(address.latitude, address.longitude);
                    return (
                      <Pressable
                        key={address.id}
                        style={[
                          styles.savedAddressCard,
                          selected && styles.savedAddressCardActive,
                        ]}
                        onPress={() => applySavedAddress(address)}
                      >
                        <View style={styles.savedAddressTop}>
                          <Text style={styles.savedAddressName}>
                            {address.label} • {address.full_name}
                          </Text>
                          <Text
                            style={[
                              styles.addressRadio,
                              selected && styles.addressRadioActive,
                            ]}
                          >
                            {selected ? '●' : '○'}
                          </Text>
                        </View>

                        {address.is_default ? (
                          <Text style={styles.defaultAddressBadge}>DEFAULT ADDRESS</Text>
                        ) : null}

                        <Text style={styles.savedAddressDetails}>
                          {address.address_line}
                          {address.landmark ? `, ${address.landmark}` : ''}
                        </Text>
                        <Text style={styles.savedAddressDetails}>
                          {address.city}, {address.state} - {address.pincode}
                        </Text>
                        <Text style={styles.savedAddressPhone}>
                          📞 {address.phone} • {pinned ? '📍 10 km Pinned' : '⚠️ Pin missing'}
                        </Text>
                      </Pressable>
                    );
                  })}
                </View>
              ) : (
                <View style={styles.noSavedAddress}>
                  <Text style={styles.noSavedAddressText}>
                    {addressesAuthRequired
                      ? 'Guest checkout ke liye neeche location pin select karein aur details fill karein.'
                      : 'Abhi koi saved address nahi hai. Aap neeche location pin select karke details enter kar sakte hain.'}
                  </Text>

                  {!addressesAuthRequired ? (
                    <Pressable onPress={openAddressManager}>
                      <Text style={styles.addFirstAddressText}>
                        + Save a new address
                      </Text>
                    </Pressable>
                  ) : null}
                </View>
              )}

              <View style={styles.checkoutPinBox}>
                <View style={styles.checkoutPinInfo}>
                  <Text style={styles.checkoutPinLabel}>
                    {hasValidCoords(checkoutCoords.latitude, checkoutCoords.longitude)
                      ? '📍 Delivery Coordinates Verified'
                      : '⚠️ Delivery Pin Required (10 km Kanpur)'}
                  </Text>
                  <Text style={styles.checkoutPinCoords}>
                    {hasValidCoords(checkoutCoords.latitude, checkoutCoords.longitude)
                      ? `${checkoutCoords.latitude}, ${checkoutCoords.longitude}`
                      : 'Pin your location for Kanpur serviceability'}
                  </Text>
                </View>
                <Pressable
                  style={styles.checkoutPinBtn}
                  onPress={openLocationPickerFromCheckout}
                >
                  <Text style={styles.checkoutPinBtnText}>
                    {hasValidCoords(checkoutCoords.latitude, checkoutCoords.longitude)
                      ? 'Change Pin'
                      : 'Pin Location'}
                  </Text>
                </Pressable>
              </View>

              <Text style={styles.fieldLabel}>Full name *</Text>
              <TextInput
                style={styles.fieldInput}
                value={form.full_name}
                onChangeText={(value) => updateForm('full_name', value)}
                placeholder="Customer name"
                maxLength={100}
              />

              <Text style={styles.fieldLabel}>Phone number *</Text>
              <TextInput
                style={styles.fieldInput}
                value={form.phone}
                onChangeText={(value) =>
                  updateForm('phone', value.replace(/\D/g, '').slice(0, 10))
                }
                placeholder="10-digit mobile number"
                keyboardType="phone-pad"
                maxLength={10}
              />

              <Text style={styles.fieldLabel}>Delivery address *</Text>
              <TextInput
                style={[styles.fieldInput, styles.addressInput]}
                value={form.address}
                onChangeText={(value) => updateForm('address', value)}
                placeholder="House / flat, street, area, landmark"
                multiline
                maxLength={255}
              />

              <Text style={styles.fieldLabel}>City *</Text>
              <TextInput
                style={styles.fieldInput}
                value={form.city}
                onChangeText={(value) => updateForm('city', value)}
                placeholder="City"
                maxLength={100}
              />

              <Text style={styles.fieldLabel}>State *</Text>
              <TextInput
                style={styles.fieldInput}
                value={form.state}
                onChangeText={(value) => updateForm('state', value)}
                placeholder="State"
                maxLength={100}
              />

              <Text style={styles.fieldLabel}>Pincode *</Text>
              <TextInput
                style={styles.fieldInput}
                value={form.pincode}
                onChangeText={(value) =>
                  updateForm('pincode', value.replace(/\D/g, '').slice(0, 6))
                }
                placeholder="6-digit pincode"
                keyboardType="number-pad"
                maxLength={6}
              />

              <Text style={styles.fieldLabel}>Payment method</Text>

              <Pressable
                style={[
                  styles.paymentOption,
                  paymentMethod === 'COD' && styles.paymentOptionActive,
                ]}
                onPress={() => setPaymentMethod('COD')}
              >
                <Text style={styles.paymentOptionText}>
                  {paymentMethod === 'COD' ? '◉' : '○'} Cash on Delivery
                </Text>
              </Pressable>

              <Pressable
                style={[
                  styles.paymentOption,
                  paymentMethod === 'UPI' && styles.paymentOptionActive,
                ]}
                onPress={() => setPaymentMethod('UPI')}
              >
                <Text style={styles.paymentOptionText}>
                  {paymentMethod === 'UPI' ? '◉' : '○'} UPI / Razorpay (GPay, PhonePe, Paytm, Cards)
                </Text>
              </Pressable>

              <View style={styles.couponBox}>
                <Text style={styles.couponTitle}>🎟️ Have a Discount Coupon?</Text>

                {homepage?.first_order_offer?.code &&
                appliedCoupon?.code !== homepage.first_order_offer.code ? (
                  <Pressable
                    style={styles.welcomeCouponPill}
                    disabled={couponApplying || submitting}
                    onPress={() => {
                      const code = homepage.first_order_offer!.code;
                      setCouponInput(code);
                      void applyCoupon(code);
                    }}
                  >
                    <Text style={styles.welcomeCouponPillText}>
                      Tap to apply {homepage.first_order_offer.code} (Save ₹
                      {homepage.first_order_offer.discount_amount} on min ₹
                      {homepage.first_order_offer.min_order_amount})
                    </Text>
                  </Pressable>
                ) : null}

                <View style={styles.couponInputRow}>
                  <TextInput
                    style={[styles.fieldInput, styles.couponInput]}
                    value={appliedCoupon ? appliedCoupon.code : couponInput}
                    onChangeText={(value) => {
                      if (!appliedCoupon) {
                        setCouponInput(value.toUpperCase());
                      }
                    }}
                    placeholder="Enter coupon code (e.g. FIRST50)"
                    autoCapitalize="characters"
                    autoCorrect={false}
                    editable={!appliedCoupon && !couponApplying && !submitting}
                    maxLength={50}
                  />

                  {appliedCoupon ? (
                    <Pressable
                      style={styles.couponRemoveBtn}
                      disabled={submitting}
                      onPress={() => {
                        removeCoupon();
                        setCouponInput('');
                      }}
                    >
                      <Text style={styles.couponRemoveBtnText}>Remove</Text>
                    </Pressable>
                  ) : (
                    <Pressable
                      style={[
                        styles.couponApplyBtn,
                        (couponApplying || submitting) && styles.disabledButton,
                      ]}
                      disabled={couponApplying || submitting}
                      onPress={() => void applyCoupon(couponInput)}
                    >
                      <Text style={styles.couponApplyBtnText}>
                        {couponApplying ? 'Checking...' : 'Apply'}
                      </Text>
                    </Pressable>
                  )}
                </View>

                {appliedCoupon ? (
                  <Text style={styles.couponSuccessText}>
                    ✓{' '}
                    {appliedCoupon.message ||
                      `Coupon ${appliedCoupon.code} applied! You saved ${formatPrice(couponDiscountAmount)}.`}
                  </Text>
                ) : couponError ? (
                  <Text style={styles.couponErrorText}>{couponError}</Text>
                ) : null}
              </View>

              <View style={styles.checkoutSummaryBlock}>
                <View style={styles.summaryRow}>
                  <Text style={styles.summaryLabel}>Items subtotal</Text>
                  <Text style={styles.summaryValue}>{formatPrice(subtotal)}</Text>
                </View>

                {appliedCoupon && couponDiscountAmount > 0 ? (
                  <View style={styles.summaryRow}>
                    <Text style={styles.discountLabel}>
                      Coupon discount ({appliedCoupon.code})
                    </Text>
                    <Text style={styles.discountValue}>
                      -{formatPrice(couponDiscountAmount)}
                    </Text>
                  </View>
                ) : null}

                <View style={[styles.checkoutTotal, styles.checkoutTotalTight]}>
                  <Text style={styles.summaryLabel}>Total Payable</Text>
                  <Text style={styles.summaryTotal}>{formatPrice(cartFinalTotal)}</Text>
                </View>
              </View>

              <Pressable
                style={[styles.primaryButton, submitting && styles.disabledButton]}
                disabled={submitting}
                onPress={() => void handleContinueCheckout()}
              >
                <Text style={styles.primaryButtonText}>
                  {submitting
                    ? 'Please wait...'
                    : paymentMethod === 'UPI'
                    ? `Pay ${formatPrice(cartFinalTotal)} via Razorpay`
                    : 'Place COD Order'}
                </Text>
              </Pressable>

              <Text style={styles.checkoutDisclaimer}>
                {paymentMethod === 'UPI'
                  ? 'Razorpay secure checkout khulega jahan aap GPay, PhonePe, Paytm, UPI ID ya Card se pay kar sakte hain. Server verification ke baad hi order confirm hoga.'
                  : 'Order submit hone par server stock, delivery zone aur price verify karega.'}
              </Text>
            </ScrollView>
          </KeyboardAvoidingView>
        </SafeAreaView>
      </Modal>

      <LocationPickerModal
        visible={locationPickerVisible}
        onClose={() => {
          closeLocationPicker();
          if (reopenCheckoutAfterLocation) {
            clearReopenCheckoutAfterLocation();
            openCheckout();
          }
        }}
        onManageAddresses={() => {
          clearReopenCheckoutAfterLocation();
          closeLocationPicker();
          router.push('/addresses');
        }}
        onLocationSelected={(loc) => {
          applySelectedDeliveryLocation(loc);
          if (reopenCheckoutAfterLocation) {
            clearReopenCheckoutAfterLocation();
            openCheckout();
          }
        }}
      />
    </>
  );
}

const styles = StyleSheet.create({
  flex: { flex: 1 },
  modalSafeArea: {
    flex: 1,
    backgroundColor: '#FFF8FA',
  },
  modalHeader: {
    flexDirection: 'row',
    alignItems: 'center',
    justifyContent: 'space-between',
    paddingHorizontal: 18,
    paddingVertical: 14,
    backgroundColor: '#FFFFFF',
    borderBottomWidth: 1,
    borderBottomColor: '#F3E5EC',
  },
  modalTitleRow: {
    flexDirection: 'row',
    alignItems: 'center',
    gap: 10,
  },
  modalTitle: {
    fontSize: 19,
    fontWeight: '800',
    color: '#1F2937',
  },
  closeButton: {
    fontSize: 20,
    fontWeight: '700',
    color: '#6B7280',
    padding: 4,
  },
  cartErrorBanner: {
    flexDirection: 'row',
    alignItems: 'center',
    justifyContent: 'space-between',
    backgroundColor: '#FEF2F2',
    borderBottomWidth: 1,
    borderBottomColor: '#FECACA',
    paddingHorizontal: 16,
    paddingVertical: 10,
    gap: 10,
  },
  cartErrorText: {
    flex: 1,
    color: '#991B1B',
    fontSize: 12.5,
    fontWeight: '600',
  },
  retryInlineText: {
    color: '#A51655',
    fontWeight: '800',
    fontSize: 12.5,
  },
  modalLoader: {
    marginTop: 60,
  },
  emptyCart: {
    flex: 1,
    alignItems: 'center',
    justifyContent: 'center',
    paddingHorizontal: 28,
  },
  emptyCartEmoji: {
    fontSize: 52,
    marginBottom: 12,
  },
  emptyCartTitle: {
    fontSize: 19,
    fontWeight: '800',
    color: '#1F2937',
  },
  emptyCartText: {
    marginTop: 6,
    marginBottom: 18,
    color: '#6B7280',
    textAlign: 'center',
    lineHeight: 20,
  },
  retryButton: {
    backgroundColor: '#FCE7F3',
    borderRadius: 12,
    paddingHorizontal: 18,
    paddingVertical: 10,
    marginBottom: 12,
  },
  retryButtonText: {
    color: '#A51655',
    fontWeight: '800',
  },
  cartList: {
    padding: 16,
    gap: 12,
  },
  cartItem: {
    backgroundColor: '#FFFFFF',
    borderRadius: 14,
    padding: 14,
    borderWidth: 1,
    borderColor: '#F3E5EC',
    flexDirection: 'row',
    alignItems: 'center',
    gap: 10,
  },
  cartItemInfo: {
    flex: 1,
  },
  cartItemName: {
    fontSize: 14.5,
    fontWeight: '700',
    color: '#111827',
  },
  cartItemVariant: {
    fontSize: 12,
    color: '#A51655',
    fontWeight: '600',
    marginTop: 2,
  },
  cartItemPrice: {
    fontSize: 12.5,
    color: '#6B7280',
    marginTop: 2,
  },
  cartItemSubtotal: {
    fontSize: 13,
    fontWeight: '700',
    color: '#1F2937',
    marginTop: 3,
  },
  quantityControls: {
    flexDirection: 'row',
    alignItems: 'center',
    gap: 8,
  },
  quantityButton: {
    width: 30,
    height: 30,
    borderRadius: 9,
    backgroundColor: '#FDF2F8',
    borderWidth: 1,
    borderColor: '#FBCFE8',
    alignItems: 'center',
    justifyContent: 'center',
  },
  quantityButtonText: {
    fontSize: 16,
    fontWeight: '800',
    color: '#A51655',
  },
  quantityValue: {
    fontSize: 14,
    fontWeight: '800',
    color: '#111827',
    minWidth: 18,
    textAlign: 'center',
  },
  removeText: {
    color: '#DC2626',
    fontSize: 12,
    fontWeight: '700',
  },
  cartSummary: {
    backgroundColor: '#FFFFFF',
    padding: 18,
    borderTopWidth: 1,
    borderTopColor: '#F3E5EC',
    gap: 8,
  },
  summaryRow: {
    flexDirection: 'row',
    justifyContent: 'space-between',
    alignItems: 'center',
  },
  summaryLabel: {
    fontSize: 14,
    color: '#4B5563',
    fontWeight: '600',
  },
  summaryValue: {
    fontSize: 14,
    color: '#111827',
    fontWeight: '700',
  },
  summaryTotal: {
    fontSize: 17,
    fontWeight: '900',
    color: '#111827',
  },
  summaryNote: {
    fontSize: 11.5,
    color: '#6B7280',
    marginTop: 2,
    marginBottom: 4,
  },
  primaryButton: {
    backgroundColor: '#D63384',
    borderRadius: 13,
    paddingVertical: 14,
    alignItems: 'center',
    justifyContent: 'center',
    marginTop: 4,
  },
  primaryButtonText: {
    color: '#FFFFFF',
    fontSize: 15,
    fontWeight: '800',
  },
  disabledButton: {
    opacity: 0.6,
  },
  clearButton: {
    borderRadius: 12,
    paddingVertical: 10,
    alignItems: 'center',
  },
  clearButtonText: {
    color: '#B91C1C',
    fontSize: 13.5,
    fontWeight: '700',
  },
  checkoutContent: {
    padding: 18,
    paddingBottom: 40,
  },
  checkoutIntro: {
    fontSize: 13.5,
    color: '#4B5563',
    marginBottom: 14,
  },
  savedAddressHeader: {
    flexDirection: 'row',
    justifyContent: 'space-between',
    alignItems: 'center',
    marginBottom: 10,
  },
  savedAddressHeading: {
    fontSize: 14.5,
    fontWeight: '800',
    color: '#1F2937',
  },
  manageAddressText: {
    fontSize: 13,
    fontWeight: '700',
    color: '#D63384',
  },
  addressLoading: {
    flexDirection: 'row',
    alignItems: 'center',
    gap: 8,
    paddingVertical: 10,
  },
  addressLoadingText: {
    fontSize: 13,
    color: '#6B7280',
  },
  savedAddressList: {
    gap: 10,
    marginBottom: 14,
  },
  savedAddressCard: {
    backgroundColor: '#FFFFFF',
    borderRadius: 12,
    padding: 12,
    borderWidth: 1,
    borderColor: '#E5E7EB',
  },
  savedAddressCardActive: {
    borderColor: '#D63384',
    backgroundColor: '#FFF5F9',
  },
  savedAddressTop: {
    flexDirection: 'row',
    justifyContent: 'space-between',
    alignItems: 'center',
  },
  savedAddressName: {
    fontSize: 13.5,
    fontWeight: '800',
    color: '#1F2937',
    flex: 1,
  },
  addressRadio: {
    fontSize: 16,
    color: '#9CA3AF',
  },
  addressRadioActive: {
    color: '#D63384',
  },
  defaultAddressBadge: {
    alignSelf: 'flex-start',
    marginTop: 4,
    marginBottom: 4,
    backgroundColor: '#FCE7F3',
    color: '#A51655',
    fontSize: 10,
    fontWeight: '800',
    paddingHorizontal: 8,
    paddingVertical: 2,
    borderRadius: 999,
  },
  savedAddressDetails: {
    fontSize: 12.5,
    color: '#4B5563',
    marginTop: 2,
  },
  savedAddressPhone: {
    fontSize: 12,
    color: '#6B7280',
    marginTop: 4,
  },
  noSavedAddress: {
    backgroundColor: '#FFFFFF',
    borderRadius: 12,
    padding: 12,
    borderWidth: 1,
    borderColor: '#F3E5EC',
    marginBottom: 14,
  },
  noSavedAddressText: {
    fontSize: 12.5,
    color: '#4B5563',
    lineHeight: 18,
  },
  addFirstAddressText: {
    marginTop: 8,
    fontSize: 13,
    fontWeight: '800',
    color: '#D63384',
  },
  checkoutPinBox: {
    backgroundColor: '#FFFFFF',
    borderWidth: 1,
    borderColor: '#FBCFE8',
    borderRadius: 12,
    padding: 12,
    flexDirection: 'row',
    alignItems: 'center',
    justifyContent: 'space-between',
    gap: 10,
    marginBottom: 14,
  },
  checkoutPinInfo: {
    flex: 1,
  },
  checkoutPinLabel: {
    fontSize: 13,
    fontWeight: '800',
    color: '#9D174D',
  },
  checkoutPinCoords: {
    fontSize: 11.5,
    color: '#6B7280',
    marginTop: 2,
  },
  checkoutPinBtn: {
    backgroundColor: '#A51655',
    borderRadius: 9,
    paddingHorizontal: 12,
    paddingVertical: 8,
  },
  checkoutPinBtnText: {
    color: '#FFFFFF',
    fontSize: 12,
    fontWeight: '800',
  },
  fieldLabel: {
    fontSize: 13,
    fontWeight: '700',
    color: '#374151',
    marginTop: 10,
    marginBottom: 5,
  },
  fieldInput: {
    backgroundColor: '#FFFFFF',
    borderWidth: 1,
    borderColor: '#E5E7EB',
    borderRadius: 11,
    paddingHorizontal: 13,
    paddingVertical: 11,
    fontSize: 14,
    color: '#111827',
  },
  addressInput: {
    minHeight: 74,
    textAlignVertical: 'top',
  },
  paymentOption: {
    backgroundColor: '#FFFFFF',
    borderWidth: 1,
    borderColor: '#E5E7EB',
    borderRadius: 11,
    padding: 13,
    marginTop: 6,
  },
  paymentOptionActive: {
    borderColor: '#D63384',
    backgroundColor: '#FFF5F9',
  },
  paymentOptionText: {
    fontSize: 14,
    fontWeight: '700',
    color: '#1F2937',
  },
  couponBox: {
    marginTop: 18,
    padding: 13,
    backgroundColor: '#FDF2F8',
    borderWidth: 1,
    borderStyle: 'dashed',
    borderColor: '#F472B6',
    borderRadius: 13,
  },
  couponTitle: {
    fontSize: 13,
    fontWeight: '800',
    color: '#A51655',
    marginBottom: 8,
  },
  welcomeCouponPill: {
    backgroundColor: '#FFFFFF',
    borderWidth: 1,
    borderColor: '#FBCFE8',
    borderRadius: 9,
    paddingHorizontal: 10,
    paddingVertical: 7,
    marginBottom: 9,
  },
  welcomeCouponPillText: {
    color: '#9D174D',
    fontSize: 12,
    fontWeight: '700',
  },
  couponInputRow: {
    flexDirection: 'row',
    alignItems: 'center',
    gap: 8,
  },
  couponInput: {
    flex: 1,
    marginTop: 0,
    fontWeight: '800',
    backgroundColor: '#FFFFFF',
  },
  couponApplyBtn: {
    backgroundColor: '#A51655',
    borderRadius: 11,
    paddingHorizontal: 16,
    paddingVertical: 14,
    justifyContent: 'center',
    alignItems: 'center',
  },
  couponApplyBtnText: {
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
    paddingVertical: 14,
    justifyContent: 'center',
    alignItems: 'center',
  },
  couponRemoveBtnText: {
    color: '#B91C1C',
    fontSize: 13,
    fontWeight: '800',
  },
  couponSuccessText: {
    color: '#15803D',
    fontSize: 12.5,
    fontWeight: '700',
    marginTop: 8,
  },
  couponErrorText: {
    color: '#B91C1C',
    fontSize: 12.5,
    fontWeight: '700',
    marginTop: 8,
  },
  checkoutSummaryBlock: {
    marginTop: 14,
    paddingTop: 12,
    borderTopWidth: 1,
    borderTopColor: '#F0E1E9',
    gap: 8,
  },
  checkoutTotal: {
    flexDirection: 'row',
    justifyContent: 'space-between',
    alignItems: 'center',
    backgroundColor: '#FFF5F9',
    borderRadius: 12,
    paddingHorizontal: 14,
    paddingVertical: 12,
  },
  checkoutTotalTight: {
    marginTop: 4,
    paddingVertical: 10,
  },
  discountLabel: {
    color: '#15803D',
    fontWeight: '700',
    fontSize: 13.5,
  },
  discountValue: {
    color: '#15803D',
    fontWeight: '900',
    fontSize: 14.5,
  },
  checkoutDisclaimer: {
    marginTop: 10,
    fontSize: 12,
    color: '#6B7280',
    lineHeight: 18,
    textAlign: 'center',
  },
});

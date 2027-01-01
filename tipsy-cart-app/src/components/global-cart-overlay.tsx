import React, { useEffect, useRef, useState } from 'react';
import {
  ActivityIndicator,
  FlatList,
  KeyboardAvoidingView,
  Modal,
  Platform,
  Pressable,
  ScrollView,
  StyleSheet,
  Text,
  TextInput,
  View,
} from 'react-native';
import { Image } from 'expo-image';
import { useRouter } from 'expo-router';
import { useSafeAreaInsets } from 'react-native-safe-area-context';

import {
  BrandedDialogModal,
  BrandedToast,
  OrderSuccessInfo,
  OrderSuccessModal,
} from '@/components/branded-feedback';
import { LocationPickerModal } from '@/components/location-picker-modal';
import { AppScrollViewRef, useKeyboardState } from '@/hooks/use-keyboard-state';
import { useResponsiveLayout } from '@/hooks/use-responsive-layout';
import { useStore } from '@/context/store-context';
import { API_BASE_URL } from '@/services/api';
import { getAuthToken } from '@/services/auth-storage';
import {
  CustomerAddressRecord,
  hasValidCoords,
  normalizeAddressLabel,
  SelectedDeliveryLocation,
} from '@/services/location';
import {
  DoorPhotoSource,
  pickDoorPhoto,
  removeStagedDoorPhoto,
  uploadStagedDoorPhoto,
} from '@/services/photo-picker';

const GUEST_CHECKOUT_API_URL = `${API_BASE_URL}/orders/checkout/guest-order/`;
const MOBILE_CHECKOUT_API_URL = `${API_BASE_URL}/orders/checkout/mobile-order/`;

type CheckoutAddressType = 'House' | 'Office' | 'Other';

type CheckoutForm = {
  address_label: CheckoutAddressType;
  full_name: string;
  phone: string;
  house_flat_number: string;
  floor_number: string;
  building_street: string;
  area_locality: string;
  address: string;
  city: string;
  state: string;
  pincode: string;
  delivery_instructions: string;
};

type CheckoutCoords = {
  latitude: string;
  longitude: string;
};

const EMPTY_FORM: CheckoutForm = {
  address_label: 'House',
  full_name: '',
  phone: '',
  house_flat_number: '',
  floor_number: '',
  building_street: '',
  area_locality: '',
  address: '',
  city: 'Kanpur',
  state: 'Uttar Pradesh',
  pincode: '',
  delivery_instructions: '',
};

const EMPTY_COORDS: CheckoutCoords = {
  latitude: '',
  longitude: '',
};

const INSTRUCTION_CHIPS = [
  'Leave at door',
  'Avoid ringing bell',
  'Avoid calling',
  'Leave with guard',
];

const TIP_OPTIONS = [0, 10, 20, 30] as const;

function formatPrice(value: number) {
  return `₹${Number(value).toFixed(2)}`;
}

function toCheckoutType(raw: unknown): CheckoutAddressType {
  const norm = normalizeAddressLabel(raw);
  if (norm === 'Office' || norm === 'Work') return 'Office';
  if (norm === 'Other') return 'Other';
  return 'House';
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
    toastState,
    dialogState,
    showToast,
    dismissToast,
    showDialog,
    closeDialog,
  } = useStore();

  const [form, setForm] = useState<CheckoutForm>(EMPTY_FORM);
  const [checkoutCoords, setCheckoutCoords] = useState<CheckoutCoords>(EMPTY_COORDS);
  const [couponInput, setCouponInput] = useState('');
  const [riderTip, setRiderTip] = useState<number>(0);
  const [customTipSelected, setCustomTipSelected] = useState(false);
  const [customTipInput, setCustomTipInput] = useState('');
  const [buildingPhotoToken, setBuildingPhotoToken] = useState('');
  const [buildingPhotoPreviewUrl, setBuildingPhotoPreviewUrl] = useState('');
  const [uploadingPhoto, setUploadingPhoto] = useState(false);
  const [confirmModalVisible, setConfirmModalVisible] = useState(false);
  const [submitting, setSubmitting] = useState(false);
  const [selectedAddressId, setSelectedAddressId] = useState<number | null>(null);
  const [orderSuccessInfo, setOrderSuccessInfo] = useState<OrderSuccessInfo | null>(null);
  const wasCheckoutOpenRef = useRef(false);
  const idempotencyKeyRef = useRef<string>('');
  const checkoutSummaryCustomizedRef = useRef(false);
  const checkoutScrollRef = useRef<AppScrollViewRef | null>(null);
  const insets = useSafeAreaInsets();
  const layout = useResponsiveLayout();
  const { keyboardHeight, registerFieldY, scrollToField } = useKeyboardState(checkoutVisible);

  const payableTotalWithTip = Math.max(cartFinalTotal, 0) + riderTip;

  const syncCheckoutFromLocation = (loc: SelectedDeliveryLocation) => {
    setSelectedAddressId(loc.address_id);
    if (loc.address_id != null) {
      const matched = addresses.find((item) => item.id === loc.address_id);
      if (matched) {
        const combined = matched.landmark
          ? `${matched.address_line}, ${matched.landmark}`
          : matched.address_line;
        checkoutSummaryCustomizedRef.current = Boolean(combined.trim());
        setForm({
          address_label: toCheckoutType(matched.address_type_display || matched.label),
          full_name: matched.full_name,
          phone: matched.phone.replace(/\D/g, '').slice(0, 10),
          house_flat_number: matched.house_flat_number || '',
          floor_number: matched.floor_number || '',
          building_street: matched.building_street || '',
          area_locality: matched.area_locality || '',
          address: combined.slice(0, 255),
          city: matched.city,
          state: matched.state,
          pincode: matched.pincode,
          delivery_instructions: matched.delivery_instructions || '',
        });
        setCheckoutCoords({
          latitude: matched.latitude ?? '',
          longitude: matched.longitude ?? '',
        });
        return;
      }
    }

    // Switching to a GPS or manual Kanban/Kanpur pin (address_id === null):
    // clear stale house/floor/street/area fields from any earlier saved address
    // so the new location and PIN cannot mix with old address fragments.
    checkoutSummaryCustomizedRef.current = false;
    setForm((current) => ({
      ...current,
      address_label: toCheckoutType(loc.label),
      full_name: loc.full_name || current.full_name,
      phone: loc.phone
        ? loc.phone.replace(/\D/g, '').slice(0, 10)
        : current.phone,
      house_flat_number: loc.house_flat_number || '',
      floor_number: loc.floor_number || '',
      building_street: loc.building_street || '',
      area_locality: loc.area_locality || loc.address_line || '',
      address: loc.address_line || '',
      city: loc.city || 'Kanpur',
      state: loc.state || 'Uttar Pradesh',
      pincode: loc.pincode || '',
      delivery_instructions: loc.delivery_instructions || current.delivery_instructions,
    }));
    setCheckoutCoords({
      latitude: loc.latitude || '',
      longitude: loc.longitude || '',
    });
  };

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
        syncCheckoutFromLocation(selectedLocation);
      } else if (addresses.length > 0) {
        const defaultAddress = addresses.find((item) => item.is_default) ?? addresses[0];
        if (defaultAddress) {
          applySavedAddress(defaultAddress);
        }
      }
      void refreshAddresses();
    }, 0);

    return () => clearTimeout(timer);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [checkoutVisible, selectedLocation, addresses, refreshAddresses]);

  function updateForm<K extends keyof CheckoutForm>(field: K, value: CheckoutForm[K]) {
    idempotencyKeyRef.current = '';
    if (field === 'address') {
      checkoutSummaryCustomizedRef.current = String(value || '').trim().length > 0;
    }
    setForm((current) => ({ ...current, [field]: value }));
    if (field !== 'delivery_instructions' && field !== 'address_label') {
      setSelectedAddressId(null);
    }
  }

  function applySavedAddress(address: CustomerAddressRecord) {
    idempotencyKeyRef.current = '';
    setSelectedAddressId(address.id);
    const combinedAddress = address.landmark
      ? `${address.address_line}, ${address.landmark}`
      : address.address_line;
    checkoutSummaryCustomizedRef.current = Boolean(combinedAddress.trim());

    setForm({
      address_label: toCheckoutType(address.address_type_display || address.label),
      full_name: address.full_name,
      phone: address.phone.replace(/\D/g, '').slice(0, 10),
      house_flat_number: address.house_flat_number || '',
      floor_number: address.floor_number || '',
      building_street: address.building_street || '',
      area_locality: address.area_locality || '',
      address: combinedAddress.slice(0, 255),
      city: address.city,
      state: address.state,
      pincode: address.pincode,
      delivery_instructions: address.delivery_instructions || '',
    });
    setCheckoutCoords({
      latitude: address.latitude ?? '',
      longitude: address.longitude ?? '',
    });
  }

  function applySelectedDeliveryLocation(loc: SelectedDeliveryLocation) {
    idempotencyKeyRef.current = '';
    syncCheckoutFromLocation(loc);
  }

  function handleProceedToCheckout() {
    if (!cartLoaded || cart.length === 0) {
      showToast('Empty Cart', 'Please add products before proceeding to checkout.', 'info');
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

  function composedCheckoutAddress(): string {
    const manual = form.address.trim();
    const floorPart = form.floor_number.trim()
      ? form.floor_number.toLowerCase().includes('floor')
        ? form.floor_number.trim()
        : `Floor ${form.floor_number.trim()}`
      : '';
    const structured = [
      form.house_flat_number.trim(),
      floorPart,
      form.building_street.trim(),
      form.area_locality.trim(),
    ]
      .filter(Boolean)
      .join(', ');
    if (checkoutSummaryCustomizedRef.current && manual) {
      return manual.slice(0, 255);
    }
    if (structured) {
      return structured.slice(0, 255);
    }
    return manual.slice(0, 255);
  }

  function validateCheckout(): boolean {
    const name = form.full_name.trim();
    const phone = form.phone.replace(/\D/g, '');
    const address = composedCheckoutAddress();
    const city = form.city.trim();
    const state = form.state.trim();
    const pincode = form.pincode.trim();

    if (!name || !phone || !address || !city || !state || !pincode) {
      showDialog({
        title: 'Missing Details',
        message: 'Please fill in receiver name, mobile, house/street/area address, city, state, and PIN code.',
        tone: 'warning',
      });
      return false;
    }

    if (name.length > 150) {
      showDialog({
        title: 'Invalid Name',
        message: 'Name must be 150 characters or fewer.',
        tone: 'warning',
      });
      return false;
    }

    if (!/^[6-9]\d{9}$/.test(phone)) {
      showDialog({
        title: 'Invalid Phone Number',
        message: 'Please enter a valid 10-digit Indian mobile number.',
        tone: 'warning',
      });
      return false;
    }

    if (!/^\d{6}$/.test(pincode)) {
      showDialog({
        title: 'Invalid PIN Code',
        message: 'Please enter a valid 6-digit PIN code.',
        tone: 'warning',
      });
      return false;
    }

    if (riderTip < 0 || riderTip > 500) {
      showDialog({
        title: 'Invalid Tip',
        message: 'Rider tip must be between ₹0 and ₹500.',
        tone: 'warning',
      });
      return false;
    }

    return true;
  }

  async function handlePickDoorPhoto(source: DoorPhotoSource = 'gallery') {
    if (uploadingPhoto || submitting) return;
    try {
      const picked = await pickDoorPhoto(source);
      if (!picked) return;
      setUploadingPhoto(true);
      const authToken = await getAuthToken();
      const staged = await uploadStagedDoorPhoto(picked, {
        replaceToken: buildingPhotoToken || undefined,
        authToken: authToken ?? undefined,
      });
      setBuildingPhotoToken(staged.token);
      setBuildingPhotoPreviewUrl(picked.uri || staged.previewUrl);
      showToast('Photo Uploaded', 'Door photo attached for faster delivery.', 'success');
    } catch (err) {
      showDialog({
        title: 'Photo Upload',
        message: err instanceof Error ? err.message : 'Could not attach door photo.',
        tone: 'warning',
      });
    } finally {
      setUploadingPhoto(false);
    }
  }

  async function handleRemoveDoorPhoto() {
    if (uploadingPhoto || submitting) return;
    const tokenToDelete = buildingPhotoToken;
    setBuildingPhotoToken('');
    setBuildingPhotoPreviewUrl('');
    if (tokenToDelete) {
      const authToken = await getAuthToken();
      void removeStagedDoorPhoto(tokenToDelete, authToken ?? undefined).catch(() => undefined);
    }
  }

  function handleContinueCheckout() {
    if (submitting) return;
    if (!validateCheckout()) return;

    if (!cartLoaded || cart.length === 0) {
      showToast('Empty Cart', 'Please add products before proceeding to checkout.', 'info');
      return;
    }

    const coordsPinned = hasValidCoords(
      checkoutCoords.latitude,
      checkoutCoords.longitude
    );
    const hasPinnedAddressRef = selectedAddressId !== null && coordsPinned;

    if (!coordsPinned && !hasPinnedAddressRef) {
      showDialog({
        title: 'Delivery Pin Required',
        message: 'Please select your delivery location pin to verify 10 km Kanpur delivery eligibility.',
        tone: 'info',
        buttons: [
          { text: 'Cancel', style: 'cancel' },
          { text: 'Select Location', onPress: openLocationPickerFromCheckout },
        ],
      });
      return;
    }

    setConfirmModalVisible(true);
  }

  async function executePlaceCodOrder() {
    if (submitting) return;
    setConfirmModalVisible(false);

    const token = await getAuthToken();
    const coordsPinned = hasValidCoords(
      checkoutCoords.latitude,
      checkoutCoords.longitude
    );
    if (!idempotencyKeyRef.current) {
      idempotencyKeyRef.current = `tc_mob_${Date.now()}_${Math.random().toString(36).slice(2, 10)}`;
    }

    const orderItems = cart.map((item) => ({
      product_id: item.id,
      ...(item.variant_id ? { variant_id: item.variant_id } : {}),
      quantity: item.quantity,
    }));

    setSubmitting(true);

    try {
      const payload = {
        address_label: form.address_label,
        full_name: form.full_name.trim(),
        phone: form.phone.replace(/\D/g, ''),
        house_flat_number: form.house_flat_number.trim(),
        floor_number: form.floor_number.trim(),
        building_street: form.building_street.trim(),
        area_locality: form.area_locality.trim(),
        address: composedCheckoutAddress(),
        city: form.city.trim(),
        state: form.state.trim(),
        pincode: form.pincode.trim(),
        delivery_instructions: form.delivery_instructions.trim(),
        rider_tip: riderTip.toFixed(2),
        ...(buildingPhotoToken ? { building_photo_token: buildingPhotoToken } : {}),
        idempotency_key: idempotencyKeyRef.current,
        payment_method: 'COD',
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
      let result: any = null;
      try {
        result = responseText ? JSON.parse(responseText) : null;
      } catch {
        throw new Error(
          'Unexpected server response. Please check your order history before trying again.'
        );
      }

      if (token && response.status === 401) {
        showDialog({
          title: 'Session Expired',
          message: 'Your login session has expired. Please sign in again to place your order. Your cart is safe.',
          tone: 'warning',
        });
        return;
      }

      if (!response.ok) {
        const msg =
          typeof result?.error === 'string'
            ? result.error
            : typeof result?.message === 'string'
              ? result.message
              : `Could not place order (Server ${response.status}).`;
        throw new Error(msg);
      }

      if (result?.success !== true || !result?.order_id) {
        throw new Error(
          'Order confirmation was not received from the server. Please check your order history before retrying.'
        );
      }

      idempotencyKeyRef.current = '';
      const orderId = result.order_id;
      const serverTotal = result.total_amount ?? result.total;
      const serverItemTotal = result.item_total ?? result.subtotal;
      const serverTip = Number(result.rider_tip ?? riderTip);
      const serverDiscount = Number(result.discount_amount ?? 0);
      const serverCouponCode =
        typeof result.coupon_code === 'string' ? result.coupon_code : '';

      await replaceCartEmpty();
      setCouponInput('');
      setRiderTip(0);
      setCustomTipSelected(false);
      setCustomTipInput('');
      setBuildingPhotoToken('');
      setBuildingPhotoPreviewUrl('');
      void refreshNotifications();

      closeCheckout();
      setForm(EMPTY_FORM);
      setCheckoutCoords(EMPTY_COORDS);
      setSelectedAddressId(null);

      const discountLine =
        serverDiscount > 0
          ? `Discount${serverCouponCode ? ` (${serverCouponCode})` : ''}: -${formatPrice(serverDiscount)}`
          : undefined;

      const rawEta = result.eta;
      const etaTimeText =
        typeof rawEta === 'string'
          ? rawEta.trim()
          : rawEta && typeof rawEta === 'object' && typeof rawEta.time === 'string'
            ? rawEta.time.trim()
            : 'Within 30-45 mins';
      const etaSubText =
        rawEta && typeof rawEta === 'object' && typeof rawEta.sub === 'string'
          ? rawEta.sub.trim()
          : undefined;
      const rawStep = result.step_info;
      const stepLabel =
        typeof rawStep?.stage_title === 'string' && rawStep.stage_title.trim()
          ? rawStep.stage_title.trim()
          : rawStep && typeof rawStep.status_label === 'string' && rawStep.status_label.trim()
            ? typeof rawStep.step_num === 'number'
              ? `Stage ${rawStep.step_num} of ${rawStep.total_steps || 6} • ${rawStep.status_label.trim()}`
              : rawStep.status_label.trim()
            : 'Stage 1 of 6 • Order Received';

      setOrderSuccessInfo({
        orderId,
        amountText: formatPrice(Number(serverTotal ?? 0)),
        itemTotalText: serverItemTotal ? formatPrice(Number(serverItemTotal)) : undefined,
        tipText: serverTip > 0 ? formatPrice(serverTip) : undefined,
        addressText:
          typeof result.delivery_address === 'string' && result.delivery_address.trim()
            ? result.delivery_address.trim()
            : `${payload.address}, ${payload.city} - ${payload.pincode}`,
        etaText: etaTimeText || 'Within 30-45 mins',
        etaSubText: etaSubText || undefined,
        stepLabel,
        paymentStatus: 'Cash on Delivery (Pay on Delivery)',
        discountLine,
        noteLine:
          typeof result.message === 'string' && result.message.trim()
            ? result.message.trim()
            : undefined,
      });
    } catch (error) {
      const errorMessage =
        error instanceof Error ? error.message : 'Network error. Please try again.';
      showDialog({
        title: 'Checkout Failed',
        message: errorMessage,
        tone: 'error',
      });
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
        <View
          style={[
            styles.modalSafeArea,
            {
              paddingTop: insets.top,
              paddingBottom: insets.bottom,
              paddingLeft: insets.left,
              paddingRight: insets.right,
            },
          ]}
        >
          <View style={styles.modalHeader}>
            <View style={[styles.modalHeaderInner, { maxWidth: layout.readingMaxWidth }]}>
              <View style={styles.modalTitleRow}>
                <Text style={styles.modalTitle}>Your Cart</Text>
                {cartLoading && cartLoaded ? (
                  <ActivityIndicator size="small" color="#F97316" />
                ) : null}
              </View>
              <Pressable onPress={closeCart} hitSlop={8}>
                <Text style={styles.closeButton}>✕</Text>
              </Pressable>
            </View>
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
            <ActivityIndicator size="large" color="#F97316" style={styles.modalLoader} />
          ) : cart.length === 0 ? (
            <View style={styles.emptyCart}>
              <Text style={styles.emptyCartEmoji}>🛒</Text>
              <Text style={styles.emptyCartTitle}>
                {cartError ? 'Could not load cart' : 'Your cart is empty'}
              </Text>
              <Text style={styles.emptyCartText}>
                {cartError || 'Add products to your cart and continue shopping.'}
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
                contentContainerStyle={[
                  styles.cartList,
                  {
                    maxWidth: layout.readingMaxWidth,
                    width: '100%',
                    alignSelf: 'center',
                  },
                ]}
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
                <View style={[styles.cartSummaryInner, { maxWidth: layout.readingMaxWidth }]}>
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
              </View>
            </>
          )}
        </View>
      </Modal>

      <Modal
        visible={checkoutVisible}
        animationType="slide"
        presentationStyle="pageSheet"
        onRequestClose={() => {
          if (!submitting) closeCheckout();
        }}
      >
        <View
          style={[
            styles.modalSafeArea,
            {
              paddingTop: insets.top,
              paddingBottom: insets.bottom,
              paddingLeft: insets.left,
              paddingRight: insets.right,
            },
          ]}
        >
          <KeyboardAvoidingView
            style={styles.flex}
            behavior={Platform.OS === 'ios' ? 'padding' : 'height'}
          >
            <View style={styles.modalHeader}>
              <View style={[styles.modalHeaderInner, { maxWidth: layout.readingMaxWidth }]}>
                <Text style={styles.modalTitle}>Delivery Details</Text>
                <Pressable
                  onPress={() => {
                    if (!submitting) closeCheckout();
                  }}
                  hitSlop={8}
                >
                  <Text style={styles.closeButton}>✕</Text>
                </Pressable>
              </View>
            </View>

            <ScrollView
              ref={checkoutScrollRef}
              keyboardShouldPersistTaps="handled"
              keyboardDismissMode="interactive"
              showsVerticalScrollIndicator
              contentContainerStyle={[
                styles.checkoutContent,
                {
                  maxWidth: layout.readingMaxWidth,
                  width: '100%',
                  alignSelf: 'center',
                  paddingBottom: Math.max(
                    40,
                    insets.bottom + keyboardHeight + 28
                  ),
                },
              ]}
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
                  <ActivityIndicator size="small" color="#F97316" />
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
                      ? 'Select a delivery location pin below and fill in your details for guest checkout.'
                      : 'No saved addresses yet. Select a delivery location pin below and enter your details.'}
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

              <Text style={styles.fieldLabel}>Address Type</Text>
              <View style={styles.chipRow}>
                {(['House', 'Office', 'Other'] as const).map((t) => {
                  const active = form.address_label === t;
                  return (
                    <Pressable
                      key={t}
                      style={[styles.typeChip, active && styles.typeChipActive]}
                      onPress={() => updateForm('address_label', t)}
                    >
                      <Text style={[styles.typeChipText, active && styles.typeChipTextActive]}>
                        {t === 'House' ? '🏠 House' : t === 'Office' ? '🏢 Office' : '📍 Other'}
                      </Text>
                    </Pressable>
                  );
                })}
              </View>

              <Text style={styles.fieldLabel}>Receiver Full Name *</Text>
              <TextInput
                style={styles.fieldInput}
                value={form.full_name}
                onChangeText={(value) => updateForm('full_name', value)}
                placeholder="Receiver's full name"
                maxLength={100}
              />

              <Text style={styles.fieldLabel}>10-Digit Mobile Number *</Text>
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

              <View style={styles.rowTwoCol}>
                <View style={styles.halfField}>
                  <Text style={styles.fieldLabel}>House / Flat No. *</Text>
                  <TextInput
                    style={styles.fieldInput}
                    value={form.house_flat_number}
                    onChangeText={(value) => updateForm('house_flat_number', value)}
                    placeholder="e.g. 117/426 O Block"
                    maxLength={120}
                  />
                </View>
                <View style={styles.halfField}>
                  <Text style={styles.fieldLabel}>Floor Number</Text>
                  <TextInput
                    style={styles.fieldInput}
                    value={form.floor_number}
                    onChangeText={(value) => updateForm('floor_number', value)}
                    placeholder="e.g. 1st Floor"
                    maxLength={60}
                  />
                </View>
              </View>

              <View onLayout={(e) => registerFieldY('building_street', e.nativeEvent.layout.y)}>
                <Text style={styles.fieldLabel}>Building / Street (Recommended)</Text>
                <TextInput
                  style={styles.fieldInput}
                  value={form.building_street}
                  onFocus={() => scrollToField(checkoutScrollRef, 'building_street', 18)}
                  onChangeText={(value) => updateForm('building_street', value)}
                  placeholder="Apartment, street, or landmark"
                  maxLength={180}
                />
              </View>

              <View onLayout={(e) => registerFieldY('area_locality', e.nativeEvent.layout.y)}>
                <Text style={styles.fieldLabel}>Area / Locality *</Text>
                <TextInput
                  style={styles.fieldInput}
                  value={form.area_locality}
                  onFocus={() => scrollToField(checkoutScrollRef, 'area_locality', 18)}
                  onChangeText={(value) => updateForm('area_locality', value)}
                  placeholder="e.g. Geeta Nagar, Kakadeo"
                  maxLength={180}
                />
              </View>

              <View onLayout={(e) => registerFieldY('address', e.nativeEvent.layout.y)}>
                <Text style={styles.fieldLabel}>Full Address Summary *</Text>
                <TextInput
                  style={[styles.fieldInput, styles.addressInput]}
                  value={form.address}
                  onFocus={() => scrollToField(checkoutScrollRef, 'address', 18)}
                  onChangeText={(value) => updateForm('address', value)}
                  placeholder="Auto-composed if left blank, or type custom summary"
                  multiline
                  maxLength={255}
                />
              </View>

              <View
                style={styles.rowTwoCol}
                onLayout={(e) => registerFieldY('cityPin', e.nativeEvent.layout.y)}
              >
                <View style={styles.halfField}>
                  <Text style={styles.fieldLabel}>City *</Text>
                  <TextInput
                    style={styles.fieldInput}
                    value={form.city}
                    onFocus={() => scrollToField(checkoutScrollRef, 'cityPin', 18)}
                    onChangeText={(value) => updateForm('city', value)}
                    placeholder="City"
                    maxLength={100}
                  />
                </View>
                <View style={styles.halfField}>
                  <Text style={styles.fieldLabel}>Pincode *</Text>
                  <TextInput
                    style={styles.fieldInput}
                    value={form.pincode}
                    onFocus={() => scrollToField(checkoutScrollRef, 'cityPin', 18)}
                    onChangeText={(value) =>
                      updateForm('pincode', value.replace(/\D/g, '').slice(0, 6))
                    }
                    placeholder="6-digit pincode"
                    keyboardType="number-pad"
                    maxLength={6}
                  />
                </View>
              </View>

              <View onLayout={(e) => registerFieldY('state', e.nativeEvent.layout.y)}>
                <Text style={styles.fieldLabel}>State *</Text>
                <TextInput
                  style={styles.fieldInput}
                  value={form.state}
                  onFocus={() => scrollToField(checkoutScrollRef, 'state', 18)}
                  onChangeText={(value) => updateForm('state', value)}
                  placeholder="State"
                  maxLength={100}
                />
              </View>

              <Text style={styles.fieldLabel}>Delivery Instructions (Optional)</Text>
              <View style={styles.chipRow}>
                {INSTRUCTION_CHIPS.map((instr) => {
                  const selected = form.delivery_instructions
                    .toLowerCase()
                    .includes(instr.toLowerCase());
                  return (
                    <Pressable
                      key={instr}
                      style={[styles.instrChip, selected && styles.instrChipActive]}
                      onPress={() => {
                        const existing = form.delivery_instructions
                          .split(';')
                          .map((s) => s.trim())
                          .filter(Boolean);
                        const idx = existing.findIndex(
                          (item) => item.toLowerCase() === instr.toLowerCase()
                        );
                        if (idx >= 0) existing.splice(idx, 1);
                        else existing.push(instr);
                        updateForm('delivery_instructions', existing.join('; ').slice(0, 250));
                      }}
                    >
                      <Text
                        style={[
                          styles.instrChipText,
                          selected && styles.instrChipTextActive,
                        ]}
                      >
                        {instr}
                      </Text>
                    </Pressable>
                  );
                })}
              </View>
              <View
                onLayout={(e) =>
                  registerFieldY('delivery_instructions', e.nativeEvent.layout.y)
                }
              >
                <TextInput
                  style={styles.fieldInput}
                  value={form.delivery_instructions}
                  onFocus={() =>
                    scrollToField(checkoutScrollRef, 'delivery_instructions', 24)
                  }
                  onChangeText={(value) => updateForm('delivery_instructions', value)}
                  placeholder="Any custom instructions for rider..."
                  maxLength={250}
                />
              </View>

              {/* Optional Door / Building Photo */}
              <View style={styles.doorPhotoCard}>
                <View style={styles.doorPhotoHeader}>
                  <View style={{ flex: 1 }}>
                    <Text style={styles.doorPhotoTitle}>📷 Door / Building Photo (Optional)</Text>
                    <Text style={styles.doorPhotoSub}>
                      Helps your rider find your doorstep faster. Auto-deleted after delivery.
                    </Text>
                  </View>
                </View>

                <View style={styles.doorPhotoActionsRow}>
                  {Platform.OS !== 'web' ? (
                    <>
                      <Pressable
                        style={[styles.doorPhotoPickBtn, (uploadingPhoto || submitting) && styles.disabledButton]}
                        disabled={uploadingPhoto || submitting}
                        onPress={() => void handlePickDoorPhoto('gallery')}
                      >
                        <Text style={styles.doorPhotoPickText}>
                          {uploadingPhoto ? 'Uploading...' : '🖼️ Gallery'}
                        </Text>
                      </Pressable>
                      <Pressable
                        style={[styles.doorPhotoPickBtn, (uploadingPhoto || submitting) && styles.disabledButton]}
                        disabled={uploadingPhoto || submitting}
                        onPress={() => void handlePickDoorPhoto('camera')}
                      >
                        <Text style={styles.doorPhotoPickText}>
                          {uploadingPhoto ? 'Uploading...' : '📷 Camera'}
                        </Text>
                      </Pressable>
                    </>
                  ) : (
                    <Pressable
                      style={[styles.doorPhotoPickBtn, (uploadingPhoto || submitting) && styles.disabledButton]}
                      disabled={uploadingPhoto || submitting}
                      onPress={() => void handlePickDoorPhoto('gallery')}
                    >
                      <Text style={styles.doorPhotoPickText}>
                        {uploadingPhoto
                          ? 'Uploading...'
                          : buildingPhotoToken
                            ? 'Change Photo'
                            : 'Upload Photo'}
                      </Text>
                    </Pressable>
                  )}
                </View>

                {buildingPhotoPreviewUrl ? (
                  <View style={styles.doorPreviewRow}>
                    <Image
                      source={{ uri: buildingPhotoPreviewUrl }}
                      style={styles.doorPreviewImg}
                      contentFit="cover"
                    />
                    <View style={{ flex: 1, gap: 4 }}>
                      <Text style={styles.doorPreviewReady}>Photo attached for rider</Text>
                      <Pressable onPress={() => void handleRemoveDoorPhoto()}>
                        <Text style={styles.doorRemoveText}>Remove Photo</Text>
                      </Pressable>
                    </View>
                  </View>
                ) : null}
              </View>

              {/* Rider Tip Section */}
              <View style={styles.tipCard}>
                <View style={styles.tipHeaderRow}>
                  <Text style={styles.tipTitle}>🙏 Tip Your Delivery Partner</Text>
                  <Text style={styles.tipSubtitle}>100% goes to your rider</Text>
                </View>
                <View style={styles.chipRow}>
                  {TIP_OPTIONS.map((amt) => {
                    const active = !customTipSelected && riderTip === amt;
                    return (
                      <Pressable
                        key={amt}
                        style={[styles.tipChip, active && styles.tipChipActive]}
                        onPress={() => {
                          setCustomTipSelected(false);
                          setRiderTip(amt);
                        }}
                      >
                        <Text style={[styles.tipChipText, active && styles.tipChipTextActive]}>
                          {amt === 0 ? 'No Tip' : `₹${amt}`}
                        </Text>
                      </Pressable>
                    );
                  })}
                  <Pressable
                    style={[styles.tipChip, customTipSelected && styles.tipChipActive]}
                    onPress={() => {
                      setCustomTipSelected(true);
                      const parsed = Number(customTipInput || 0);
                      setRiderTip(
                        Number.isFinite(parsed) && parsed >= 0 && parsed <= 500
                          ? parsed
                          : 0
                      );
                    }}
                  >
                    <Text
                      style={[
                        styles.tipChipText,
                        customTipSelected && styles.tipChipTextActive,
                      ]}
                    >
                      Custom
                    </Text>
                  </Pressable>
                </View>
                {customTipSelected ? (
                  <TextInput
                    style={[styles.fieldInput, { marginTop: 8 }]}
                    value={customTipInput}
                    onChangeText={(val) => {
                      const clean = val.replace(/[^0-9]/g, '');
                      setCustomTipInput(clean);
                      const n = Number(clean || 0);
                      setRiderTip(n > 500 ? 500 : n);
                    }}
                    placeholder="Enter custom tip (max ₹500)"
                    keyboardType="number-pad"
                    maxLength={3}
                  />
                ) : null}
              </View>

              <Text style={styles.fieldLabel}>Payment Options</Text>

              <View style={[styles.paymentOption, styles.paymentOptionActive]}>
                <View style={styles.payRowBetween}>
                  <Text style={styles.paymentOptionText}>
                    ◉ 💵 Cash on Delivery (COD)
                  </Text>
                  <Text style={styles.payActiveBadge}>ACTIVE</Text>
                </View>
              </View>

              {[
                '📱 UPI (GPay / PhonePe / Paytm)',
                '💳 Credit & Debit Cards',
                '👛 Wallets & Netbanking',
              ].map((label) => (
                <View
                  key={label}
                  style={[styles.paymentOption, styles.paymentOptionDisabled]}
                >
                  <View style={styles.payRowBetween}>
                    <Text style={styles.paymentOptionDisabledText}>○ {label}</Text>
                    <Text style={styles.paySoonBadge}>Coming Soon</Text>
                  </View>
                </View>
              ))}

              <View
                style={styles.couponBox}
                onLayout={(e) => registerFieldY('couponBox', e.nativeEvent.layout.y)}
              >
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
                    onFocus={() => scrollToField(checkoutScrollRef, 'couponBox', 20)}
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
                  <Text style={styles.summaryLabel}>Item Total</Text>
                  <Text style={styles.summaryValue}>{formatPrice(subtotal)}</Text>
                </View>

                <View style={styles.summaryRow}>
                  <Text style={styles.summaryLabel}>GST &amp; Taxes</Text>
                  <Text style={styles.summaryValue}>₹0.00</Text>
                </View>

                <View style={styles.summaryRow}>
                  <Text style={styles.summaryLabel}>Delivery Fee</Text>
                  <Text style={styles.discountValue}>FREE (₹0.00)</Text>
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

                {riderTip > 0 ? (
                  <View style={styles.summaryRow}>
                    <Text style={styles.summaryLabel}>Rider Tip</Text>
                    <Text style={styles.summaryValue}>{formatPrice(riderTip)}</Text>
                  </View>
                ) : null}

                <View style={[styles.checkoutTotal, styles.checkoutTotalTight]}>
                  <Text style={styles.summaryLabel}>Total Payable (COD)</Text>
                  <Text style={styles.summaryTotal}>{formatPrice(payableTotalWithTip)}</Text>
                </View>
              </View>

              <Pressable
                style={[styles.primaryButton, submitting && styles.disabledButton]}
                disabled={submitting}
                onPress={handleContinueCheckout}
              >
                <Text style={styles.primaryButtonText}>
                  {submitting
                    ? 'Placing Order...'
                    : `Review & Place COD Order (${formatPrice(payableTotalWithTip)})`}
                </Text>
              </Pressable>

              <Text style={styles.checkoutDisclaimer}>
                Server verifies stock, delivery zone, coupon &amp; bill before confirming your COD order.
              </Text>
            </ScrollView>
          </KeyboardAvoidingView>
        </View>
      </Modal>

      <Modal
        visible={confirmModalVisible}
        transparent
        animationType="fade"
        onRequestClose={() => setConfirmModalVisible(false)}
      >
        <View
          style={[
            styles.confirmBackdrop,
            {
              paddingTop: Math.max(18, insets.top),
              paddingBottom: Math.max(18, insets.bottom),
              paddingLeft: Math.max(18, insets.left),
              paddingRight: Math.max(18, insets.right),
            },
          ]}
        >
          <View
            style={[
              styles.confirmCard,
              {
                maxWidth: layout.authMaxWidth,
                maxHeight: Math.round(layout.height * 0.88),
              },
            ]}
          >
            <ScrollView showsVerticalScrollIndicator={false} bounces={false}>
              <Text style={styles.confirmBadge}>CONFIRM DELIVERY DETAILS</Text>
              <Text style={styles.confirmTitle}>
                Delivering to {form.address_label}
              </Text>
              <Text style={styles.confirmAddrText}>
                {composedCheckoutAddress()}, {form.city.trim()}, {form.state.trim()} - {form.pincode.trim()}
              </Text>
              <Text style={styles.confirmMeta}>
                {form.full_name.trim()} • +91 {form.phone.replace(/\D/g, '')}
              </Text>
              {form.delivery_instructions.trim() ? (
                <Text style={styles.confirmInstr}>
                  Instructions: {form.delivery_instructions.trim()}
                </Text>
              ) : null}
              <View style={styles.confirmBillRow}>
                <Text style={styles.summaryLabel}>To Pay (Cash on Delivery)</Text>
                <Text style={styles.summaryTotal}>{formatPrice(payableTotalWithTip)}</Text>
              </View>
              <View style={styles.confirmActionsRow}>
                <Pressable
                  style={styles.confirmEditBtn}
                  onPress={() => setConfirmModalVisible(false)}
                >
                  <Text style={styles.confirmEditBtnText}>Edit Details</Text>
                </Pressable>
                <Pressable
                  style={styles.confirmPlaceBtn}
                  onPress={() => void executePlaceCodOrder()}
                >
                  <Text style={styles.confirmPlaceBtnText}>Confirm &amp; Place</Text>
                </Pressable>
              </View>
            </ScrollView>
          </View>
        </View>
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

      <OrderSuccessModal
        info={orderSuccessInfo}
        onViewOrder={() => {
          const idStr = orderSuccessInfo ? String(orderSuccessInfo.orderId) : '';
          setOrderSuccessInfo(null);
          if (idStr) {
            router.push({
              pathname: '/orders',
              params: { orderId: idStr },
            });
          } else {
            router.push('/orders');
          }
        }}
        onContinueShopping={() => setOrderSuccessInfo(null)}
      />

      <BrandedDialogModal dialog={dialogState} onClose={closeDialog} />

      <BrandedToast toast={toastState} onDismiss={dismissToast} />
    </>
  );
}

const styles = StyleSheet.create({
  flex: { flex: 1 },
  modalSafeArea: {
    flex: 1,
    backgroundColor: '#F8FAFC',
  },
  modalHeader: {
    paddingHorizontal: 18,
    paddingVertical: 14,
    backgroundColor: '#FFFFFF',
    borderBottomWidth: 1,
    borderBottomColor: '#F3E5EC',
    alignItems: 'center',
  },
  modalHeaderInner: {
    width: '100%',
    flexDirection: 'row',
    alignItems: 'center',
    justifyContent: 'space-between',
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
    color: '#0F2544',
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
    backgroundColor: '#FFF7ED',
    borderRadius: 12,
    paddingHorizontal: 18,
    paddingVertical: 10,
    marginBottom: 12,
  },
  retryButtonText: {
    color: '#0F2544',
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
    color: '#0F2544',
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
    backgroundColor: '#FFF7ED',
    borderWidth: 1,
    borderColor: '#FED7AA',
    alignItems: 'center',
    justifyContent: 'center',
  },
  quantityButtonText: {
    fontSize: 16,
    fontWeight: '800',
    color: '#0F2544',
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
    alignItems: 'center',
  },
  cartSummaryInner: {
    width: '100%',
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
    backgroundColor: '#F97316',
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
    color: '#F97316',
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
    borderColor: '#F97316',
    backgroundColor: '#F8FAFC',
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
    color: '#F97316',
  },
  defaultAddressBadge: {
    alignSelf: 'flex-start',
    marginTop: 4,
    marginBottom: 4,
    backgroundColor: '#FFF7ED',
    color: '#0F2544',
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
    color: '#F97316',
  },
  checkoutPinBox: {
    backgroundColor: '#FFFFFF',
    borderWidth: 1,
    borderColor: '#FED7AA',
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
    color: '#0F2544',
  },
  checkoutPinCoords: {
    fontSize: 11.5,
    color: '#6B7280',
    marginTop: 2,
  },
  checkoutPinBtn: {
    backgroundColor: '#0F2544',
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
    minWidth: 0,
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
    borderColor: '#F97316',
    backgroundColor: '#F8FAFC',
  },
  paymentOptionText: {
    fontSize: 14,
    fontWeight: '700',
    color: '#1F2937',
  },
  couponBox: {
    marginTop: 18,
    padding: 13,
    backgroundColor: '#FFF7ED',
    borderWidth: 1,
    borderStyle: 'dashed',
    borderColor: '#F97316',
    borderRadius: 13,
  },
  couponTitle: {
    fontSize: 13,
    fontWeight: '800',
    color: '#0F2544',
    marginBottom: 8,
  },
  welcomeCouponPill: {
    backgroundColor: '#FFFFFF',
    borderWidth: 1,
    borderColor: '#FED7AA',
    borderRadius: 9,
    paddingHorizontal: 10,
    paddingVertical: 7,
    marginBottom: 9,
  },
  welcomeCouponPillText: {
    color: '#0F2544',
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
    backgroundColor: '#0F2544',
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
    backgroundColor: '#F8FAFC',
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
  chipRow: {
    flexDirection: 'row',
    flexWrap: 'wrap',
    gap: 8,
    marginTop: 6,
  },
  typeChip: {
    borderWidth: 1,
    borderColor: '#CBD5E1',
    backgroundColor: '#F8FAFC',
    borderRadius: 999,
    paddingHorizontal: 14,
    paddingVertical: 7,
  },
  typeChipActive: {
    backgroundColor: '#0F2544',
    borderColor: '#0F2544',
  },
  typeChipText: {
    color: '#0F2544',
    fontSize: 12.5,
    fontWeight: '700',
  },
  typeChipTextActive: {
    color: '#FFFFFF',
  },
  rowTwoCol: {
    flexDirection: 'row',
    flexWrap: 'wrap',
    gap: 10,
  },
  halfField: {
    flex: 1,
    minWidth: 126,
  },
  instrChip: {
    borderWidth: 1,
    borderColor: '#E2E8F0',
    backgroundColor: '#F8FAFC',
    borderRadius: 999,
    paddingHorizontal: 11,
    paddingVertical: 6,
  },
  instrChipActive: {
    backgroundColor: '#FFF7ED',
    borderColor: '#F97316',
  },
  instrChipText: {
    fontSize: 12,
    fontWeight: '600',
    color: '#334155',
  },
  instrChipTextActive: {
    color: '#C2410C',
    fontWeight: '800',
  },
  doorPhotoCard: {
    marginTop: 14,
    padding: 12,
    borderRadius: 12,
    borderWidth: 1,
    borderStyle: 'dashed',
    borderColor: '#FB923C',
    backgroundColor: '#FFF7ED',
  },
  doorPhotoHeader: {
    flexDirection: 'row',
    alignItems: 'center',
    gap: 10,
  },
  doorPhotoTitle: {
    fontSize: 13,
    fontWeight: '800',
    color: '#0F2544',
  },
  doorPhotoSub: {
    fontSize: 11.5,
    color: '#64748B',
    marginTop: 2,
  },
  doorPhotoActionsRow: {
    flexDirection: 'row',
    flexWrap: 'wrap',
    gap: 8,
    marginTop: 10,
  },
  doorPhotoPickBtn: {
    backgroundColor: '#FFFFFF',
    borderWidth: 1,
    borderColor: '#F97316',
    borderRadius: 9,
    paddingHorizontal: 12,
    paddingVertical: 7,
  },
  doorPhotoPickText: {
    fontSize: 12,
    fontWeight: '800',
    color: '#EA580C',
  },
  doorPreviewRow: {
    marginTop: 10,
    flexDirection: 'row',
    alignItems: 'center',
    gap: 10,
  },
  doorPreviewImg: {
    width: 56,
    height: 56,
    borderRadius: 10,
    borderWidth: 1,
    borderColor: '#FDBA74',
  },
  doorPreviewReady: {
    fontSize: 12,
    fontWeight: '700',
    color: '#15803D',
  },
  doorRemoveText: {
    fontSize: 12,
    fontWeight: '700',
    color: '#DC2626',
    textDecorationLine: 'underline',
  },
  tipCard: {
    marginTop: 14,
    padding: 12,
    borderRadius: 12,
    borderWidth: 1,
    borderColor: '#E2E8F0',
    backgroundColor: '#F8FAFC',
  },
  tipHeaderRow: {
    flexDirection: 'row',
    justifyContent: 'space-between',
    alignItems: 'center',
    marginBottom: 4,
  },
  tipTitle: {
    fontSize: 13,
    fontWeight: '800',
    color: '#0F2544',
  },
  tipSubtitle: {
    fontSize: 11,
    fontWeight: '700',
    color: '#EA580C',
  },
  tipChip: {
    borderWidth: 1,
    borderColor: '#CBD5E1',
    backgroundColor: '#FFFFFF',
    borderRadius: 9,
    paddingHorizontal: 12,
    paddingVertical: 6,
  },
  tipChipActive: {
    backgroundColor: '#FFF7ED',
    borderColor: '#F97316',
  },
  tipChipText: {
    fontSize: 12.5,
    fontWeight: '700',
    color: '#0F2544',
  },
  tipChipTextActive: {
    color: '#C2410C',
  },
  payRowBetween: {
    flexDirection: 'row',
    justifyContent: 'space-between',
    alignItems: 'center',
  },
  paymentOptionDisabled: {
    opacity: 0.6,
    backgroundColor: '#F8FAFC',
  },
  paymentOptionDisabledText: {
    fontSize: 13.5,
    fontWeight: '600',
    color: '#475569',
  },
  payActiveBadge: {
    backgroundColor: '#16A34A',
    color: '#FFFFFF',
    fontSize: 10,
    fontWeight: '800',
    paddingHorizontal: 8,
    paddingVertical: 3,
    borderRadius: 999,
    overflow: 'hidden',
  },
  paySoonBadge: {
    backgroundColor: '#E2E8F0',
    color: '#475569',
    fontSize: 10,
    fontWeight: '800',
    paddingHorizontal: 8,
    paddingVertical: 3,
    borderRadius: 999,
    overflow: 'hidden',
  },
  confirmBackdrop: {
    flex: 1,
    backgroundColor: 'rgba(15, 37, 68, 0.72)',
    justifyContent: 'center',
    alignItems: 'center',
    padding: 18,
  },
  confirmCard: {
    width: '100%',
    maxWidth: 420,
    backgroundColor: '#FFFFFF',
    borderRadius: 20,
    padding: 20,
  },
  confirmBadge: {
    alignSelf: 'flex-start',
    backgroundColor: '#FFF7ED',
    color: '#EA580C',
    fontSize: 10.5,
    fontWeight: '800',
    paddingHorizontal: 10,
    paddingVertical: 4,
    borderRadius: 999,
    marginBottom: 8,
    overflow: 'hidden',
  },
  confirmTitle: {
    fontSize: 18,
    fontWeight: '900',
    color: '#0F2544',
    marginBottom: 8,
  },
  confirmAddrText: {
    fontSize: 13,
    color: '#1E293B',
    backgroundColor: '#F8FAFC',
    borderWidth: 1,
    borderColor: '#E2E8F0',
    borderRadius: 10,
    padding: 10,
    lineHeight: 19,
  },
  confirmMeta: {
    marginTop: 8,
    fontSize: 13,
    fontWeight: '700',
    color: '#0F2544',
  },
  confirmInstr: {
    marginTop: 6,
    fontSize: 12,
    color: '#C2410C',
    backgroundColor: '#FFF7ED',
    borderRadius: 8,
    padding: 7,
  },
  confirmBillRow: {
    marginTop: 12,
    paddingTop: 10,
    borderTopWidth: 1,
    borderTopColor: '#E2E8F0',
    flexDirection: 'row',
    justifyContent: 'space-between',
    alignItems: 'center',
  },
  confirmActionsRow: {
    flexDirection: 'row',
    gap: 10,
    marginTop: 16,
  },
  confirmEditBtn: {
    flex: 1,
    borderWidth: 1.5,
    borderColor: '#0F2544',
    borderRadius: 10,
    paddingVertical: 11,
    alignItems: 'center',
  },
  confirmEditBtnText: {
    color: '#0F2544',
    fontWeight: '800',
    fontSize: 13.5,
  },
  confirmPlaceBtn: {
    flex: 1.3,
    backgroundColor: '#F97316',
    borderRadius: 10,
    paddingVertical: 11,
    alignItems: 'center',
  },
  confirmPlaceBtnText: {
    color: '#FFFFFF',
    fontWeight: '900',
    fontSize: 13.5,
  },
});

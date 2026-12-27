import React, {
  createContext,
  useCallback,
  useContext,
  useEffect,
  useMemo,
  useRef,
  useState,
} from 'react';
import AsyncStorage from '@react-native-async-storage/async-storage';
import * as Haptics from 'expo-haptics';
import { router } from 'expo-router';

import {
  BrandDialogConfig,
  BrandToastState,
  BrandToastTone,
} from '@/components/branded-feedback';

import {
  addServerCartItem,
  applyCouponCode,
  ApplyCouponResponse,
  clearServerCart,
  deleteWishlistItem,
  fetchNotificationsFeed,
  fetchServerCart,
  fetchWishlist,
  markAllNotificationsRead,
  markNotificationRead,
  NotificationRecord,
  parseApiError,
  removeServerCartItem,
  ServerCartItemRecord,
  toggleWishlistItem,
  WishlistItemRecord,
} from '@/services/api';
import { getAuthToken } from '@/services/auth-storage';
import { playCartAddSound } from '@/utils/cart-sound';
import {
  CatalogProduct,
  Category,
  fetchCategories,
  fetchProducts,
  ProductVariant,
  resolveMediaUrl,
} from '@/services/catalog';
import {
  fetchHomepageData,
  HomepagePayload,
} from '@/services/homepage';
import {
  calculateDistanceKmToStore,
  createCustomerAddress,
  CustomerAddressPayload,
  CustomerAddressRecord,
  deleteCustomerAddress,
  fetchCustomerAddresses,
  getForegroundLocationPermissionStatus,
  hasValidCoords,
  isManualKanpurLocation,
  LocationSelectPayload,
  LocationSelectResponse,
  reverseGeocodeLocation,
  selectDeliveryLocation,
  SelectedDeliveryLocation,
  setDefaultCustomerAddress,
  STORE_COORDS,
  tryDeviceReverseGeocode,
  tryGetCurrentCoordinates,
  updateCustomerAddress,
} from '@/services/location';

const CART_STORAGE_KEY = '@tipsy_cart_saved_cart_v1';
const WISHLIST_STORAGE_KEY = '@tipsy_cart_saved_wishlist_v1';
const SELECTED_LOCATION_STORAGE_KEY = '@tipsy_cart_selected_location_v1';

export type CartItem = {
  key: string;
  id: number;
  variant_id: number | null;
  cart_item_id?: number | null;
  variant_title: string;
  name: string;
  description: string;
  category: string;
  subcategory: string;
  brand: string;
  image_url: string;
  price: number;
  stock: number;
  quantity: number;
};

export type PendingDetectedLocation = {
  city: string;
  state: string;
  pincode: string;
  address_line: string;
  latitude: string;
  longitude: string;
  notice?: string;
  isOutsideRadius?: boolean;
};

export type RefreshCartOptions = {
  mergeGuest?: boolean;
  throttleMs?: number;
};

type StoreContextValue = {
  categories: Category[];
  categoriesLoading: boolean;
  categoriesError: string;
  refreshCategories: () => Promise<void>;
  products: CatalogProduct[];
  productsLoading: boolean;
  productsError: string;
  refreshProducts: () => Promise<void>;
  homepage: HomepagePayload | null;
  homepageLoading: boolean;
  homepageError: string;
  refreshHomepage: () => Promise<void>;
  cart: CartItem[];
  cartLoaded: boolean;
  cartLoading: boolean;
  cartError: string;
  cartCount: number;
  cartSubtotal: number;
  appliedCoupon: ApplyCouponResponse | null;
  couponDiscountAmount: number;
  cartFinalTotal: number;
  couponApplying: boolean;
  couponError: string;
  applyCoupon: (rawCode: string) => Promise<boolean>;
  removeCoupon: () => void;
  refreshCart: (
    tokenOverride?: string,
    options?: RefreshCartOptions
  ) => Promise<void>;
  clearCartLocal: () => Promise<void>;
  addToCart: (
    product: CatalogProduct,
    variant?: ProductVariant | null,
    quantity?: number
  ) => boolean;
  changeQuantity: (productId: number, variantId: number | null, delta: number) => void;
  removeFromCart: (productId: number, variantId: number | null) => void;
  clearCart: (skipConfirm?: boolean) => void;
  replaceCartEmpty: () => Promise<void>;
  getProductInCartQty: (productId: number, variantId?: number | null) => number;
  wishlist: WishlistItemRecord[];
  wishlistLoaded: boolean;
  wishlistLoading: boolean;
  wishlistError: string;
  wishlistCount: number;
  wishlistAuthRequired: boolean;
  wishlistTogglingIds: Record<number, boolean>;
  refreshWishlist: (tokenOverride?: string) => Promise<void>;
  clearWishlistLocal: () => Promise<void>;
  toggleWishlist: (
    product: CatalogProduct,
    variant?: ProductVariant | null
  ) => Promise<boolean>;
  removeWishlistItem: (itemId: number) => Promise<void>;
  isWishlisted: (productId: number, variantId?: number | null) => boolean;
  addresses: CustomerAddressRecord[];
  addressesLoaded: boolean;
  addressesLoading: boolean;
  addressesError: string;
  addressesAuthRequired: boolean;
  selectedLocation: SelectedDeliveryLocation | null;
  locationSelecting: boolean;
  locationError: string;
  refreshAddresses: (tokenOverride?: string) => Promise<void>;
  clearAddressesLocal: () => Promise<void>;
  saveAddress: (
    payload: CustomerAddressPayload,
    editingId?: number | null
  ) => Promise<CustomerAddressRecord>;
  removeAddress: (addressId: number) => Promise<void>;
  makeDefaultAddress: (addressId: number) => Promise<CustomerAddressRecord>;
  selectLocationByAddress: (
    addr: CustomerAddressRecord
  ) => Promise<LocationSelectResponse>;
  selectLocationManual: (
    payload: Exclude<LocationSelectPayload, { address_id: number }>
  ) => Promise<LocationSelectResponse>;
  clearSelectedLocation: () => Promise<void>;
  notifications: NotificationRecord[];
  unreadNotificationCount: number;
  notificationsLoading: boolean;
  notificationsError: string;
  notificationsAuthRequired: boolean;
  refreshNotifications: (tokenOverride?: string) => Promise<void>;
  markNotificationAsRead: (notifId: number) => Promise<void>;
  markAllNotificationsAsRead: () => Promise<void>;
  clearNotificationsLocal: () => void;
  cartVisible: boolean;
  checkoutVisible: boolean;
  locationPickerVisible: boolean;
  reopenCheckoutAfterLocation: boolean;
  openCart: () => void;
  closeCart: () => void;
  openCheckout: () => void;
  closeCheckout: () => void;
  openLocationPicker: (opts?: { returnToCheckout?: boolean }) => void;
  closeLocationPicker: () => void;
  clearReopenCheckoutAfterLocation: () => void;
  splashDone: boolean;
  markSplashDone: () => void;
  pendingDetectedLocation: PendingDetectedLocation | null;
  clearPendingDetectedLocation: () => void;
  toastState: BrandToastState | null;
  dialogState: BrandDialogConfig | null;
  showToast: (
    title: string,
    message?: string,
    tone?: BrandToastTone,
    action?: { label: string; onPress: () => void }
  ) => void;
  dismissToast: () => void;
  showDialog: (config: BrandDialogConfig) => void;
  closeDialog: () => void;
};

const StoreContext = createContext<StoreContextValue | null>(null);

export function makeCartKey(productId: number, variantId: number | null): string {
  return `${productId}:${variantId ?? 'base'}`;
}

function mapServerItemToCartItem(
  record: ServerCartItemRecord,
  catalog: CatalogProduct[]
): CartItem | null {
  const productId = Number(record.product_id || record.id);
  if (!Number.isInteger(productId) || productId <= 0) {
    return null;
  }

  const variantId =
    record.variant_id != null && Number.isInteger(Number(record.variant_id))
      ? Number(record.variant_id)
      : null;
  const matchedProduct = catalog.find((p) => p.id === productId);
  const matchedVariant =
    variantId != null
      ? matchedProduct?.variants.find((v) => v.id === variantId) ?? null
      : null;

  const quantity = Math.max(1, Number(record.quantity) || 1);
  const parsedPrice = Number(record.price);
  const price =
    Number.isFinite(parsedPrice) && parsedPrice >= 0
      ? parsedPrice
      : matchedVariant?.price ?? matchedProduct?.price ?? 0;

  const stock = matchedVariant
    ? matchedVariant.stock
    : matchedProduct
      ? matchedProduct.stock
      : record.in_stock
        ? Math.max(quantity, 99)
        : 0;

  const rawCartItemId = Number(record.cart_item_id);
  const cartItemId =
    Number.isInteger(rawCartItemId) && rawCartItemId > 0 ? rawCartItemId : null;

  return {
    key: makeCartKey(productId, variantId),
    id: productId,
    variant_id: variantId,
    cart_item_id: cartItemId,
    variant_title:
      record.variant_title || matchedVariant?.title || record.variant_name || '',
    name: record.name || matchedProduct?.name || '',
    description: matchedProduct?.description ?? '',
    category: matchedProduct?.category ?? '',
    subcategory: matchedProduct?.subcategory ?? '',
    brand: matchedProduct?.brand ?? '',
    image_url:
      resolveMediaUrl(record.image_url) ||
      matchedVariant?.image_url ||
      matchedProduct?.image_url ||
      '',
    price,
    stock,
    quantity,
  };
}

async function mergeGuestCartWithServer(
  guestItems: CartItem[],
  token: string,
  catalog: CatalogProduct[]
): Promise<string> {
  if (guestItems.length === 0) {
    return '';
  }

  const currentServer = await fetchServerCart(token);
  const serverQtyMap = new Map<string, number>();
  const existingItems = Array.isArray(currentServer?.items) ? currentServer.items : [];
  for (const srvItem of existingItems) {
    const productId = Number(srvItem.product_id || srvItem.id);
    if (!Number.isInteger(productId) || productId <= 0) {
      continue;
    }
    const variantId =
      srvItem.variant_id != null && Number.isInteger(Number(srvItem.variant_id))
        ? Number(srvItem.variant_id)
        : null;
    const key = makeCartKey(productId, variantId);
    const qty = Math.max(0, Number(srvItem.quantity) || 0);
    serverQtyMap.set(key, (serverQtyMap.get(key) ?? 0) + qty);
  }

  const adjustmentNotes: string[] = [];

  for (const guestItem of guestItems) {
    const matchedProduct = catalog.find((p) => p.id === guestItem.id);
    const matchedVariant =
      guestItem.variant_id != null
        ? matchedProduct?.variants.find((v) => v.id === guestItem.variant_id) ?? null
        : null;

    if (
      matchedProduct &&
      (!matchedProduct.is_available ||
        (guestItem.variant_id != null && !matchedVariant?.is_available))
    ) {
      adjustmentNotes.push(`${guestItem.name} is currently out of stock.`);
      continue;
    }

    const availableStock = matchedVariant
      ? matchedVariant.stock
      : matchedProduct
        ? matchedProduct.stock
        : guestItem.stock;

    if (availableStock <= 0) {
      adjustmentNotes.push(`${guestItem.name} is currently out of stock.`);
      continue;
    }

    const existingServerQty = serverQtyMap.get(guestItem.key) ?? 0;
    const remainingCapacity = Math.max(0, availableStock - existingServerQty);
    const qtyToAdd = Math.min(guestItem.quantity, remainingCapacity);

    if (qtyToAdd <= 0) {
      adjustmentNotes.push(
        `${guestItem.name} is already at the maximum available quantity (${availableStock}) in your cart.`
      );
      continue;
    }

    try {
      await addServerCartItem(
        {
          product_id: guestItem.id,
          quantity: qtyToAdd,
          variant_id: guestItem.variant_id,
        },
        token
      );
      serverQtyMap.set(guestItem.key, existingServerQty + qtyToAdd);
      if (qtyToAdd < guestItem.quantity) {
        adjustmentNotes.push(
          `${guestItem.name} quantity was adjusted to match available stock (${availableStock}).`
        );
      }
    } catch (error) {
      const parsed = parseApiError(error, `Could not sync ${guestItem.name}.`);
      adjustmentNotes.push(parsed.message);
    }
  }

  return adjustmentNotes[0] ?? '';
}

export function StoreProvider({ children }: { children: React.ReactNode }) {
  const [categories, setCategories] = useState<Category[]>([]);
  const [categoriesLoading, setCategoriesLoading] = useState(true);
  const [categoriesError, setCategoriesError] = useState('');

  const [products, setProducts] = useState<CatalogProduct[]>([]);
  const [productsLoading, setProductsLoading] = useState(true);
  const [productsError, setProductsError] = useState('');

  const [homepage, setHomepage] = useState<HomepagePayload | null>(null);
  const [homepageLoading, setHomepageLoading] = useState(true);
  const [homepageError, setHomepageError] = useState('');

  const [splashDone, setSplashDone] = useState(false);
  const [locationRestored, setLocationRestored] = useState(false);
  const [pendingDetectedLocation, setPendingDetectedLocation] =
    useState<PendingDetectedLocation | null>(null);
  const hasRestoredLocationRef = useRef(false);
  const markSplashDone = useCallback(() => {
    setSplashDone(true);
  }, []);
  const clearPendingDetectedLocation = useCallback(() => {
    setPendingDetectedLocation(null);
  }, []);

  const [cart, setCart] = useState<CartItem[]>([]);
  const [cartLoaded, setCartLoaded] = useState(false);
  const [cartLoading, setCartLoading] = useState(false);
  const [cartError, setCartError] = useState('');
  const cartRef = useRef<CartItem[]>([]);
  const productsRef = useRef<CatalogProduct[]>([]);
  const cartSyncQueueRef = useRef<Promise<void>>(Promise.resolve());
  const pendingCartOpsRef = useRef(0);
  const refreshCartInFlightRef = useRef<Promise<void> | null>(null);
  const lastCartSyncedAtRef = useRef(0);
  const cartSyncSeqRef = useRef(0);

  const [wishlist, setWishlist] = useState<WishlistItemRecord[]>([]);
  const [wishlistLoaded, setWishlistLoaded] = useState(false);
  const [wishlistLoading, setWishlistLoading] = useState(false);
  const [wishlistError, setWishlistError] = useState('');
  const [wishlistAuthRequired, setWishlistAuthRequired] = useState(false);
  const [wishlistTogglingIds, setWishlistTogglingIds] = useState<Record<number, boolean>>({});

  const [addresses, setAddresses] = useState<CustomerAddressRecord[]>([]);
  const [addressesLoaded, setAddressesLoaded] = useState(false);
  const [addressesLoading, setAddressesLoading] = useState(false);
  const [addressesError, setAddressesError] = useState('');
  const [addressesAuthRequired, setAddressesAuthRequired] = useState(false);

  const [cartVisible, setCartVisible] = useState(false);
  const [checkoutVisible, setCheckoutVisible] = useState(false);
  const [locationPickerVisible, setLocationPickerVisible] = useState(false);
  const [reopenCheckoutAfterLocation, setReopenCheckoutAfterLocation] = useState(false);
  const firstVisitLocationPromptedRef = useRef(false);
  const [toastState, setToastState] = useState<BrandToastState | null>(null);
  const [dialogState, setDialogState] = useState<BrandDialogConfig | null>(null);
  const toastSeqRef = useRef(0);

  const showToast = useCallback(
    (
      title: string,
      message?: string,
      tone: BrandToastTone = 'success',
      action?: { label: string; onPress: () => void }
    ) => {
      toastSeqRef.current += 1;
      setToastState({
        id: toastSeqRef.current,
        title,
        message,
        tone,
        actionLabel: action?.label,
        onAction: action?.onPress,
      });
    },
    []
  );

  const dismissToast = useCallback(() => {
    setToastState(null);
  }, []);

  const showDialog = useCallback((config: BrandDialogConfig) => {
    setDialogState(config);
  }, []);

  const closeDialog = useCallback(() => {
    setDialogState(null);
  }, []);

  const openCart = useCallback(() => {
    setCheckoutVisible(false);
    setLocationPickerVisible(false);
    setCartVisible(true);
  }, []);

  const closeCart = useCallback(() => {
    setCartVisible(false);
  }, []);

  const openCheckout = useCallback(() => {
    setCartVisible(false);
    setLocationPickerVisible(false);
    setCheckoutVisible(true);
  }, []);

  const closeCheckout = useCallback(() => {
    setCheckoutVisible(false);
  }, []);

  const openLocationPicker = useCallback((opts?: { returnToCheckout?: boolean }) => {
    firstVisitLocationPromptedRef.current = true;
    const returnToCheckout = Boolean(opts?.returnToCheckout);
    setReopenCheckoutAfterLocation(returnToCheckout);
    if (returnToCheckout) {
      setCheckoutVisible(false);
    }
    setLocationPickerVisible(true);
  }, []);

  const closeLocationPicker = useCallback(() => {
    firstVisitLocationPromptedRef.current = true;
    setLocationPickerVisible(false);
  }, []);

  const clearReopenCheckoutAfterLocation = useCallback(() => {
    setReopenCheckoutAfterLocation(false);
  }, []);

  const [appliedCoupon, setAppliedCoupon] = useState<ApplyCouponResponse | null>(null);
  const [couponApplying, setCouponApplying] = useState(false);
  const [couponError, setCouponError] = useState('');
  const appliedCouponCodeRef = useRef<string | null>(null);

  const [notifications, setNotifications] = useState<NotificationRecord[]>([]);
  const [unreadNotificationCount, setUnreadNotificationCount] = useState(0);
  const [notificationsLoading, setNotificationsLoading] = useState(false);
  const [notificationsError, setNotificationsError] = useState('');
  const [notificationsAuthRequired, setNotificationsAuthRequired] = useState(false);

  const [selectedLocation, setSelectedLocation] =
    useState<SelectedDeliveryLocation | null>(null);
  const [locationSelecting, setLocationSelecting] = useState(false);
  const [locationError, setLocationError] = useState('');

  const persistWishlist = useCallback(async (items: WishlistItemRecord[]) => {
    try {
      await AsyncStorage.setItem(WISHLIST_STORAGE_KEY, JSON.stringify(items));
    } catch (err) {
      console.warn('Could not save wishlist:', err);
    }
  }, []);

  const clearWishlistLocal = useCallback(async () => {
    setWishlist([]);
    setWishlistError('');
    setWishlistAuthRequired(true);
    setWishlistLoaded(true);
    await AsyncStorage.removeItem(WISHLIST_STORAGE_KEY).catch(() => {});
  }, []);

  const clearCartLocal = useCallback(async () => {
    cartSyncSeqRef.current += 1;
    lastCartSyncedAtRef.current = 0;
    cartRef.current = [];
    setCart([]);
    setCartError('');
    setCartLoading(false);
    setCartLoaded(true);
    appliedCouponCodeRef.current = null;
    setAppliedCoupon(null);
    setCouponError('');
    await AsyncStorage.removeItem(CART_STORAGE_KEY).catch(() => {});
  }, []);

  const syncCartFromServer = useCallback(async (token: string, seq: number): Promise<void> => {
    const serverData = await fetchServerCart(token);
    if (seq !== cartSyncSeqRef.current) {
      return;
    }
    const rawItems = Array.isArray(serverData?.items) ? serverData.items : [];
    const synced = rawItems
      .map((record) => mapServerItemToCartItem(record, productsRef.current))
      .filter((item): item is CartItem => item !== null);
    if (pendingCartOpsRef.current === 0 && seq === cartSyncSeqRef.current) {
      cartRef.current = synced;
      setCart(synced);
      lastCartSyncedAtRef.current = Date.now();
    }
    setCartLoaded(true);
  }, []);

  const refreshCart = useCallback(
    async (tokenOverride?: string, options?: RefreshCartOptions) => {
      const mergeGuest = Boolean(options?.mergeGuest);
      const throttleMs = options?.throttleMs ?? 0;

      if (!mergeGuest) {
        if (refreshCartInFlightRef.current) {
          return refreshCartInFlightRef.current;
        }
        if (pendingCartOpsRef.current > 0) {
          return cartSyncQueueRef.current;
        }
        if (
          throttleMs > 0 &&
          lastCartSyncedAtRef.current > 0 &&
          Date.now() - lastCartSyncedAtRef.current < throttleMs
        ) {
          return;
        }
      }

      const activeRefresh = refreshCartInFlightRef.current;
      const run = (async () => {
        if (activeRefresh) {
          await activeRefresh.catch(() => {});
        }
        await cartSyncQueueRef.current.catch(() => {});

        const token = tokenOverride ?? (await getAuthToken());
        if (!token) {
          setCartLoaded(true);
          setCartLoading(false);
          return;
        }

        cartSyncSeqRef.current += 1;
        const seq = cartSyncSeqRef.current;

        try {
          setCartLoading(true);
          setCartError('');

          let mergeNotice = '';
          if (mergeGuest && cartRef.current.length > 0) {
            const guestItems = [...cartRef.current];
            mergeNotice = await mergeGuestCartWithServer(
              guestItems,
              token,
              productsRef.current
            );
          }

          await syncCartFromServer(token, seq);
          if (seq === cartSyncSeqRef.current && mergeNotice) {
            setCartError(mergeNotice);
          }
        } catch (error) {
          if (seq !== cartSyncSeqRef.current) {
            return;
          }
          const parsed = parseApiError(error, 'Could not load cart. Please retry.');
          if (parsed.status === 401) {
            await clearCartLocal();
            return;
          }
          setCartError(parsed.message);
          setCartLoaded(true);
        } finally {
          setCartLoading(false);
        }
      })();

      const tracked = run.finally(() => {
        if (refreshCartInFlightRef.current === tracked) {
          refreshCartInFlightRef.current = null;
        }
      });
      refreshCartInFlightRef.current = tracked;
      return tracked;
    },
    [clearCartLocal, syncCartFromServer]
  );

  const enqueueCartMutation = useCallback(
    (task: (token: string) => Promise<void>) => {
      pendingCartOpsRef.current += 1;
      cartSyncSeqRef.current += 1;
      const seq = cartSyncSeqRef.current;
      const run = cartSyncQueueRef.current.then(async () => {
        try {
          const token = await getAuthToken();
          if (!token) {
            return;
          }
          setCartLoading(true);
          setCartError('');
          await task(token);
          if (pendingCartOpsRef.current === 1 && seq === cartSyncSeqRef.current) {
            const latest = await fetchServerCart(token);
            if (seq === cartSyncSeqRef.current) {
              const rawItems = Array.isArray(latest?.items) ? latest.items : [];
              const synced = rawItems
                .map((record) => mapServerItemToCartItem(record, productsRef.current))
                .filter((item): item is CartItem => item !== null);
              cartRef.current = synced;
              setCart(synced);
              lastCartSyncedAtRef.current = Date.now();
            }
          }
        } catch (error) {
          const parsed = parseApiError(error, 'Could not update cart.');
          if (parsed.status === 401) {
            await clearCartLocal();
            showDialog({
              title: 'Session Expired',
              message: 'Please sign in again to sync your cart.',
              tone: 'warning',
              buttons: [
                { text: 'Cancel', style: 'cancel' },
                { text: 'Login', onPress: () => router.push('/login') },
              ],
            });
            return;
          }
          setCartError(parsed.message);
          showToast('Cart Update Failed', parsed.message, 'error');
          try {
            const token = await getAuthToken();
            if (token && pendingCartOpsRef.current === 1 && seq === cartSyncSeqRef.current) {
              const latest = await fetchServerCart(token);
              if (seq === cartSyncSeqRef.current) {
                const rawItems = Array.isArray(latest?.items) ? latest.items : [];
                const reconciled = rawItems
                  .map((record) => mapServerItemToCartItem(record, productsRef.current))
                  .filter((item): item is CartItem => item !== null);
                cartRef.current = reconciled;
                setCart(reconciled);
                lastCartSyncedAtRef.current = Date.now();
              }
            }
          } catch {
            // Keep UI responsive and retain error message
          }
        } finally {
          pendingCartOpsRef.current = Math.max(0, pendingCartOpsRef.current - 1);
          if (pendingCartOpsRef.current === 0) {
            setCartLoading(false);
          }
        }
      });
      cartSyncQueueRef.current = run;
      return run;
    },
    [clearCartLocal, showDialog, showToast]
  );

  useEffect(() => {
    productsRef.current = products;
    if (products.length === 0 || cartRef.current.length === 0) {
      return;
    }
    const syncTimer = setTimeout(() => {
      let changed = false;
      const enriched = cartRef.current.map((item) => {
        const matchedProduct = products.find((p) => p.id === item.id);
        if (!matchedProduct) {
          return item;
        }
        const matchedVariant =
          item.variant_id != null
            ? matchedProduct.variants.find((v) => v.id === item.variant_id) ?? null
            : null;
        const nextStock = matchedVariant ? matchedVariant.stock : matchedProduct.stock;
        const nextCategory = item.category || matchedProduct.category;
        const nextSubcategory = item.subcategory || matchedProduct.subcategory;
        const nextBrand = item.brand || matchedProduct.brand;
        const nextDescription = item.description || matchedProduct.description;
        const nextImage =
          item.image_url || matchedVariant?.image_url || matchedProduct.image_url;
        if (
          nextStock !== item.stock ||
          nextCategory !== item.category ||
          nextSubcategory !== item.subcategory ||
          nextBrand !== item.brand ||
          nextDescription !== item.description ||
          nextImage !== item.image_url
        ) {
          changed = true;
          return {
            ...item,
            stock: nextStock,
            category: nextCategory,
            subcategory: nextSubcategory,
            brand: nextBrand,
            description: nextDescription,
            image_url: nextImage,
          };
        }
        return item;
      });
      if (changed) {
        cartRef.current = enriched;
        setCart(enriched);
      }
    }, 0);
    return () => clearTimeout(syncTimer);
  }, [products]);

  const persistSelectedLocation = useCallback(
    async (loc: SelectedDeliveryLocation | null) => {
      try {
        if (!loc) {
          await AsyncStorage.removeItem(SELECTED_LOCATION_STORAGE_KEY);
          return;
        }
        await AsyncStorage.setItem(SELECTED_LOCATION_STORAGE_KEY, JSON.stringify(loc));
      } catch (err) {
        console.warn('Could not save selected location:', err);
      }
    },
    []
  );

  const clearSelectedLocation = useCallback(async () => {
    setSelectedLocation(null);
    setLocationError('');
    await persistSelectedLocation(null);
  }, [persistSelectedLocation]);

  const clearAddressesLocal = useCallback(async () => {
    setAddresses([]);
    setAddressesError('');
    setAddressesAuthRequired(true);
    setAddressesLoaded(true);
    setSelectedLocation((current) => {
      if (current && current.address_id != null) {
        void persistSelectedLocation(null);
        return null;
      }
      return current;
    });
  }, [persistSelectedLocation]);

  const refreshAddresses = useCallback(
    async (tokenOverride?: string) => {
      const token = tokenOverride ?? (await getAuthToken());
      if (!token) {
        await clearAddressesLocal();
        return;
      }

      try {
        setAddressesLoading(true);
        setAddressesError('');
        setAddressesAuthRequired(false);
        const list = await fetchCustomerAddresses(token);
        setAddresses(list);
        setAddressesLoaded(true);
        setSelectedLocation((current) => {
          if (!current || current.address_id == null) {
            return current;
          }
          const matched = list.find((item) => item.id === current.address_id);
          if (!matched) {
            void persistSelectedLocation(null);
            return null;
          }
          const distKm = calculateDistanceKmToStore(matched.latitude, matched.longitude);
          const cleanAddr = matched.address_line?.trim() || '';
          const firstSeg = cleanAddr
            .split(',')
            .map((p) => p.trim())
            .find((p) => p && p.toLowerCase() !== matched.city.trim().toLowerCase());
          const updatedLoc: SelectedDeliveryLocation = {
            ...current,
            label: matched.label,
            full_name: matched.full_name,
            phone: matched.phone,
            house_flat_number: matched.house_flat_number || '',
            floor_number: matched.floor_number || '',
            building_street: matched.building_street || '',
            area_locality: matched.area_locality || '',
            delivery_instructions: matched.delivery_instructions || '',
            address_line: matched.address_line,
            city: matched.city,
            state: matched.state,
            pincode: matched.pincode,
            latitude: matched.latitude ?? '',
            longitude: matched.longitude ?? '',
            distance_km: distKm,
            display: firstSeg
              ? `${firstSeg.slice(0, 28)}, ${matched.pincode || matched.city}`.trim()
              : `${matched.city} ${matched.pincode}`.trim(),
          };
          void persistSelectedLocation(updatedLoc);
          return updatedLoc;
        });
      } catch (error) {
        const parsed = parseApiError(
          error,
          'Could not load saved addresses. Please retry.'
        );
        if (parsed.status === 401) {
          await clearAddressesLocal();
          return;
        }
        setAddressesError(parsed.message);
        setAddressesLoaded(true);
      } finally {
        setAddressesLoading(false);
      }
    },
    [clearAddressesLocal, persistSelectedLocation]
  );

  const refreshWishlist = useCallback(
    async (tokenOverride?: string) => {
      const token = tokenOverride ?? (await getAuthToken());
      if (!token) {
        await clearWishlistLocal();
        return;
      }

      try {
        setWishlistLoading(true);
        setWishlistError('');
        setWishlistAuthRequired(false);
        const data = await fetchWishlist(token);
        const items = Array.isArray(data?.items) ? data.items : [];
        setWishlist(items);
        setWishlistLoaded(true);
        await persistWishlist(items);
      } catch (error) {
        const parsed = parseApiError(
          error,
          'Could not load wishlist. Please retry.'
        );
        if (parsed.status === 401) {
          await clearWishlistLocal();
          return;
        }
        setWishlistError(parsed.message);
        setWishlistLoaded(true);
      } finally {
        setWishlistLoading(false);
      }
    },
    [clearWishlistLocal, persistWishlist]
  );

  const clearNotificationsLocal = useCallback(() => {
    setNotifications([]);
    setUnreadNotificationCount(0);
    setNotificationsError('');
    setNotificationsAuthRequired(true);
    setNotificationsLoading(false);
  }, []);

  const refreshNotifications = useCallback(
    async (tokenOverride?: string) => {
      const token = tokenOverride ?? (await getAuthToken());
      if (!token) {
        clearNotificationsLocal();
        return;
      }

      try {
        setNotificationsLoading(true);
        setNotificationsError('');
        setNotificationsAuthRequired(false);
        const data = await fetchNotificationsFeed({ filter: 'all', limit: 50 }, token);
        if (!data?.ok) {
          throw new Error(data?.error || 'Could not load notifications.');
        }
        setNotifications(Array.isArray(data.notifications) ? data.notifications : []);
        setUnreadNotificationCount(Math.max(0, Number(data.unread_count) || 0));
      } catch (error) {
        const parsed = parseApiError(error, 'Could not load notifications.');
        if (parsed.status === 401) {
          clearNotificationsLocal();
          return;
        }
        setNotificationsError(parsed.message);
      } finally {
        setNotificationsLoading(false);
      }
    },
    [clearNotificationsLocal]
  );

  const markNotificationAsRead = useCallback(
    async (notifId: number) => {
      const token = await getAuthToken();
      if (!token) {
        clearNotificationsLocal();
        return;
      }

      const target = notifications.find((n) => n.id === notifId);
      if (target && !target.is_read) {
        setNotifications((current) =>
          current.map((n) => (n.id === notifId ? { ...n, is_read: true } : n))
        );
        setUnreadNotificationCount((c) => Math.max(0, c - 1));
      }

      try {
        const res = await markNotificationRead(notifId, token);
        if (res?.ok && typeof res.unread_count === 'number') {
          setUnreadNotificationCount(Math.max(0, res.unread_count));
        }
      } catch (error) {
        const parsed = parseApiError(error, 'Could not update notification.');
        if (parsed.status === 401) {
          clearNotificationsLocal();
          return;
        }
        await refreshNotifications(token);
      }
    },
    [clearNotificationsLocal, notifications, refreshNotifications]
  );

  const markAllNotificationsAsRead = useCallback(async () => {
    const token = await getAuthToken();
    if (!token) {
      clearNotificationsLocal();
      return;
    }

    setNotifications((current) => current.map((n) => ({ ...n, is_read: true })));
    setUnreadNotificationCount(0);

    try {
      const res = await markAllNotificationsRead(token);
      if (res?.ok) {
        setUnreadNotificationCount(Math.max(0, Number(res.unread_count) || 0));
      }
    } catch (error) {
      const parsed = parseApiError(error, 'Could not mark notifications as read.');
      if (parsed.status === 401) {
        clearNotificationsLocal();
        return;
      }
      setNotificationsError(parsed.message);
      await refreshNotifications(token);
    }
  }, [clearNotificationsLocal, refreshNotifications]);

  const refreshCategories = useCallback(async () => {
    try {
      setCategoriesLoading(true);
      setCategoriesError('');
      const list = await fetchCategories();
      setCategories(list);
    } catch (error) {
      const parsed = parseApiError(
        error,
        'Could not load categories. Please retry.'
      );
      setCategoriesError(parsed.message);
    } finally {
      setCategoriesLoading(false);
    }
  }, []);

  const refreshProducts = useCallback(async () => {
    try {
      setProductsLoading(true);
      setProductsError('');
      const list = await fetchProducts();
      setProducts(list);
    } catch (error) {
      const parsed = parseApiError(
        error,
        'Could not load products. Check your internet connection and retry.'
      );
      setProductsError(parsed.message);
    } finally {
      setProductsLoading(false);
    }
  }, []);

  const refreshHomepage = useCallback(async () => {
    try {
      setHomepageLoading(true);
      setHomepageError('');
      const payload = await fetchHomepageData();
      setHomepage(payload);
    } catch (error) {
      const parsed = parseApiError(
        error,
        'Could not load homepage banners and offers.'
      );
      setHomepageError(parsed.message);
    } finally {
      setHomepageLoading(false);
    }
  }, []);

  useEffect(() => {
    let active = true;
    let firstVisitTimer: ReturnType<typeof setTimeout> | null = null;

    async function restoreCart() {
      try {
        const saved = await AsyncStorage.getItem(CART_STORAGE_KEY);
        if (saved && active) {
          const parsed: unknown = JSON.parse(saved);
          if (Array.isArray(parsed)) {
            const restored: CartItem[] = parsed
              .filter(
                (item: any) =>
                  item &&
                  Number.isInteger(Number(item.id)) &&
                  Number(item.id) > 0 &&
                  typeof item.name === 'string' &&
                  Number.isFinite(Number(item.price)) &&
                  Number(item.price) >= 0 &&
                  Number.isInteger(Number(item.quantity)) &&
                  Number(item.quantity) > 0
              )
              .map((item: any) => {
                const productId = Number(item.id);
                const variantId =
                  item.variant_id != null && Number.isInteger(Number(item.variant_id))
                    ? Number(item.variant_id)
                    : null;
                return {
                  key: makeCartKey(productId, variantId),
                  id: productId,
                  variant_id: variantId,
                  cart_item_id:
                    item.cart_item_id != null &&
                    Number.isInteger(Number(item.cart_item_id))
                      ? Number(item.cart_item_id)
                      : null,
                  variant_title: String(item.variant_title ?? ''),
                  name: item.name,
                  description: String(item.description ?? ''),
                  category: String(item.category ?? ''),
                  subcategory: String(item.subcategory ?? ''),
                  brand: String(item.brand ?? ''),
                  image_url: String(item.image_url ?? ''),
                  price: Number(item.price),
                  stock: Math.max(0, Number(item.stock) || 0),
                  quantity: Number(item.quantity),
                };
              });
            if (active) {
              cartRef.current = restored;
              setCart(restored);
            }
          }
        }
      } catch (error) {
        console.warn('Could not restore saved cart:', error);
      } finally {
        if (active) {
          setCartLoaded(true);
          void refreshCart();
        }
      }
    }

    async function restoreWishlist() {
      try {
        const token = await getAuthToken();
        if (!token) {
          if (active) {
            await clearWishlistLocal();
          }
          return;
        }
        const saved = await AsyncStorage.getItem(WISHLIST_STORAGE_KEY);
        if (saved && active) {
          const parsed: unknown = JSON.parse(saved);
          if (Array.isArray(parsed)) {
            const restored = parsed.filter(
              (item: any): item is WishlistItemRecord =>
                item &&
                Number.isInteger(Number(item.id)) &&
                Number.isInteger(Number(item.product_id)) &&
                item.product &&
                typeof item.product.name === 'string'
            );
            setWishlist(restored);
            setWishlistAuthRequired(false);
          }
        }
      } catch (error) {
        console.warn('Could not restore saved wishlist:', error);
      } finally {
        if (active) {
          setWishlistLoaded(true);
          void refreshWishlist();
        }
      }
    }

    async function restoreSelectedLocation() {
      let hasValidLocation = false;
      try {
        const saved = await AsyncStorage.getItem(SELECTED_LOCATION_STORAGE_KEY);
        if (saved && active) {
          const parsed: unknown = JSON.parse(saved);
          if (
            parsed &&
            typeof parsed === 'object' &&
            !Array.isArray(parsed) &&
            typeof (parsed as { city?: unknown }).city === 'string' &&
            typeof (parsed as { display?: unknown }).display === 'string'
          ) {
            const loc = parsed as SelectedDeliveryLocation;
            const coordsValid = hasValidCoords(loc.latitude, loc.longitude);
            const manualKanpur = isManualKanpurLocation(loc.city, loc.pincode);
            const distKm = coordsValid
              ? calculateDistanceKmToStore(loc.latitude, loc.longitude)
              : null;
            const withinRadius =
              (coordsValid && (distKm === null || distKm <= STORE_COORDS.radiusKm)) ||
              (!coordsValid && (manualKanpur || loc.address_id != null));

            if (!withinRadius) {
              await AsyncStorage.removeItem(SELECTED_LOCATION_STORAGE_KEY).catch(() => {});
            } else if (loc.address_id != null) {
              const token = await getAuthToken();
              if (!token) {
                await AsyncStorage.removeItem(SELECTED_LOCATION_STORAGE_KEY).catch(() => {});
              } else {
                setSelectedLocation({ ...loc, distance_km: distKm });
                hasValidLocation = true;
              }
            } else {
              setSelectedLocation({ ...loc, distance_km: distKm });
              hasValidLocation = true;
            }
          }
        }
      } catch (error) {
        console.warn('Could not restore selected location:', error);
      }

      if (active) {
        hasRestoredLocationRef.current = hasValidLocation;
        setLocationRestored(true);
      }
    }

    async function loadInitialAddresses() {
      const token = await getAuthToken();
      if (!active) {
        return;
      }
      if (!token) {
        await clearAddressesLocal();
        return;
      }
      await refreshAddresses(token);
    }

    async function loadInitialNotifications() {
      const token = await getAuthToken();
      if (!active) {
        return;
      }
      if (!token) {
        clearNotificationsLocal();
        return;
      }
      await refreshNotifications(token);
    }

    async function loadInitialHomepage() {
      try {
        const payload = await fetchHomepageData();
        if (active) {
          setHomepage(payload);
        }
      } catch (error) {
        if (active) {
          const parsed = parseApiError(
            error,
            'Could not load homepage banners and offers.'
          );
          setHomepageError(parsed.message);
        }
      } finally {
        if (active) {
          setHomepageLoading(false);
        }
      }
    }

    async function loadInitialCategories() {
      try {
        const list = await fetchCategories();
        if (active) {
          setCategories(list);
        }
      } catch (error) {
        if (active) {
          const parsed = parseApiError(
            error,
            'Could not load categories. Please retry.'
          );
          setCategoriesError(parsed.message);
        }
      } finally {
        if (active) {
          setCategoriesLoading(false);
        }
      }
    }

    async function loadInitialProducts() {
      try {
        const list = await fetchProducts();
        if (active) {
          setProducts(list);
        }
      } catch (error) {
        if (active) {
          const parsed = parseApiError(
            error,
            'Could not load products. Check your internet connection and retry.'
          );
          setProductsError(parsed.message);
        }
      } finally {
        if (active) {
          setProductsLoading(false);
        }
      }
    }

    void restoreCart();
    void restoreWishlist();
    void restoreSelectedLocation();
    void loadInitialAddresses();
    void loadInitialNotifications();
    void loadInitialHomepage();
    void loadInitialCategories();
    void loadInitialProducts();

    return () => {
      active = false;
      if (firstVisitTimer) {
        clearTimeout(firstVisitTimer);
      }
    };
  }, [
    clearAddressesLocal,
    clearNotificationsLocal,
    clearWishlistLocal,
    refreshAddresses,
    refreshCart,
    refreshNotifications,
    refreshWishlist,
  ]);

  useEffect(() => {
    if (!cartLoaded) {
      return;
    }
    AsyncStorage.setItem(CART_STORAGE_KEY, JSON.stringify(cart)).catch((err) => {
      console.warn('Could not save cart:', err);
    });
  }, [cart, cartLoaded]);

  const addToCart = useCallback(
    (
      product: CatalogProduct,
      variant: ProductVariant | null = null,
      requestedQuantity = 1
    ): boolean => {
      if (!cartLoaded) {
        showToast('Please Wait', 'Your cart is still loading.', 'info');
        return false;
      }

      if (product.is_variable && !variant) {
        showDialog({
          title: 'Select Option',
          message: 'Please select a variant before adding this item to your cart.',
          tone: 'info',
        });
        return false;
      }

      const qtyToAdd = Math.max(
        1,
        Math.floor(Number.isFinite(requestedQuantity) ? requestedQuantity : 1)
      );
      const targetVariantId = variant ? variant.id : null;
      const availableStock = variant ? variant.stock : product.stock;
      const itemPrice = variant ? variant.price : product.price;
      const itemImage = variant?.image_url || product.image_url;
      const variantTitle = variant ? variant.title : '';
      const key = makeCartKey(product.id, targetVariantId);

      if (availableStock <= 0) {
        showToast('Out of Stock', 'This product is currently unavailable.', 'error');
        return false;
      }

      const currentItems = cartRef.current;
      const existing = currentItems.find((item) => item.key === key);
      const existingQty = existing ? existing.quantity : 0;
      if (existingQty + qtyToAdd > availableStock) {
        showToast(
          'Stock Limit Reached',
          `Only ${availableStock} units available for this item.`,
          'info'
        );
        return false;
      }

      setCartError('');
      const nextItems = existing
        ? currentItems.map((item) =>
            item.key === key
              ? {
                  ...item,
                  quantity: item.quantity + qtyToAdd,
                  stock: availableStock,
                  price: itemPrice,
                }
              : item
          )
        : [
            ...currentItems,
            {
              key,
              id: product.id,
              variant_id: targetVariantId,
              cart_item_id: null,
              variant_title: variantTitle,
              name: product.name,
              description: product.description,
              category: product.category,
              subcategory: product.subcategory,
              brand: product.brand,
              image_url: itemImage,
              price: itemPrice,
              stock: availableStock,
              quantity: qtyToAdd,
            },
          ];

      cartRef.current = nextItems;
      setCart(nextItems);
      playCartAddSound();
      void Haptics.impactAsync(Haptics.ImpactFeedbackStyle.Light).catch(() => {});
      showToast(
        'Added to Cart',
        qtyToAdd > 1 ? `${product.name} (${qtyToAdd} units)` : product.name,
        'success',
        {
          label: 'View Cart',
          onPress: openCart,
        }
      );

      void enqueueCartMutation(async (token) => {
        await addServerCartItem(
          {
            product_id: product.id,
            quantity: qtyToAdd,
            variant_id: targetVariantId,
          },
          token
        );
      });

      return true;
    },
    [cartLoaded, enqueueCartMutation, openCart, showDialog, showToast]
  );

  const changeQuantity = useCallback(
    (productId: number, variantId: number | null, delta: number) => {
      if (delta === 0) {
        return;
      }
      const key = makeCartKey(productId, variantId);
      const currentItems = cartRef.current;
      const existing = currentItems.find((item) => item.key === key);
      if (!existing) {
        return;
      }

      const nextQty = existing.quantity + delta;
      if (nextQty > existing.stock) {
        showToast(
          'Stock Limit Reached',
          `Only ${existing.stock} units available.`,
          'info'
        );
        return;
      }

      setCartError('');
      if (delta > 0) {
        playCartAddSound();
      }
      void Haptics.impactAsync(Haptics.ImpactFeedbackStyle.Light).catch(() => {});
      showToast(
        nextQty <= 0 ? 'Removed from Cart' : 'Cart Updated',
        nextQty <= 0 ? existing.name : `${existing.name} (Qty: ${nextQty})`,
        'success'
      );
      const nextItems = currentItems
        .map((item) => {
          if (item.key !== key) {
            return item;
          }
          if (nextQty <= 0) {
            return { ...item, quantity: 0 };
          }
          return { ...item, quantity: nextQty };
        })
        .filter((item) => item.quantity > 0);

      cartRef.current = nextItems;
      setCart(nextItems);

      void enqueueCartMutation(async (token) => {
        if (delta > 0) {
          await addServerCartItem(
            {
              product_id: productId,
              quantity: delta,
              variant_id: variantId,
            },
            token
          );
          return;
        }

        const decrements = nextQty <= 0 ? existing.quantity : Math.abs(delta);
        for (let i = 0; i < decrements; i += 1) {
          await removeServerCartItem(
            {
              cart_item_id: existing.cart_item_id,
              product_id: productId,
              variant_id: variantId,
            },
            token
          );
        }
      });
    },
    [enqueueCartMutation, showToast]
  );

  const removeFromCart = useCallback(
    (productId: number, variantId: number | null) => {
      const key = makeCartKey(productId, variantId);
      const currentItems = cartRef.current;
      const existing = currentItems.find((item) => item.key === key);
      if (!existing) {
        return;
      }

      setCartError('');
      const nextItems = currentItems.filter((item) => item.key !== key);
      cartRef.current = nextItems;
      setCart(nextItems);

      const decrements = Math.max(1, existing.quantity);
      void enqueueCartMutation(async (token) => {
        for (let i = 0; i < decrements; i += 1) {
          await removeServerCartItem(
            {
              cart_item_id: existing.cart_item_id,
              product_id: productId,
              variant_id: variantId,
            },
            token
          );
        }
      });
    },
    [enqueueCartMutation]
  );

  const removeCoupon = useCallback(() => {
    appliedCouponCodeRef.current = null;
    setAppliedCoupon(null);
    setCouponError('');
  }, []);

  const applyCoupon = useCallback(async (rawCode: string): Promise<boolean> => {
    const cleanCode = rawCode.trim().toUpperCase();
    if (!cleanCode) {
      setCouponError('Please enter a coupon code.');
      return false;
    }

    const itemsSnapshot = cartRef.current;
    if (itemsSnapshot.length === 0) {
      setCouponError('Please add items to your cart before applying a coupon.');
      return false;
    }

    setCouponApplying(true);
    setCouponError('');
    try {
      const token = await getAuthToken();
      const res = await applyCouponCode(
        {
          code: cleanCode,
          items: itemsSnapshot.map((item) => ({
            product_id: item.id,
            ...(item.variant_id != null ? { variant_id: item.variant_id } : {}),
            quantity: item.quantity,
          })),
        },
        token ?? undefined
      );

      if (!res?.success) {
        appliedCouponCodeRef.current = null;
        setAppliedCoupon(null);
        setCouponError(res?.error || 'Could not apply coupon.');
        return false;
      }

      appliedCouponCodeRef.current = res.code;
      setAppliedCoupon(res);
      setCouponError('');
      return true;
    } catch (error) {
      const parsed = parseApiError(error, 'Could not validate coupon.');
      appliedCouponCodeRef.current = null;
      setAppliedCoupon(null);
      setCouponError(parsed.message);
      return false;
    } finally {
      setCouponApplying(false);
    }
  }, []);

  useEffect(() => {
    const activeCode = appliedCouponCodeRef.current;
    if (!activeCode) {
      return;
    }
    if (cart.length === 0) {
      appliedCouponCodeRef.current = null;
      const resetTimer = setTimeout(() => {
        setAppliedCoupon(null);
        setCouponError('');
      }, 0);
      return () => clearTimeout(resetTimer);
    }

    let cancelled = false;
    const timer = setTimeout(() => {
      void (async () => {
        try {
          const token = await getAuthToken();
          const res = await applyCouponCode(
            {
              code: activeCode,
              items: cart.map((item) => ({
                product_id: item.id,
                ...(item.variant_id != null ? { variant_id: item.variant_id } : {}),
                quantity: item.quantity,
              })),
            },
            token ?? undefined
          );
          if (cancelled) {
            return;
          }
          if (res?.success) {
            appliedCouponCodeRef.current = res.code;
            setAppliedCoupon(res);
            setCouponError('');
          }
        } catch (error) {
          if (cancelled) {
            return;
          }
          const parsed = parseApiError(error, 'Applied coupon is no longer valid for this cart.');
          appliedCouponCodeRef.current = null;
          setAppliedCoupon(null);
          setCouponError(parsed.message);
        }
      })();
    }, 250);

    return () => {
      cancelled = true;
      clearTimeout(timer);
    };
  }, [cart]);

  const clearCart = useCallback(
    (skipConfirm = false) => {
      const executeClear = () => {
        setCartError('');
        appliedCouponCodeRef.current = null;
        setAppliedCoupon(null);
        setCouponError('');
        cartRef.current = [];
        setCart([]);
        void enqueueCartMutation(async (token) => {
          await clearServerCart(token);
        });
      };

      if (skipConfirm) {
        executeClear();
        return;
      }
      showDialog({
        title: 'Clear Cart?',
        message: 'All items will be removed from your cart.',
        tone: 'warning',
        buttons: [
          { text: 'Keep Items', style: 'cancel' },
          {
            text: 'Clear Cart',
            style: 'destructive',
            onPress: executeClear,
          },
        ],
      });
    },
    [enqueueCartMutation, showDialog]
  );

  const replaceCartEmpty = useCallback(async () => {
    setCartError('');
    appliedCouponCodeRef.current = null;
    setAppliedCoupon(null);
    setCouponError('');
    cartRef.current = [];
    setCart([]);
    await AsyncStorage.setItem(CART_STORAGE_KEY, JSON.stringify([])).catch(() => {});
    await enqueueCartMutation(async (token) => {
      await clearServerCart(token);
    });
  }, [enqueueCartMutation]);

  const getProductInCartQty = useCallback(
    (productId: number, variantId: number | null = null) => {
      if (variantId !== null) {
        return cart.find((i) => i.key === makeCartKey(productId, variantId))?.quantity ?? 0;
      }
      return cart
        .filter((i) => i.id === productId)
        .reduce((sum, i) => sum + i.quantity, 0);
    },
    [cart]
  );

  const toggleWishlist = useCallback(
    async (
      product: CatalogProduct,
      variant: ProductVariant | null = null
    ): Promise<boolean> => {
      const token = await getAuthToken();
      if (!token) {
        setWishlistAuthRequired(true);
        showDialog({
          title: 'Login Required',
          message: 'Please sign in to save favourite products to your wishlist.',
          tone: 'info',
          buttons: [
            { text: 'Cancel', style: 'cancel' },
            { text: 'Login', onPress: () => router.push('/login') },
          ],
        });
        return false;
      }

      if (wishlistTogglingIds[product.id]) {
        return false;
      }

      setWishlistTogglingIds((prev) => ({ ...prev, [product.id]: true }));
      try {
        const variantId = variant ? variant.id : null;
        const res = await toggleWishlistItem(
          {
            product_id: product.id,
            ...(variantId != null ? { variant_id: variantId } : {}),
          },
          token
        );

        if (!res.success) {
          throw new Error(res.error || 'Could not update wishlist.');
        }

        setWishlistAuthRequired(false);

        if (res.in_wishlist) {
          if (res.item) {
            setWishlist((current) => {
              const withoutSame = current.filter(
                (it) => it.product_id !== product.id
              );
              const next = [res.item!, ...withoutSame];
              void persistWishlist(next);
              return next;
            });
          } else {
            await refreshWishlist(token);
          }
          return true;
        }

        setWishlist((current) => {
          const next = current.filter((it) => it.product_id !== product.id);
          void persistWishlist(next);
          return next;
        });
        return false;
      } catch (error) {
        const parsed = parseApiError(error, 'Could not update wishlist.');
        if (parsed.status === 401) {
          await clearWishlistLocal();
          showDialog({
            title: 'Session Expired',
            message: 'Please sign in again to manage your wishlist.',
            tone: 'warning',
            buttons: [
              { text: 'Cancel', style: 'cancel' },
              { text: 'Login', onPress: () => router.push('/login') },
            ],
          });
          return false;
        }
        showToast('Wishlist Error', parsed.message, 'error');
        return false;
      } finally {
        setWishlistTogglingIds((prev) => {
          const next = { ...prev };
          delete next[product.id];
          return next;
        });
      }
    },
    [clearWishlistLocal, persistWishlist, refreshWishlist, showDialog, showToast, wishlistTogglingIds]
  );

  const removeWishlistItem = useCallback(
    async (itemId: number) => {
      const token = await getAuthToken();
      if (!token) {
        await clearWishlistLocal();
        return;
      }

      try {
        await deleteWishlistItem(itemId, token);
        setWishlist((current) => {
          const next = current.filter((it) => it.id !== itemId);
          void persistWishlist(next);
          return next;
        });
      } catch (error) {
        const parsed = parseApiError(
          error,
          'Could not remove wishlist item.'
        );
        if (parsed.status === 401) {
          await clearWishlistLocal();
          return;
        }
        showToast('Wishlist Error', parsed.message, 'error');
      }
    },
    [clearWishlistLocal, persistWishlist, showToast]
  );

  const isWishlisted = useCallback(
    (productId: number, variantId: number | null = null) => {
      const entry = wishlist.find((it) => it.product_id === productId);
      if (!entry) {
        return false;
      }
      if (variantId !== null && entry.variant_id !== null) {
        return entry.variant_id === variantId;
      }
      return true;
    },
    [wishlist]
  );

  const wishlistCount = wishlist.length;

  const saveAddress = useCallback(
    async (
      payload: CustomerAddressPayload,
      editingId: number | null = null
    ): Promise<CustomerAddressRecord> => {
      const token = await getAuthToken();
      if (!token) {
        await clearAddressesLocal();
        throw new Error('Please login to save delivery addresses to your account.');
      }

      const saved = editingId
        ? await updateCustomerAddress(editingId, payload, token)
        : await createCustomerAddress(payload, token);

      await refreshAddresses(token);
      return saved;
    },
    [clearAddressesLocal, refreshAddresses]
  );

  const removeAddress = useCallback(
    async (addressId: number) => {
      const token = await getAuthToken();
      if (!token) {
        await clearAddressesLocal();
        throw new Error('Please login to manage saved addresses.');
      }

      await deleteCustomerAddress(addressId, token);
      if (selectedLocation?.address_id === addressId) {
        await clearSelectedLocation();
      }
      await refreshAddresses(token);
    },
    [clearAddressesLocal, clearSelectedLocation, refreshAddresses, selectedLocation?.address_id]
  );

  const makeDefaultAddress = useCallback(
    async (addressId: number): Promise<CustomerAddressRecord> => {
      const token = await getAuthToken();
      if (!token) {
        await clearAddressesLocal();
        throw new Error('Please login to manage saved addresses.');
      }

      const updated = await setDefaultCustomerAddress(addressId, token);
      await refreshAddresses(token);
      return updated;
    },
    [clearAddressesLocal, refreshAddresses]
  );

  const selectLocationByAddress = useCallback(
    async (addr: CustomerAddressRecord): Promise<LocationSelectResponse> => {
      const token = await getAuthToken();
      if (!token) {
        const res: LocationSelectResponse = {
          success: false,
          serviceable: false,
          error: 'Please login to use a saved address.',
        };
        setLocationError(res.error ?? '');
        return res;
      }

      setLocationSelecting(true);
      setLocationError('');
      try {
        const res = await selectDeliveryLocation({ address_id: addr.id }, token);
        if (res.success && res.location) {
          setSelectedLocation(res.location);
          await persistSelectedLocation(res.location);
        } else {
          setLocationError(res.error || 'Selected address is not serviceable.');
        }
        return res;
      } finally {
        setLocationSelecting(false);
      }
    },
    [persistSelectedLocation]
  );

  const selectLocationManual = useCallback(
    async (
      payload: Exclude<LocationSelectPayload, { address_id: number }>
    ): Promise<LocationSelectResponse> => {
      const token = await getAuthToken();
      setLocationSelecting(true);
      setLocationError('');
      try {
        const res = await selectDeliveryLocation(payload, token ?? undefined);
        if (res.success && res.location) {
          setSelectedLocation(res.location);
          await persistSelectedLocation(res.location);
        } else {
          setLocationError(res.error || 'Delivery is unavailable at this location.');
        }
        return res;
      } finally {
        setLocationSelecting(false);
      }
    },
    [persistSelectedLocation]
  );

  const cartCount = useMemo(
    () => cart.reduce((sum, item) => sum + item.quantity, 0),
    [cart]
  );

  const cartSubtotal = useMemo(
    () => cart.reduce((sum, item) => sum + item.price * item.quantity, 0),
    [cart]
  );

  const couponDiscountAmount = useMemo(() => {
    if (!appliedCoupon) {
      return 0;
    }
    const parsed = Number(appliedCoupon.discount_amount);
    return Number.isFinite(parsed) && parsed > 0 ? Math.min(cartSubtotal, parsed) : 0;
  }, [appliedCoupon, cartSubtotal]);

  const cartFinalTotal = useMemo(() => {
    if (appliedCoupon) {
      const parsedNewTotal = Number(appliedCoupon.new_total);
      if (Number.isFinite(parsedNewTotal) && parsedNewTotal >= 0) {
        return parsedNewTotal;
      }
    }
    return Math.max(0, cartSubtotal - couponDiscountAmount);
  }, [appliedCoupon, cartSubtotal, couponDiscountAmount]);

  useEffect(() => {
    if (
      !splashDone ||
      !locationRestored ||
      hasRestoredLocationRef.current ||
      firstVisitLocationPromptedRef.current
    ) {
      return;
    }
    firstVisitLocationPromptedRef.current = true;
    let active = true;

    async function requestNativeLocationAfterSplash() {
      try {
        const perm = await getForegroundLocationPermissionStatus();
        if (!active) return;

        if (!perm.granted && !perm.canAskAgain) {
          setPendingDetectedLocation({
            city: 'Kanpur',
            state: 'Uttar Pradesh',
            pincode: '',
            address_line: '',
            latitude: '',
            longitude: '',
            notice:
              'Location permission is disabled in App Settings. Enable Location in Settings or select your Kanpur delivery area manually.',
          });
          setLocationPickerVisible(true);
          return;
        }

        const coords = await tryGetCurrentCoordinates();
        if (!active) return;
        const distKm = calculateDistanceKmToStore(
          coords.latitude,
          coords.longitude
        );
        let geoAddr: Awaited<ReturnType<typeof reverseGeocodeLocation>>['address'] | null = null;
        try {
          const geo = await reverseGeocodeLocation(
            coords.latitude,
            coords.longitude
          );
          if (geo?.success && geo?.available && geo.address) {
            geoAddr = geo.address;
          }
        } catch {
          geoAddr = null;
        }
        if (!geoAddr) {
          geoAddr = await tryDeviceReverseGeocode(
            coords.latitude,
            coords.longitude
          );
        }
        if (!active) return;
        const cleanCity = (geoAddr?.city || '').trim() || 'Kanpur';
        const cleanState = (geoAddr?.state || '').trim() || 'Uttar Pradesh';
        const cleanPin = (geoAddr?.pincode || '').trim();
        const cleanAddr = (
          geoAddr?.address_line ||
          geoAddr?.locality ||
          ''
        ).trim();
        const outsideRadius =
          distKm !== null && distKm > STORE_COORDS.radiusKm;

        let notice = '';
        if (outsideRadius && distKm !== null) {
          notice = `Detected location is ${distKm} km from Geeta Nagar Store (max ${STORE_COORDS.radiusKm} km). Please select a serviceable Kanpur address.`;
        } else if (coords.isLowAccuracy) {
          const accText =
            coords.accuracyMeters != null ? ` (±${coords.accuracyMeters} m)` : '';
          notice = `Approximate location detected${accText}. Please verify or edit your address & PIN.`;
        }

        setPendingDetectedLocation({
          city: cleanCity,
          state: cleanState,
          pincode: cleanPin,
          address_line: cleanAddr,
          latitude: coords.latitude,
          longitude: coords.longitude,
          notice: notice || undefined,
          isOutsideRadius: outsideRadius,
        });
        setLocationPickerVisible(true);
      } catch (err) {
        if (active) {
          setPendingDetectedLocation({
            city: 'Kanpur',
            state: 'Uttar Pradesh',
            pincode: '',
            address_line: '',
            latitude: '',
            longitude: '',
            notice:
              err instanceof Error
                ? err.message
                : 'Location unavailable. Enter your Kanpur address & PIN manually.',
          });
          setLocationPickerVisible(true);
        }
      }
    }

    void requestNativeLocationAfterSplash();
    return () => {
      active = false;
    };
  }, [splashDone, locationRestored]);

  const value = useMemo<StoreContextValue>(
    () => ({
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
      clearCartLocal,
      addToCart,
      changeQuantity,
      removeFromCart,
      clearCart,
      replaceCartEmpty,
      getProductInCartQty,
      wishlist,
      wishlistLoaded,
      wishlistLoading,
      wishlistError,
      wishlistCount,
      wishlistAuthRequired,
      wishlistTogglingIds,
      refreshWishlist,
      clearWishlistLocal,
      toggleWishlist,
      removeWishlistItem,
      isWishlisted,
      addresses,
      addressesLoaded,
      addressesLoading,
      addressesError,
      addressesAuthRequired,
      selectedLocation,
      locationSelecting,
      locationError,
      refreshAddresses,
      clearAddressesLocal,
      saveAddress,
      removeAddress,
      makeDefaultAddress,
      selectLocationByAddress,
      selectLocationManual,
      clearSelectedLocation,
      notifications,
      unreadNotificationCount,
      notificationsLoading,
      notificationsError,
      notificationsAuthRequired,
      refreshNotifications,
      markNotificationAsRead,
      markAllNotificationsAsRead,
      clearNotificationsLocal,
      cartVisible,
      checkoutVisible,
      locationPickerVisible,
      reopenCheckoutAfterLocation,
      openCart,
      closeCart,
      openCheckout,
      closeCheckout,
      openLocationPicker,
      closeLocationPicker,
      clearReopenCheckoutAfterLocation,
      splashDone,
      markSplashDone,
      pendingDetectedLocation,
      clearPendingDetectedLocation,
      toastState,
      dialogState,
      showToast,
      dismissToast,
      showDialog,
      closeDialog,
    }),
    [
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
      clearCartLocal,
      addToCart,
      changeQuantity,
      removeFromCart,
      clearCart,
      replaceCartEmpty,
      getProductInCartQty,
      wishlist,
      wishlistLoaded,
      wishlistLoading,
      wishlistError,
      wishlistCount,
      wishlistAuthRequired,
      wishlistTogglingIds,
      refreshWishlist,
      clearWishlistLocal,
      toggleWishlist,
      removeWishlistItem,
      isWishlisted,
      addresses,
      addressesLoaded,
      addressesLoading,
      addressesError,
      addressesAuthRequired,
      selectedLocation,
      locationSelecting,
      locationError,
      refreshAddresses,
      clearAddressesLocal,
      saveAddress,
      removeAddress,
      makeDefaultAddress,
      selectLocationByAddress,
      selectLocationManual,
      clearSelectedLocation,
      notifications,
      unreadNotificationCount,
      notificationsLoading,
      notificationsError,
      notificationsAuthRequired,
      refreshNotifications,
      markNotificationAsRead,
      markAllNotificationsAsRead,
      clearNotificationsLocal,
      cartVisible,
      checkoutVisible,
      locationPickerVisible,
      reopenCheckoutAfterLocation,
      openCart,
      closeCart,
      openCheckout,
      closeCheckout,
      openLocationPicker,
      closeLocationPicker,
      clearReopenCheckoutAfterLocation,
      splashDone,
      markSplashDone,
      pendingDetectedLocation,
      clearPendingDetectedLocation,
      toastState,
      dialogState,
      showToast,
      dismissToast,
      showDialog,
      closeDialog,
    ]
  );

  return <StoreContext.Provider value={value}>{children}</StoreContext.Provider>;
}

export function useStore(): StoreContextValue {
  const ctx = useContext(StoreContext);
  if (!ctx) {
    throw new Error('useStore must be used within a StoreProvider');
  }
  return ctx;
}

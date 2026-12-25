import { AxiosError, create as createAxiosClient, isAxiosError } from 'axios';
import type { ProductFoodInfo } from './catalog';
import {
  AuthUser,
  clearAuthSession,
  getAuthToken,
  setStoredUser,
} from './auth-storage';

const PRODUCTION_API_BASE_URL = 'https://tipsycart.in';

function isLocalOrPrivateUrl(url: string): boolean {
  return /^https?:\/\/(localhost|127\.0\.0\.1|0\.0\.0\.0|10\.0\.2\.2|\[?::1\]?|10\.\d{1,3}\.\d{1,3}\.\d{1,3}|192\.168\.\d{1,3}\.\d{1,3}|172\.(1[6-9]|2\d|3[01])\.\d{1,3}\.\d{1,3}|[^/:]+\.local)(:\d+)?(\/|$)/i.test(
    url
  );
}

function resolveApiBaseUrl(): string {
  const envUrl =
    process.env.EXPO_PUBLIC_API_BASE_URL?.trim().replace(/\/+$/, '') || '';

  // Always enforce HTTPS public production URL across dev and release runtimes;
  // never allow localhost, 127.0.0.1, or private LAN IPs (including 10.x.x.x).
  if (!envUrl || !/^https:\/\//i.test(envUrl) || isLocalOrPrivateUrl(envUrl)) {
    return PRODUCTION_API_BASE_URL;
  }

  return envUrl;
}

export const API_BASE_URL = resolveApiBaseUrl();

export const apiClient = createAxiosClient({
  baseURL: API_BASE_URL,
  timeout: 15000,
  headers: {
    'Content-Type': 'application/json',
    Accept: 'application/json',
  },
});

export function setApiAuthToken(token: string | null): void {
  if (token) {
    apiClient.defaults.headers.common.Authorization = `Token ${token}`;
  } else {
    delete apiClient.defaults.headers.common.Authorization;
  }
}

apiClient.interceptors.request.use(async (config) => {
  const hasAuthHeader =
    typeof config.headers?.Authorization === 'string' &&
    config.headers.Authorization.length > 0;

  if (!hasAuthHeader) {
    const token = await getAuthToken();
    if (token) {
      config.headers.Authorization = `Token ${token}`;
    }
  }

  return config;
});

apiClient.interceptors.response.use(
  (response) => response,
  async (error) => {
    if (isAxiosError(error) && error.response?.status === 401) {
      const authHeader = error.config?.headers?.Authorization;
      if (typeof authHeader === 'string' && authHeader.startsWith('Token ')) {
        setApiAuthToken(null);
        await clearAuthSession();
      }
    }
    return Promise.reject(error);
  }
);

export type SendOtpPayload = {
  email: string;
  username?: string;
};

export type SendOtpResponse = {
  success: boolean;
  message?: string;
  error?: string;
  email?: string;
  cooldown?: number;
  expires_in?: number;
  cooldown_remaining?: number;
};

export type VerifyOtpPayload = {
  email: string;
  otp: string;
  username?: string;
};

export type VerifyOtpResponse = {
  success: boolean;
  message?: string;
  error?: string;
  token?: string;
  is_new_user?: boolean;
  user?: AuthUser;
  attempts?: number;
  max_attempts?: number;
};

export type ProfileResponse = {
  success: boolean;
  user?: AuthUser;
  error?: string;
  message?: string;
};

export type ParsedApiError = {
  message: string;
  status?: number;
  cooldownRemaining?: number;
};

export function parseApiError(
  error: unknown,
  fallbackMessage: string
): ParsedApiError {
  if (isAxiosError(error)) {
    const axiosError = error as AxiosError<Record<string, unknown>>;
    const status = axiosError.response?.status;
    const data = axiosError.response?.data;

    const serverMessage =
      typeof data?.error === 'string' && data.error.trim()
        ? data.error.trim()
        : typeof data?.message === 'string' && data.message.trim()
          ? data.message.trim()
          : '';

    const cooldownRemaining =
      typeof data?.cooldown_remaining === 'number'
        ? data.cooldown_remaining
        : undefined;

    if (serverMessage) {
      return { message: serverMessage, status, cooldownRemaining };
    }

    if (!axiosError.response) {
      const targetUrl = axiosError.config?.url
        ? `${API_BASE_URL}${axiosError.config.url}`
        : API_BASE_URL;
      const reason =
        axiosError.code === 'ECONNABORTED'
          ? 'Request timed out'
          : axiosError.code || axiosError.message || 'Network unreachable';
      console.warn('[API Network Error]', targetUrl, reason);
      const isDevRuntime = typeof __DEV__ !== 'undefined' && __DEV__;
      return {
        message: isDevRuntime
          ? `Could not connect to server (${API_BASE_URL} — ${reason}). Please check your internet connection.`
          : 'Could not connect to server. Please check your internet connection.',
        status,
      };
    }

    return {
      message: `${fallbackMessage} (HTTP ${status})`,
      status,
      cooldownRemaining,
    };
  }

  if (error instanceof Error && error.message) {
    return { message: error.message };
  }

  return { message: fallbackMessage };
}

export async function sendEmailOtp(
  payload: SendOtpPayload
): Promise<SendOtpResponse> {
  const body: Record<string, string> = {
    email: payload.email.trim().toLowerCase(),
  };
  if (payload.username?.trim()) {
    body.username = payload.username.trim();
  }

  const response = await apiClient.post<SendOtpResponse>(
    '/accounts/api/auth/send-otp/',
    body
  );
  return response.data;
}

export async function verifyEmailOtp(
  payload: VerifyOtpPayload
): Promise<VerifyOtpResponse> {
  const body: Record<string, string> = {
    email: payload.email.trim().toLowerCase(),
    otp: payload.otp.trim(),
  };
  if (payload.username?.trim()) {
    body.username = payload.username.trim();
  }

  const response = await apiClient.post<VerifyOtpResponse>(
    '/accounts/api/auth/verify-otp/',
    body
  );
  return response.data;
}

export async function fetchCustomerProfile(
  tokenOverride?: string
): Promise<ProfileResponse> {
  const response = await apiClient.get<ProfileResponse>(
    '/accounts/api/profile/',
    tokenOverride
      ? {
          headers: {
            Authorization: `Token ${tokenOverride}`,
          },
        }
      : undefined
  );
  return response.data;
}

export async function updateCustomerProfile(
  payload: {
    first_name?: string;
    last_name?: string;
    username?: string;
  },
  tokenOverride?: string
): Promise<ProfileResponse> {
  const response = await apiClient.patch<ProfileResponse>(
    '/accounts/api/profile/',
    payload,
    tokenOverride
      ? {
          headers: {
            Authorization: `Token ${tokenOverride}`,
          },
        }
      : undefined
  );
  return response.data;
}

export async function logoutCustomer(tokenOverride?: string): Promise<void> {
  await apiClient.post(
    '/accounts/api/logout/',
    {},
    tokenOverride
      ? {
          headers: {
            Authorization: `Token ${tokenOverride}`,
          },
        }
      : undefined
  );
}

export type WishlistProductSummary = {
  id: number;
  name: string;
  brand: string;
  pack_size: string;
  pieces_count: number | null;
  price: string;
  original_price: string;
  discount_percentage: number;
  image_url: string;
  in_stock: boolean;
  is_purchasable: boolean;
  is_variable?: boolean;
  variant_title?: string;
  barcode?: string;
  food_info?: ProductFoodInfo | null;
  url: string;
};

export type WishlistItemRecord = {
  id: number;
  product_id: number;
  variant_id: number | null;
  added_at: string;
  product: WishlistProductSummary;
};

export type WishlistListResponse = {
  success: boolean;
  count: number;
  items: WishlistItemRecord[];
  error?: string;
};

export type WishlistMutationResponse = {
  success: boolean;
  in_wishlist?: boolean;
  item_id?: number;
  product_id?: number;
  variant_id?: number | null;
  count: number;
  item?: WishlistItemRecord;
  error?: string;
};

function authHeaderConfig(tokenOverride?: string) {
  return tokenOverride
    ? {
        headers: {
          Authorization: `Token ${tokenOverride}`,
        },
      }
    : undefined;
}

export async function fetchWishlist(
  tokenOverride?: string
): Promise<WishlistListResponse> {
  const response = await apiClient.get<WishlistListResponse>(
    '/api/customer/wishlist/',
    authHeaderConfig(tokenOverride)
  );
  return response.data;
}

export async function addWishlistItem(
  payload: { product_id: number; variant_id?: number | null },
  tokenOverride?: string
): Promise<WishlistMutationResponse> {
  const body: { product_id: number; variant_id?: number } = {
    product_id: payload.product_id,
  };
  if (payload.variant_id != null) {
    body.variant_id = payload.variant_id;
  }
  const response = await apiClient.post<WishlistMutationResponse>(
    '/api/customer/wishlist/',
    body,
    authHeaderConfig(tokenOverride)
  );
  return response.data;
}

export async function toggleWishlistItem(
  payload: { product_id: number; variant_id?: number | null },
  tokenOverride?: string
): Promise<WishlistMutationResponse> {
  const body: { product_id: number; variant_id?: number } = {
    product_id: payload.product_id,
  };
  if (payload.variant_id != null) {
    body.variant_id = payload.variant_id;
  }
  const response = await apiClient.post<WishlistMutationResponse>(
    '/api/customer/wishlist/toggle/',
    body,
    authHeaderConfig(tokenOverride)
  );
  return response.data;
}

export async function deleteWishlistItem(
  itemId: number,
  tokenOverride?: string
): Promise<WishlistMutationResponse> {
  const response = await apiClient.delete<WishlistMutationResponse>(
    `/api/customer/wishlist/${itemId}/`,
    authHeaderConfig(tokenOverride)
  );
  return response.data;
}

export type ServerCartItemRecord = {
  product_id: number;
  id: number;
  variant_id: number | null;
  cart_item_id: number;
  name: string;
  variant_title: string;
  variant_name: string;
  full_name: string;
  colour: string;
  size: string;
  sku: string;
  price: string;
  quantity: number;
  subtotal: string;
  image_url: string;
  in_stock: boolean;
};

export type ServerCartResponse = {
  items: ServerCartItemRecord[];
  total: string;
  count: number;
};

export type ServerCartMutationResponse = {
  success: boolean;
  message?: string;
  error?: string;
  cart_count: number;
  quantity?: number;
  product_id?: number;
  variant_id?: number | null;
  cart_item_id?: number;
};

export async function fetchServerCart(
  tokenOverride?: string
): Promise<ServerCartResponse> {
  const response = await apiClient.get<ServerCartResponse>(
    '/orders/cart/',
    authHeaderConfig(tokenOverride)
  );
  return response.data;
}

export async function addServerCartItem(
  payload: {
    product_id: number;
    quantity?: number;
    variant_id?: number | null;
  },
  tokenOverride?: string
): Promise<ServerCartMutationResponse> {
  const body: {
    product_id: number;
    quantity: number;
    variant_id?: number | null;
  } = {
    product_id: payload.product_id,
    quantity: payload.quantity ?? 1,
  };
  if (payload.variant_id != null) {
    body.variant_id = payload.variant_id;
  }
  const response = await apiClient.post<ServerCartMutationResponse>(
    '/orders/cart/add/',
    body,
    authHeaderConfig(tokenOverride)
  );
  return response.data;
}

export async function removeServerCartItem(
  payload: {
    product_id?: number;
    variant_id?: number | null;
    cart_item_id?: number | null;
  },
  tokenOverride?: string
): Promise<ServerCartMutationResponse> {
  const body: {
    product_id?: number;
    variant_id?: number | null;
    cart_item_id?: number;
  } = {};
  if (payload.cart_item_id != null) {
    body.cart_item_id = payload.cart_item_id;
  }
  if (payload.product_id != null) {
    body.product_id = payload.product_id;
  }
  if (payload.variant_id != null) {
    body.variant_id = payload.variant_id;
  }
  const response = await apiClient.post<ServerCartMutationResponse>(
    '/orders/cart/remove/',
    body,
    authHeaderConfig(tokenOverride)
  );
  return response.data;
}

export async function clearServerCart(
  tokenOverride?: string
): Promise<ServerCartMutationResponse> {
  const response = await apiClient.post<ServerCartMutationResponse>(
    '/orders/cart/clear/',
    {},
    authHeaderConfig(tokenOverride)
  );
  return response.data;
}

export type ApplyCouponCartItem = {
  product_id: number;
  variant_id?: number | null;
  quantity: number;
};

export type ApplyCouponResponse = {
  success: boolean;
  code: string;
  discount_type: string;
  discount_value: string;
  discount_amount: string;
  subtotal: string;
  item_total?: string;
  tax_amount?: string;
  delivery_fee?: string;
  rider_tip?: string;
  eligible_subtotal: string;
  new_total: string;
  payable_total?: string;
  message?: string;
  error?: string;
};

export async function applyCouponCode(
  payload: {
    code: string;
    items?: ApplyCouponCartItem[];
    rider_tip?: string | number;
  },
  tokenOverride?: string
): Promise<ApplyCouponResponse> {
  const body: {
    code: string;
    items?: ApplyCouponCartItem[];
    rider_tip?: string | number;
  } = {
    code: payload.code.trim().toUpperCase(),
  };
  if (payload.items && payload.items.length > 0) {
    body.items = payload.items;
  }
  if (payload.rider_tip !== undefined) {
    body.rider_tip = payload.rider_tip;
  }
  const response = await apiClient.post<ApplyCouponResponse>(
    '/orders/api/apply-coupon/',
    body,
    authHeaderConfig(tokenOverride)
  );
  return response.data;
}

export type NotificationRecord = {
  id: number;
  role: string;
  event_type: string;
  order_id: number | null;
  title: string;
  message: string;
  action_url: string;
  metadata: Record<string, unknown>;
  is_read: boolean;
  created_at: string;
  created_at_display: string;
};

export type NotificationsFeedResponse = {
  ok: boolean;
  role: string;
  unread_count: number;
  latest_id: number;
  notifications: NotificationRecord[];
  error?: string;
};

export type MarkNotificationReadResponse = {
  ok: boolean;
  id: number;
  unread_count: number;
  error?: string;
};

export type MarkAllNotificationsReadResponse = {
  ok: boolean;
  role: string;
  marked_count: number;
  unread_count: number;
  error?: string;
};

export async function fetchNotificationsFeed(
  options: {
    filter?: 'all' | 'unread';
    limit?: number;
    sinceId?: number;
  } = {},
  tokenOverride?: string
): Promise<NotificationsFeedResponse> {
  const params: Record<string, string | number> = {
    role: 'customer',
    limit: options.limit ?? 40,
  };
  if (options.filter === 'unread') {
    params.filter = 'unread';
  }
  if (options.sinceId && options.sinceId > 0) {
    params.since_id = options.sinceId;
  }
  const response = await apiClient.get<NotificationsFeedResponse>(
    '/api/notifications/',
    {
      ...authHeaderConfig(tokenOverride),
      params,
    }
  );
  return response.data;
}

export async function markNotificationRead(
  notifId: number,
  tokenOverride?: string
): Promise<MarkNotificationReadResponse> {
  const response = await apiClient.post<MarkNotificationReadResponse>(
    `/api/notifications/${notifId}/read/`,
    {},
    authHeaderConfig(tokenOverride)
  );
  return response.data;
}

export async function markAllNotificationsRead(
  tokenOverride?: string
): Promise<MarkAllNotificationsReadResponse> {
  const response = await apiClient.post<MarkAllNotificationsReadResponse>(
    '/api/notifications/read-all/',
    { role: 'customer' },
    authHeaderConfig(tokenOverride)
  );
  return response.data;
}

export type OrderStepItem = {
  num: number;
  name: string;
  desc: string;
  icon: string;
  state: 'completed' | 'active' | 'pending' | string;
};

export type OrderStepInfo = {
  step_num: number;
  total_steps: number;
  remaining: number;
  status_label: string;
  next_step_label: string;
  percent: number;
  is_cancelled: boolean;
  is_delivered: boolean;
  steps: OrderStepItem[];
};

export type OrderEtaDisplay = {
  time: string;
  sub: string;
};

export type CancelOrderResponse = {
  success: boolean;
  message?: string;
  error?: string;
  order_id?: number;
  status?: string;
};

export type OrderTrackingPayload = {
  success: boolean;
  viewer_role?: string;
  order_id: number;
  order_status: string;
  assignment_status: string | null;
  tracking_active: boolean;
  is_terminal: boolean;
  is_stale: boolean;
  status_message: string;
  step_info?: OrderStepInfo;
  eta_display?: OrderEtaDisplay;
  store?: {
    name: string;
    address: string;
    latitude: number;
    longitude: number;
  } | null;
  destination: {
    latitude: number;
    longitude: number;
    city: string;
    pincode: string;
  } | null;
  driver: {
    name: string;
    phone?: string;
    vehicle_type: string;
    vehicle_number: string;
  } | null;
  driver_location: {
    latitude: number;
    longitude: number;
    accuracy_meters: number | null;
    updated_at: string | null;
    age_seconds: number;
    stale: boolean;
  } | null;
  distance_km: number | null;
  eta_minutes: number | null;
  route_provider?: string;
  google_maps_search_url?: string;
  google_maps_directions_url?: string;
  rider_tip?: string;
  tip_released?: boolean;
  address_label?: string;
  delivery_instructions?: string;
  has_building_photo?: boolean;
  building_photo_url?: string;
  error?: string;
};

export async function cancelCustomerOrder(
  orderId: number,
  tokenOverride?: string
): Promise<CancelOrderResponse> {
  const response = await apiClient.post<CancelOrderResponse>(
    `/orders/api/cancel/${orderId}/`,
    {},
    authHeaderConfig(tokenOverride)
  );
  return response.data;
}

export async function fetchOrderLiveTracking(
  orderId: number,
  tokenOverride?: string
): Promise<OrderTrackingPayload> {
  const response = await apiClient.get<OrderTrackingPayload>(
    `/orders/api/track/${orderId}/`,
    authHeaderConfig(tokenOverride)
  );
  return response.data;
}

export type RazorpayCreateOrderPayload = {
  full_name: string;
  phone: string;
  address: string;
  city: string;
  state: string;
  pincode: string;
  delivery_address_id?: number;
  delivery_latitude?: string;
  delivery_longitude?: string;
  coupon_code?: string;
  callback_url?: string;
  clear_cart?: boolean;
  items: { product_id: number; variant_id?: number; quantity: number }[];
};

export type RazorpayCreateOrderResponse = {
  success: boolean;
  code?: string;
  error?: string;
  razorpay_order_id?: string;
  key_id?: string;
  amount_paise?: number;
  amount_display?: string;
  subtotal?: string;
  discount_amount?: string;
  coupon_code?: string;
  currency?: string;
  checkout_url?: string;
  prefill?: {
    name?: string;
    contact?: string;
    email?: string;
  };
};

export type RazorpayVerifyPayload = {
  razorpay_order_id: string;
  razorpay_payment_id: string;
  razorpay_signature: string;
};

export type RazorpayVerifyResponse = {
  success: boolean;
  message?: string;
  error?: string;
  order_id?: number;
  subtotal?: string;
  discount_amount?: string;
  coupon_code?: string;
  total_amount?: string;
  status?: string;
  payment_method?: string;
  payment_status?: string;
  razorpay_order_id?: string;
  razorpay_payment_id?: string;
};

export async function createRazorpayOrder(
  payload: RazorpayCreateOrderPayload,
  tokenOverride?: string
): Promise<RazorpayCreateOrderResponse> {
  const response = await apiClient.post<RazorpayCreateOrderResponse>(
    '/orders/api/payments/razorpay/create-order/',
    payload,
    authHeaderConfig(tokenOverride)
  );
  return response.data;
}

export async function verifyRazorpayPayment(
  payload: RazorpayVerifyPayload,
  tokenOverride?: string
): Promise<RazorpayVerifyResponse> {
  const response = await apiClient.post<RazorpayVerifyResponse>(
    '/orders/api/payments/razorpay/verify/',
    payload,
    authHeaderConfig(tokenOverride)
  );
  return response.data;
}

export type FAQItemRecord = {
  id: number;
  question: string;
  answer: string;
};

export type FAQsResponse = {
  success: boolean;
  faqs: FAQItemRecord[];
  support?: {
    email?: string;
    phone?: string;
    address?: string;
    operating_hours?: string;
  };
};

export type ContactTopic = 'product' | 'order' | 'delivery' | 'other';

export type ContactSupportPayload = {
  name: string;
  email: string;
  subject: ContactTopic;
  message: string;
};

export type ContactSupportResponse = {
  success: boolean;
  message?: string;
  error?: string;
};

export async function fetchFaqs(): Promise<FAQsResponse> {
  const response = await apiClient.get<FAQsResponse>('/api/faqs/');
  return response.data;
}

export async function submitContactSupport(
  payload: ContactSupportPayload
): Promise<ContactSupportResponse> {
  const response = await apiClient.post<ContactSupportResponse>(
    '/api/contact/',
    payload
  );
  return response.data;
}

export type TrackOrderLookupResponse = {
  success: boolean;
  order_id: number;
  status: string;
  created_at: string;
  item_total?: string;
  tax_amount?: string;
  delivery_fee?: string;
  rider_tip?: string;
  tip_released?: boolean;
  discount_amount?: string;
  coupon_code?: string;
  total_amount: string;
  payment_method: string;
  payment_status?: string;
  address_label?: string;
  delivery_instructions?: string;
  has_building_photo?: boolean;
  building_photo_url?: string;
  step_info?: OrderStepInfo;
  eta_display?: OrderEtaDisplay;
  can_view_live_tracking: boolean;
  privacy_protected: boolean;
  customer_label: string;
  delivery_area: string;
  live_tracking: OrderTrackingPayload | null;
  error?: string;
};

export async function trackOrderById(
  orderId: string | number,
  tokenOverride?: string
): Promise<TrackOrderLookupResponse> {
  const cleanId = encodeURIComponent(String(orderId).trim().replace(/^#/, ''));
  const response = await apiClient.get<TrackOrderLookupResponse>(
    `/api/track-order/?order_id=${cleanId}`,
    authHeaderConfig(tokenOverride)
  );
  return response.data;
}

export type NewsletterSubscribeResponse = {
  success: boolean;
  already_subscribed?: boolean;
  email?: string;
  message?: string;
  error?: string;
};

export async function subscribeToNewsletter(
  email: string
): Promise<NewsletterSubscribeResponse> {
  const response = await apiClient.post<NewsletterSubscribeResponse>(
    '/api/newsletter/subscribe/',
    { email }
  );
  return response.data;
}

export type ForgotPasswordSendOTPResponse = {
  success: boolean;
  message?: string;
  error?: string;
  email?: string;
  cooldown?: number;
  retry_after?: number;
};

export type ForgotPasswordVerifyOTPResponse = {
  success: boolean;
  message?: string;
  error?: string;
  reset_token?: string;
  email?: string;
};

export type ResetPasswordResponse = {
  success: boolean;
  message?: string;
  error?: string;
};

export async function sendForgotPasswordOtp(
  email: string
): Promise<ForgotPasswordSendOTPResponse> {
  const response = await apiClient.post<ForgotPasswordSendOTPResponse>(
    '/accounts/api/auth/forgot-password/send-otp/',
    { email }
  );
  return response.data;
}

export async function verifyForgotPasswordOtp(
  email: string,
  otp: string
): Promise<ForgotPasswordVerifyOTPResponse> {
  const response = await apiClient.post<ForgotPasswordVerifyOTPResponse>(
    '/accounts/api/auth/forgot-password/verify-otp/',
    { email, otp }
  );
  return response.data;
}

export async function resetAccountPassword(
  resetToken: string,
  newPassword: string,
  confirmPassword: string
): Promise<ResetPasswordResponse> {
  const response = await apiClient.post<ResetPasswordResponse>(
    '/accounts/api/auth/reset-password/',
    {
      reset_token: resetToken,
      new_password: newPassword,
      confirm_password: confirmPassword,
    }
  );
  return response.data;
}

export async function hydrateAuthSession(): Promise<AuthUser | null> {
  const token = await getAuthToken();
  if (!token) {
    setApiAuthToken(null);
    return null;
  }

  setApiAuthToken(token);

  try {
    const profile = await fetchCustomerProfile(token);
    if (profile.success && profile.user) {
      await setStoredUser(profile.user);
      return profile.user;
    }
  } catch (error) {
    const parsed = parseApiError(error, 'Session check failed.');
    if (parsed.status === 401) {
      setApiAuthToken(null);
      await clearAuthSession();
      return null;
    }
  }

  return null;
}

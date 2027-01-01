import React, { useCallback, useEffect, useRef, useState } from 'react';
import {
  ActivityIndicator,
  Linking,
  Modal,
  Pressable,
  RefreshControl,
  ScrollView,
  StatusBar,
  StyleSheet,
  Text,
  View,
} from 'react-native';
import { SafeAreaView, useSafeAreaInsets } from 'react-native-safe-area-context';
import { useFocusEffect, useLocalSearchParams, useRouter } from 'expo-router';
import { RiderTrackingMap } from '@/components/rider-tracking-map';
import { useStore } from '@/context/store-context';
import { useResponsiveLayout } from '@/hooks/use-responsive-layout';
import {
  apiClient,
  cancelCustomerOrder,
  fetchOrderLiveTracking,
  OrderEtaDisplay,
  OrderStepInfo,
  OrderTrackingPayload,
  parseApiError,
  setApiAuthToken,
} from '@/services/api';
import { getAuthToken } from '@/services/auth-storage';

type OrderItem = {
  product_name: string;
  variant_name?: string;
  price: string;
  quantity: number;
  subtotal: string;
};

type Order = {
  id: number;
  item_total?: string;
  tax_amount?: string;
  delivery_fee?: string;
  rider_tip?: string;
  tip_released?: boolean;
  total_amount: string;
  discount_amount?: string;
  coupon_code?: string;
  status: string;
  payment_method: string;
  payment_status?: string;
  razorpay_payment_id?: string;
  created_at: string;
  full_name?: string;
  phone?: string;
  address_label?: string;
  delivery_instructions?: string;
  has_building_photo?: boolean;
  building_photo_url?: string;
  address?: string;
  city?: string;
  state?: string;
  pincode?: string;
  can_cancel?: boolean;
  step_info?: OrderStepInfo;
  eta_display?: OrderEtaDisplay;
  driver?: {
    name: string;
    phone?: string;
    vehicle_type: string;
    vehicle_number: string;
  } | null;
  items: OrderItem[];
};

const TERMINAL_STATUSES = ['Delivered', 'Cancelled', 'Delivery Failed', 'Rejected'];
const CANCELLED_STATUSES = ['Cancelled', 'Delivery Failed', 'Rejected'];

type OrderFilterTab = 'active' | 'completed' | 'cancelled';

export default function OrdersScreen() {
  const insets = useSafeAreaInsets();
  const layout = useResponsiveLayout();
  const router = useRouter();
  const params = useLocalSearchParams<{ orderId?: string }>();
  const {
    refreshHomepage,
    refreshProducts,
    refreshNotifications,
    cartCount,
    openCart,
    showToast,
    showDialog,
  } = useStore();

  const [orders, setOrders] = useState<Order[]>([]);
  const [loading, setLoading] = useState(true);
  const [refreshing, setRefreshing] = useState(false);
  const [error, setError] = useState('');
  const [expandedOrders, setExpandedOrders] = useState<
    Record<number, boolean>
  >({});
  const [cancellingId, setCancellingId] = useState<number | null>(null);
  const [orderFilter, setOrderFilter] = useState<OrderFilterTab>('active');

  const [trackingOrderId, setTrackingOrderId] = useState<number | null>(null);
  const [trackingData, setTrackingData] = useState<OrderTrackingPayload | null>(null);
  const [trackingLoading, setTrackingLoading] = useState(false);
  const [trackingError, setTrackingError] = useState('');
  const trackingTerminalRef = useRef(false);

  useEffect(() => {
    const requestedId = Number(params.orderId);
    if (Number.isInteger(requestedId) && requestedId > 0) {
      const matched = orders.find((o) => o.id === requestedId);
      const timer = setTimeout(() => {
        setExpandedOrders((prev) => ({ ...prev, [requestedId]: true }));
        if (matched) {
          if (matched.status === 'Delivered') {
            setOrderFilter('completed');
          } else if (CANCELLED_STATUSES.includes(matched.status)) {
            setOrderFilter('cancelled');
          } else {
            setOrderFilter('active');
          }
        }
      }, 0);
      return () => clearTimeout(timer);
    }
    return undefined;
  }, [params.orderId, orders]);

  const loadOrders = useCallback(async () => {
    try {
      setError('');

      const token = await getAuthToken();

      if (!token) {
        setApiAuthToken(null);
        setOrders([]);
        setError('Please login to view your orders.');
        return;
      }

      setApiAuthToken(token);

      const response = await apiClient.get<{
        success: boolean;
        orders?: Order[];
        error?: string;
      }>('/accounts/api/my-orders/', {
        headers: {
          Authorization: `Token ${token}`,
        },
      });

      const data = response.data;

      if (!data.success) {
        throw new Error(data.error || 'Could not load orders.');
      }

      setOrders(data.orders || []);
    } catch (err) {
      const parsed = parseApiError(err, 'Could not load orders.');
      if (parsed.status === 401) {
        setOrders([]);
        setError('Your session has expired. Please login again.');
        return;
      }
      setError(parsed.message);
    } finally {
      setLoading(false);
      setRefreshing(false);
    }
  }, []);

  useFocusEffect(
    useCallback(() => {
      setLoading(true);
      void loadOrders();
    }, [loadOrders])
  );

  const loadLiveTracking = useCallback(async (orderId: number, silent = false) => {
    try {
      if (!silent) {
        setTrackingLoading(true);
      }
      setTrackingError('');
      const token = await getAuthToken();
      if (!token) {
        setTrackingError('Please login to view live tracking.');
        return;
      }
      const data = await fetchOrderLiveTracking(orderId, token);
      if (!data?.success) {
        throw new Error(data?.error || 'Could not load live tracking.');
      }
      trackingTerminalRef.current = Boolean(data.is_terminal);
      setTrackingData(data);
    } catch (err) {
      const parsed = parseApiError(err, 'Could not load live tracking.');
      setTrackingError(parsed.message);
    } finally {
      setTrackingLoading(false);
    }
  }, []);

  useEffect(() => {
    if (trackingOrderId == null) {
      return;
    }

    let cancelled = false;
    const pollTracking = async () => {
      try {
        const token = await getAuthToken();
        if (cancelled) {
          return;
        }
        if (!token) {
          setTrackingError('Please login to view live tracking.');
          return;
        }
        const data = await fetchOrderLiveTracking(trackingOrderId, token);
        if (cancelled) {
          return;
        }
        if (!data?.success) {
          throw new Error(data?.error || 'Could not load live tracking.');
        }
        trackingTerminalRef.current = Boolean(data.is_terminal);
        setTrackingData(data);
        setTrackingError('');
      } catch (err) {
        if (cancelled) {
          return;
        }
        const parsed = parseApiError(err, 'Could not load live tracking.');
        setTrackingError(parsed.message);
      } finally {
        if (!cancelled) {
          setTrackingLoading(false);
        }
      }
    };

    void pollTracking();
    const interval = setInterval(() => {
      if (trackingTerminalRef.current) {
        return;
      }
      void pollTracking();
    }, 10000);

    return () => {
      cancelled = true;
      clearInterval(interval);
    };
  }, [trackingOrderId]);

  const onRefresh = () => {
    setRefreshing(true);
    void loadOrders();
  };

  const toggleDetails = (orderId: number) => {
    setExpandedOrders((previous) => ({
      ...previous,
      [orderId]: !previous[orderId],
    }));
  };

  const handleCancelOrder = (order: Order) => {
    showDialog({
      title: `Cancel Order #${order.id}?`,
      message: 'Are you sure you want to cancel this order? Product stock and any applied coupon will be restored.',
      tone: 'warning',
      buttons: [
        { text: 'Keep Order', style: 'cancel' },
        {
          text: 'Cancel Order',
          style: 'destructive',
          onPress: () => {
            void (async () => {
              try {
                setCancellingId(order.id);
                const token = await getAuthToken();
                if (!token) {
                  showDialog({
                    title: 'Login Required',
                    message: 'Please sign in to cancel your order.',
                    tone: 'warning',
                  });
                  return;
                }
                const res = await cancelCustomerOrder(order.id, token);
                if (!res?.success) {
                  throw new Error(res?.error || 'Could not cancel order.');
                }
                showToast(
                  'Order Cancelled',
                  res.message || `Order #${order.id} cancelled successfully.`,
                  'success'
                );
                await Promise.allSettled([
                  loadOrders(),
                  refreshHomepage(),
                  refreshProducts(),
                  refreshNotifications(token),
                ]);
              } catch (err) {
                const parsed = parseApiError(err, 'Could not cancel order.');
                showDialog({
                  title: 'Cancellation Failed',
                  message: parsed.message,
                  tone: 'error',
                });
              } finally {
                setCancellingId(null);
              }
            })();
          },
        },
      ],
    });
  };

  const formatDate = (date: string) => {
    const parsed = new Date(date);

    if (Number.isNaN(parsed.getTime())) return date;

    return parsed.toLocaleString('en-IN', {
      day: '2-digit',
      month: 'short',
      year: 'numeric',
      hour: '2-digit',
      minute: '2-digit',
    });
  };

  const getStatusColor = (status: string) => {
    switch (status) {
      case 'Delivered':
        return {
          color: '#16834A',
          backgroundColor: '#E6F6EC',
        };
      case 'Cancelled':
      case 'Delivery Failed':
        return {
          color: '#C62828',
          backgroundColor: '#FDEAEA',
        };
      case 'Out for Delivery':
      case 'Picked Up':
      case 'Assigned':
      case 'Accepted':
        return {
          color: '#1769AA',
          backgroundColor: '#E7F1FC',
        };
      case 'Confirmed':
      case 'Processing':
      case 'Packed':
        return {
          color: '#8A6100',
          backgroundColor: '#FFF3D6',
        };
      default:
        return {
          color: '#A65B00',
          backgroundColor: '#FFF0DC',
        };
    }
  };

  const getPaymentLabel = (method: string) => {
    switch (method) {
      case 'COD':
        return 'Cash on Delivery';
      case 'UPI':
        return 'UPI / Online Payment';
      case 'Pending':
        return 'Payment Pending';
      default:
        return method || 'Not specified';
    }
  };

  const renderTracking = (order: Order) => {
    if (order.status === 'Cancelled' || order.step_info?.is_cancelled) {
      return (
        <View style={styles.cancelledBox}>
          <Text style={styles.cancelledTitle}>✕ Order Cancelled</Text>
          <Text style={styles.cancelledText}>
            This order has been cancelled.
          </Text>
        </View>
      );
    }

    if (order.status === 'Delivery Failed') {
      return (
        <View style={styles.cancelledBox}>
          <Text style={styles.cancelledTitle}>⚠️ Delivery Failed</Text>
          <Text style={styles.cancelledText}>
            Delivery could not be completed. Please contact support if you need help.
          </Text>
        </View>
      );
    }

    const steps = order.step_info?.steps ?? [];

    return (
      <View style={styles.trackingContainer}>
        {order.eta_display ? (
          <View style={styles.etaBox}>
            <Text style={styles.etaTime}>{order.eta_display.time}</Text>
            <Text style={styles.etaSub}>{order.eta_display.sub}</Text>
          </View>
        ) : null}

        {steps.map((step, index) => {
          const completed = step.state === 'completed' || step.state === 'active';
          const isCurrent = step.state === 'active';
          const isDone = step.state === 'completed';

          return (
            <View key={step.num} style={styles.trackingStep}>
              <View style={styles.timelineColumn}>
                <View
                  style={[
                    styles.timelineCircle,
                    completed && styles.timelineCircleActive,
                    isCurrent && styles.timelineCircleCurrent,
                  ]}
                >
                  <Text
                    style={[
                      styles.timelineCheck,
                      completed && styles.timelineCheckActive,
                    ]}
                  >
                    {isDone ? '✓' : isCurrent ? '●' : ''}
                  </Text>
                </View>

                {index !== steps.length - 1 && (
                  <View
                    style={[
                      styles.timelineLine,
                      isDone && styles.timelineLineActive,
                    ]}
                  />
                )}
              </View>

              <View style={styles.trackingTextContainer}>
                <Text
                  style={[
                    styles.trackingLabel,
                    completed && styles.trackingLabelActive,
                  ]}
                >
                  {step.icon} {step.name}
                </Text>
                <Text style={styles.trackingDesc}>{step.desc}</Text>
                {isCurrent ? (
                  <Text style={styles.currentStatus}>Current stage</Text>
                ) : null}
              </View>
            </View>
          );
        })}

        {steps.length === 0 ? (
          <Text style={styles.unknownStatus}>Current status: {order.status}</Text>
        ) : null}
      </View>
    );
  };

  const activeOrders = orders.filter((o) => !TERMINAL_STATUSES.includes(o.status));
  const completedOrders = orders.filter((o) => o.status === 'Delivered');
  const cancelledOrders = orders.filter((o) => CANCELLED_STATUSES.includes(o.status));

  const filteredOrders =
    orderFilter === 'completed'
      ? completedOrders
      : orderFilter === 'cancelled'
        ? cancelledOrders
        : activeOrders;

  return (
    <SafeAreaView style={styles.container} edges={['top', 'bottom', 'left', 'right']}>
      <StatusBar barStyle="dark-content" />

      <View style={styles.header}>
        <View style={[styles.headerInner, { maxWidth: layout.readingMaxWidth }]}>
          <Pressable onPress={() => router.back()} hitSlop={8}>
            <Text style={styles.back}>‹ Back</Text>
          </Pressable>

          <Text style={styles.title} numberOfLines={1}>
            My Orders
          </Text>

          <Pressable style={styles.cartHeaderPill} onPress={openCart} hitSlop={8}>
            <Text style={styles.cartHeaderPillText} maxFontSizeMultiplier={1.25}>
              🛒 {cartCount > 0 ? `(${cartCount})` : ''}
            </Text>
          </Pressable>
        </View>
      </View>

      {!loading && !error && orders.length > 0 ? (
        <View style={styles.filterBarShell}>
          <View style={[styles.filterBar, { maxWidth: layout.readingMaxWidth }]}>
          {(
            [
              { key: 'active', label: `Active (${activeOrders.length})` },
              { key: 'completed', label: `Completed (${completedOrders.length})` },
              { key: 'cancelled', label: `Cancelled (${cancelledOrders.length})` },
            ] as const
          ).map((tab) => {
            const active = orderFilter === tab.key;
            return (
              <Pressable
                key={tab.key}
                style={[styles.filterTab, active && styles.filterTabActive]}
                onPress={() => setOrderFilter(tab.key)}
              >
                <Text
                  style={[
                    styles.filterTabText,
                    active && styles.filterTabTextActive,
                  ]}
                >
                  {tab.label}
                </Text>
              </Pressable>
            );
          })}
          </View>
        </View>
      ) : null}

      {loading ? (
        <View style={styles.center}>
          <ActivityIndicator size="large" color="#F97316" />
          <Text style={styles.muted}>Loading your orders...</Text>
        </View>
      ) : error ? (
        <View style={styles.center}>
          <Text style={styles.emptyIcon}>📦</Text>
          <Text style={styles.emptyTitle}>Unable to load orders</Text>
          <Text style={styles.muted}>{error}</Text>

          <Pressable
            style={styles.button}
            onPress={() => router.push('/login')}
          >
            <Text style={styles.buttonText}>Login</Text>
          </Pressable>

          <Pressable style={styles.retryButton} onPress={onRefresh}>
            <Text style={styles.retryText}>Try Again</Text>
          </Pressable>
        </View>
      ) : orders.length === 0 ? (
        <ScrollView
          contentContainerStyle={styles.center}
          refreshControl={
            <RefreshControl refreshing={refreshing} onRefresh={onRefresh} />
          }
        >
          <Text style={styles.emptyIcon}>🛍️</Text>
          <Text style={styles.emptyTitle}>No Orders Yet</Text>

          <Text style={styles.muted}>
            Your orders will appear here after you place an order while logged in.
          </Text>

          <Pressable
            style={styles.button}
            onPress={() => router.replace('/' as any)}
          >
            <Text style={styles.buttonText}>Start Shopping</Text>
          </Pressable>
        </ScrollView>
      ) : filteredOrders.length === 0 ? (
        <ScrollView
          contentContainerStyle={styles.center}
          refreshControl={
            <RefreshControl refreshing={refreshing} onRefresh={onRefresh} />
          }
        >
          <Text style={styles.emptyIcon}>📦</Text>
          <Text style={styles.emptyTitle}>
            {orderFilter === 'active'
              ? 'No Active Orders'
              : orderFilter === 'completed'
                ? 'No Completed Orders'
                : 'No Cancelled Orders'}
          </Text>
          <Text style={styles.muted}>
            {orderFilter === 'active'
              ? 'Your newly placed and in-progress orders will appear here.'
              : orderFilter === 'completed'
                ? 'Delivered orders will appear here.'
                : 'Cancelled or failed orders will appear here.'}
          </Text>
          {orderFilter === 'active' ? (
            <Pressable
              style={styles.button}
              onPress={() => router.replace('/' as any)}
            >
              <Text style={styles.buttonText}>Start Shopping</Text>
            </Pressable>
          ) : null}
        </ScrollView>
      ) : (
        <ScrollView
          contentContainerStyle={[
            styles.list,
            {
              paddingHorizontal: layout.horizontalPadding,
              maxWidth: layout.readingMaxWidth,
              width: '100%',
              alignSelf: 'center',
            },
          ]}
          refreshControl={
            <RefreshControl refreshing={refreshing} onRefresh={onRefresh} />
          }
        >
          <Text style={styles.count}>
            {filteredOrders.length} {orderFilter} order{filteredOrders.length !== 1 ? 's' : ''}
          </Text>

          {filteredOrders.map((order) => {
            const expanded = !!expandedOrders[order.id];
            const statusStyle = getStatusColor(order.status);
            const canCancel =
              typeof order.can_cancel === 'boolean'
                ? order.can_cancel
                : order.status === 'Pending' || order.status === 'Confirmed';
            const isTerminal = TERMINAL_STATUSES.includes(order.status);
            const isCancellingThis = cancellingId === order.id;

            return (
              <View key={order.id} style={styles.orderCard}>
                <View style={styles.orderTop}>
                  <View style={{ flex: 1 }}>
                    <Text style={styles.orderId}>Order #{order.id}</Text>
                    <Text style={styles.date}>
                      {formatDate(order.created_at)}
                    </Text>
                  </View>

                  <Text style={[styles.status, statusStyle]}>
                    {order.status}
                  </Text>
                </View>

                <View style={styles.divider} />

                {order.items?.map((item, index) => (
                  <View key={`${order.id}-${index}`} style={styles.itemRow}>
                    <View style={{ flex: 1 }}>
                      <Text style={styles.productName}>
                        {item.product_name}
                        {item.variant_name ? ` (${item.variant_name})` : ''}
                      </Text>

                      <Text style={styles.itemDetails}>
                        ₹{item.price} × {item.quantity}
                      </Text>
                    </View>

                    <Text style={styles.itemPrice}>₹{item.subtotal}</Text>
                  </View>
                ))}

                <View style={styles.divider} />

                <View style={styles.totalRow}>
                  <Text style={styles.totalLabel}>Payment</Text>
                  <Text style={styles.payment}>
                    {getPaymentLabel(order.payment_method)}
                    {order.payment_status ? ` (${order.payment_status})` : ''}
                  </Text>
                </View>

                {Number(order.discount_amount ?? 0) > 0 ? (
                  <View style={styles.totalRow}>
                    <Text style={styles.discountLabel}>
                      Coupon Discount{order.coupon_code ? ` (${order.coupon_code})` : ''}
                    </Text>
                    <Text style={styles.discountValue}>
                      -₹{order.discount_amount}
                    </Text>
                  </View>
                ) : null}

                <View style={styles.totalRow}>
                  <Text style={styles.totalLabel}>Total Amount</Text>
                  <Text style={styles.total}>₹{order.total_amount}</Text>
                </View>

                <View style={styles.cardActionsRow}>
                  {!isTerminal ? (
                    <Pressable
                      style={styles.liveTrackBtn}
                      onPress={() => {
                        trackingTerminalRef.current = false;
                        setTrackingData(null);
                        setTrackingError('');
                        setTrackingLoading(true);
                        setTrackingOrderId(order.id);
                      }}
                    >
                      <Text style={styles.liveTrackBtnText}>
                        🛵 Live Track
                      </Text>
                    </Pressable>
                  ) : null}

                  {canCancel ? (
                    <Pressable
                      style={[
                        styles.cancelOrderBtn,
                        isCancellingThis && styles.disabledBtn,
                      ]}
                      disabled={isCancellingThis}
                      onPress={() => handleCancelOrder(order)}
                    >
                      <Text style={styles.cancelOrderBtnText}>
                        {isCancellingThis ? 'Cancelling...' : 'Cancel Order'}
                      </Text>
                    </Pressable>
                  ) : null}

                  <Pressable
                    style={styles.detailsButtonInline}
                    onPress={() => toggleDetails(order.id)}
                  >
                    <Text style={styles.detailsButtonText}>
                      {expanded ? 'Hide Details ⌃' : 'View Details ⌄'}
                    </Text>
                  </Pressable>
                </View>

                {expanded && (
                  <View style={styles.detailsContainer}>
                    <View style={styles.divider} />

                    <Text style={styles.sectionTitle}>📍 Delivery Details</Text>

                    <Text style={styles.detailLabel}>Customer Name</Text>
                    <Text style={styles.detailValue}>
                      {order.full_name || 'Not available'}
                    </Text>

                    <Text style={styles.detailLabel}>Phone Number</Text>
                    <Text style={styles.detailValue}>
                      {order.phone || 'Not available'}
                    </Text>

                    <Text style={styles.detailLabel}>Delivery Address</Text>
                    <Text style={styles.detailValue}>
                      {[
                        order.address,
                        order.city,
                        order.state,
                        order.pincode,
                      ]
                        .filter(Boolean)
                        .join(', ') || 'Not available'}
                    </Text>

                    <View style={styles.divider} />

                    <Text style={styles.sectionTitle}>🚚 Order Timeline</Text>

                    {renderTracking(order)}

                    <View style={styles.divider} />

                    <Text style={styles.sectionTitle}>💳 Payment Summary</Text>

                    <View style={styles.totalRow}>
                      <Text style={styles.totalLabel}>Payment Method</Text>
                      <Text style={styles.payment}>
                        {getPaymentLabel(order.payment_method)}
                        {order.payment_status ? ` (${order.payment_status})` : ''}
                      </Text>
                    </View>
                    {order.razorpay_payment_id ? (
                      <View style={styles.totalRow}>
                        <Text style={styles.totalLabel}>Transaction ID</Text>
                        <Text style={styles.payment}>{order.razorpay_payment_id}</Text>
                      </View>
                    ) : null}

                    {Number(order.discount_amount ?? 0) > 0 ? (
                      <View style={styles.totalRow}>
                        <Text style={styles.discountLabel}>
                          Coupon Discount{order.coupon_code ? ` (${order.coupon_code})` : ''}
                        </Text>
                        <Text style={styles.discountValue}>
                          -₹{order.discount_amount}
                        </Text>
                      </View>
                    ) : null}

                    {Number(order.rider_tip ?? 0) > 0 ? (
                      <View style={styles.totalRow}>
                        <Text style={styles.totalLabel}>🙏 Rider Tip</Text>
                        <Text style={styles.payment}>₹{order.rider_tip}</Text>
                      </View>
                    ) : null}

                    {order.delivery_instructions ? (
                      <Text style={styles.detailValue}>
                        Instructions: {order.delivery_instructions}
                      </Text>
                    ) : null}

                    <View style={styles.totalRow}>
                      <Text style={styles.totalLabel}>Order Total</Text>
                      <Text style={styles.total}>₹{order.total_amount}</Text>
                    </View>
                  </View>
                )}
              </View>
            );
          })}
        </ScrollView>
      )}

      {/* Live Delivery Tracking Modal */}
      <Modal
        visible={trackingOrderId !== null}
        animationType="slide"
        presentationStyle="pageSheet"
        onRequestClose={() => setTrackingOrderId(null)}
      >
        <View
          style={[
            styles.modalContainer,
            {
              paddingTop: insets.top,
              paddingBottom: insets.bottom,
              paddingLeft: insets.left,
              paddingRight: insets.right,
            },
          ]}
        >
          <View style={styles.header}>
            <View style={[styles.headerInner, { maxWidth: layout.readingMaxWidth }]}>
              <Pressable
                onPress={() => {
                  if (trackingOrderId != null) {
                    void loadLiveTracking(trackingOrderId, false);
                  }
                }}
              >
                <Text style={styles.back}>↻ Refresh</Text>
              </Pressable>

              <Text style={styles.title} numberOfLines={1}>
                Live Track #{trackingOrderId ?? ''}
              </Text>

              <Pressable onPress={() => setTrackingOrderId(null)} hitSlop={8}>
                <Text style={styles.closeBtn}>✕</Text>
              </Pressable>
            </View>
          </View>

          <ScrollView
            contentContainerStyle={[
              styles.trackingModalBody,
              {
                maxWidth: layout.readingMaxWidth,
                width: '100%',
                alignSelf: 'center',
              },
            ]}
          >
            {trackingLoading && !trackingData ? (
              <View style={styles.center}>
                <ActivityIndicator size="large" color="#F97316" />
                <Text style={styles.muted}>Fetching live delivery status...</Text>
              </View>
            ) : trackingError && !trackingData ? (
              <View style={styles.center}>
                <Text style={styles.emptyIcon}>🗺️</Text>
                <Text style={styles.emptyTitle}>Tracking unavailable</Text>
                <Text style={styles.muted}>{trackingError}</Text>
                <Pressable
                  style={styles.button}
                  onPress={() => {
                    if (trackingOrderId != null) {
                      void loadLiveTracking(trackingOrderId, false);
                    }
                  }}
                >
                  <Text style={styles.buttonText}>Retry</Text>
                </Pressable>
              </View>
            ) : trackingData ? (
              <>
                <View style={styles.liveCard}>
                  <View style={styles.liveTopRow}>
                    <Text style={styles.liveStatusLabel}>
                      Order Status: {trackingData.order_status}
                    </Text>
                    <View
                      style={[
                        styles.liveBadge,
                        trackingData.tracking_active && !trackingData.is_stale
                          ? styles.liveBadgeActive
                          : styles.liveBadgeIdle,
                      ]}
                    >
                      <Text
                        style={[
                          styles.liveBadgeText,
                          trackingData.tracking_active && !trackingData.is_stale
                            ? styles.liveBadgeTextActive
                            : styles.liveBadgeTextIdle,
                        ]}
                      >
                        {trackingData.tracking_active
                          ? trackingData.is_stale
                            ? 'GPS Stale'
                            : '● Live GPS'
                          : 'Waiting'}
                      </Text>
                    </View>
                  </View>

                  <Text style={styles.liveMessage}>
                    {trackingData.status_message}
                  </Text>

                  {trackingData.eta_minutes != null ||
                  trackingData.distance_km != null ? (
                    <View style={styles.etaMetricsRow}>
                      {trackingData.eta_minutes != null ? (
                        <View style={styles.metricPill}>
                          <Text style={styles.metricLabel}>ETA</Text>
                          <Text style={styles.metricValue}>
                            ~{trackingData.eta_minutes} mins
                          </Text>
                        </View>
                      ) : null}
                      {trackingData.distance_km != null ? (
                        <View style={styles.metricPill}>
                          <Text style={styles.metricLabel}>DISTANCE</Text>
                          <Text style={styles.metricValue}>
                            {trackingData.distance_km} km
                          </Text>
                        </View>
                      ) : null}
                    </View>
                  ) : null}
                </View>

                {trackingData.driver ? (
                  <View style={styles.liveCard}>
                    <Text style={styles.sectionTitle}>🛵 Delivery Partner</Text>
                    <Text style={styles.driverName}>
                      {trackingData.driver.name}
                    </Text>
                    <Text style={styles.driverMeta}>
                      {trackingData.driver.vehicle_type}
                      {trackingData.driver.vehicle_number
                        ? ` • ${trackingData.driver.vehicle_number}`
                        : ''}
                    </Text>
                    {trackingData.driver.phone && !trackingData.is_terminal ? (
                      <Pressable
                        style={styles.mapBtn}
                        onPress={() => void Linking.openURL(`tel:${trackingData.driver!.phone}`)}
                      >
                        <Text style={styles.mapBtnText}>
                          📞 Call Rider ({trackingData.driver.phone})
                        </Text>
                      </Pressable>
                    ) : null}
                  </View>
                ) : !trackingData.is_terminal ? (
                  <View style={styles.liveCard}>
                    <Text style={styles.sectionTitle}>🛵 Delivery Partner</Text>
                    <Text style={styles.driverMeta}>
                      Delivery Partner will be assigned once your order is packed.
                    </Text>
                  </View>
                ) : null}

                {trackingData.tracking_active &&
                trackingData.driver_location &&
                trackingData.destination ? (
                  <View style={styles.liveCard}>
                    <Text style={styles.sectionTitle}>📍 Live Rider Map</Text>
                    <RiderTrackingMap
                      driverLocation={trackingData.driver_location}
                      destination={trackingData.destination}
                      isStale={trackingData.is_stale}
                      driverName={trackingData.driver?.name}
                    />
                    {trackingData.google_maps_directions_url ||
                    trackingData.google_maps_search_url ? (
                      <Pressable
                        style={styles.mapBtn}
                        onPress={() =>
                          void Linking.openURL(
                            trackingData.google_maps_directions_url ||
                              trackingData.google_maps_search_url ||
                              ''
                          )
                        }
                      >
                        <Text style={styles.mapBtnText}>🗺️ Open in Google Maps →</Text>
                      </Pressable>
                    ) : null}
                  </View>
                ) : null}

                {!trackingData.is_terminal ? (
                  <Text style={styles.autoPollHint}>
                    Auto-refreshing live delivery location every 10 seconds...
                  </Text>
                ) : null}
              </>
            ) : null}
          </ScrollView>
        </View>
      </Modal>
    </SafeAreaView>
  );
}

const styles = StyleSheet.create({
  container: {
    flex: 1,
    backgroundColor: '#F8FAFC',
  },
  modalContainer: {
    flex: 1,
    backgroundColor: '#F8FAFC',
  },
  header: {
    paddingHorizontal: 16,
    paddingVertical: 15,
    backgroundColor: '#FFFFFF',
    borderBottomWidth: 1,
    borderBottomColor: '#E2E8F0',
    alignItems: 'center',
  },
  headerInner: {
    width: '100%',
    flexDirection: 'row',
    justifyContent: 'space-between',
    alignItems: 'center',
    gap: 8,
  },
  back: {
    color: '#F97316',
    fontSize: 16,
    fontWeight: '700',
  },
  closeBtn: {
    color: '#888',
    fontSize: 20,
    fontWeight: '700',
    paddingHorizontal: 6,
  },
  title: {
    flex: 1,
    textAlign: 'center',
    fontSize: 19,
    fontWeight: '900',
    color: '#29202A',
  },
  cartHeaderPill: {
    backgroundColor: '#FFF7ED',
    borderWidth: 1,
    borderColor: '#FED7AA',
    borderRadius: 999,
    paddingHorizontal: 11,
    paddingVertical: 6,
  },
  cartHeaderPillText: {
    color: '#0F2544',
    fontSize: 12.5,
    fontWeight: '800',
  },
  filterBarShell: {
    backgroundColor: '#FFFFFF',
    borderBottomWidth: 1,
    borderBottomColor: '#E2E8F0',
    alignItems: 'center',
  },
  filterBar: {
    width: '100%',
    flexDirection: 'row',
    gap: 8,
    paddingHorizontal: 14,
    paddingVertical: 10,
    backgroundColor: '#FFFFFF',
  },
  filterTab: {
    flex: 1,
    paddingVertical: 8,
    borderRadius: 999,
    backgroundColor: '#F1F5F9',
    alignItems: 'center',
    justifyContent: 'center',
  },
  filterTabActive: {
    backgroundColor: '#0F2544',
  },
  filterTabText: {
    fontSize: 12,
    fontWeight: '700',
    color: '#475569',
  },
  filterTabTextActive: {
    color: '#FFFFFF',
    fontWeight: '800',
  },
  center: {
    flexGrow: 1,
    justifyContent: 'center',
    alignItems: 'center',
    padding: 25,
  },
  muted: {
    color: '#888',
    textAlign: 'center',
    marginTop: 10,
    lineHeight: 21,
  },
  emptyIcon: {
    fontSize: 55,
    marginBottom: 15,
  },
  emptyTitle: {
    fontSize: 22,
    fontWeight: '800',
    color: '#29202A',
  },
  button: {
    backgroundColor: '#F97316',
    paddingHorizontal: 25,
    paddingVertical: 14,
    borderRadius: 12,
    marginTop: 22,
  },
  buttonText: {
    color: '#FFFFFF',
    fontWeight: '800',
    fontSize: 15,
  },
  retryButton: {
    padding: 15,
  },
  retryText: {
    color: '#F97316',
    fontWeight: '700',
  },
  list: {
    padding: 16,
    paddingBottom: 30,
  },
  count: {
    fontSize: 15,
    fontWeight: '700',
    color: '#777',
    marginBottom: 15,
  },
  orderCard: {
    backgroundColor: '#FFFFFF',
    padding: 17,
    borderRadius: 17,
    marginBottom: 16,
    elevation: 2,
    shadowColor: '#000',
    shadowOpacity: 0.05,
    shadowRadius: 8,
  },
  orderTop: {
    flexDirection: 'row',
    justifyContent: 'space-between',
    alignItems: 'center',
  },
  orderId: {
    fontSize: 17,
    fontWeight: '900',
    color: '#29202A',
  },
  date: {
    color: '#888',
    fontSize: 12,
    marginTop: 5,
  },
  status: {
    paddingHorizontal: 10,
    paddingVertical: 6,
    borderRadius: 20,
    fontSize: 12,
    fontWeight: '800',
    overflow: 'hidden',
  },
  divider: {
    height: 1,
    backgroundColor: '#F0E6EC',
    marginVertical: 14,
  },
  itemRow: {
    flexDirection: 'row',
    justifyContent: 'space-between',
    alignItems: 'center',
    marginVertical: 7,
  },
  productName: {
    color: '#29202A',
    fontWeight: '700',
    fontSize: 14,
  },
  itemDetails: {
    color: '#888',
    fontSize: 12,
    marginTop: 4,
  },
  itemPrice: {
    color: '#29202A',
    fontWeight: '700',
  },
  totalRow: {
    flexDirection: 'row',
    justifyContent: 'space-between',
    alignItems: 'center',
    marginTop: 9,
    gap: 10,
  },
  totalLabel: {
    color: '#777',
    fontWeight: '600',
    flexShrink: 1,
  },
  payment: {
    color: '#29202A',
    fontWeight: '700',
    textAlign: 'right',
    flexShrink: 1,
  },
  total: {
    color: '#F97316',
    fontSize: 18,
    fontWeight: '900',
  },
  discountLabel: {
    color: '#16834A',
    fontWeight: '700',
    flexShrink: 1,
  },
  discountValue: {
    color: '#16834A',
    fontWeight: '800',
  },
  cardActionsRow: {
    flexDirection: 'row',
    flexWrap: 'wrap',
    gap: 8,
    marginTop: 15,
  },
  liveTrackBtn: {
    backgroundColor: '#E7F1FC',
    borderWidth: 1,
    borderColor: '#BFD8F5',
    paddingHorizontal: 13,
    paddingVertical: 11,
    borderRadius: 11,
  },
  liveTrackBtnText: {
    color: '#1769AA',
    fontWeight: '800',
    fontSize: 13,
  },
  cancelOrderBtn: {
    backgroundColor: '#FDEAEA',
    borderWidth: 1,
    borderColor: '#F5C2C7',
    paddingHorizontal: 13,
    paddingVertical: 11,
    borderRadius: 11,
  },
  cancelOrderBtnText: {
    color: '#B02A37',
    fontWeight: '800',
    fontSize: 13,
  },
  disabledBtn: {
    opacity: 0.6,
  },
  detailsButtonInline: {
    flex: 1,
    minWidth: 120,
    justifyContent: 'center',
    alignItems: 'center',
    backgroundColor: '#FFF7ED',
    paddingHorizontal: 13,
    paddingVertical: 11,
    borderRadius: 11,
  },
  detailsButtonText: {
    color: '#F97316',
    fontWeight: '800',
    fontSize: 13.5,
  },
  detailsContainer: {
    marginTop: 3,
  },
  sectionTitle: {
    fontSize: 15,
    fontWeight: '900',
    color: '#29202A',
    marginBottom: 11,
  },
  detailLabel: {
    color: '#888',
    fontSize: 12,
    fontWeight: '600',
    marginTop: 10,
  },
  detailValue: {
    color: '#29202A',
    fontSize: 14,
    fontWeight: '600',
    marginTop: 4,
    lineHeight: 21,
  },
  etaBox: {
    backgroundColor: '#FFF7ED',
    borderWidth: 1,
    borderColor: '#FED7AA',
    borderRadius: 12,
    padding: 12,
    marginBottom: 14,
  },
  etaTime: {
    fontSize: 15,
    fontWeight: '900',
    color: '#0F2544',
  },
  etaSub: {
    fontSize: 12.5,
    color: '#5E4B57',
    marginTop: 3,
  },
  trackingContainer: {
    marginTop: 5,
    marginBottom: 8,
  },
  trackingStep: {
    flexDirection: 'row',
    minHeight: 58,
  },
  timelineColumn: {
    width: 28,
    alignItems: 'center',
  },
  timelineCircle: {
    width: 23,
    height: 23,
    borderRadius: 12,
    borderWidth: 2,
    borderColor: '#D9CDD3',
    backgroundColor: '#FFFFFF',
    justifyContent: 'center',
    alignItems: 'center',
    zIndex: 1,
  },
  timelineCircleActive: {
    borderColor: '#F97316',
    backgroundColor: '#F97316',
  },
  timelineCircleCurrent: {
    borderWidth: 3,
  },
  timelineCheck: {
    fontSize: 11,
    color: '#FFFFFF',
    fontWeight: '900',
  },
  timelineCheckActive: {
    color: '#FFFFFF',
  },
  timelineLine: {
    width: 2,
    flex: 1,
    backgroundColor: '#E7DDE2',
  },
  timelineLineActive: {
    backgroundColor: '#F97316',
  },
  trackingTextContainer: {
    paddingLeft: 12,
    paddingTop: 1,
    paddingBottom: 10,
    flex: 1,
  },
  trackingLabel: {
    color: '#999',
    fontSize: 14,
    fontWeight: '600',
  },
  trackingLabelActive: {
    color: '#29202A',
    fontWeight: '800',
  },
  trackingDesc: {
    fontSize: 12,
    color: '#7A6472',
    marginTop: 2,
  },
  currentStatus: {
    color: '#F97316',
    fontSize: 11,
    marginTop: 3,
    fontWeight: '700',
  },
  cancelledBox: {
    backgroundColor: '#FDEAEA',
    padding: 14,
    borderRadius: 12,
  },
  cancelledTitle: {
    color: '#C62828',
    fontSize: 15,
    fontWeight: '900',
  },
  cancelledText: {
    color: '#8D3333',
    fontSize: 12,
    marginTop: 5,
  },
  unknownStatus: {
    color: '#A65B00',
    fontWeight: '700',
    fontSize: 13,
  },
  trackingModalBody: {
    padding: 16,
    gap: 14,
    flexGrow: 1,
  },
  liveCard: {
    backgroundColor: '#FFFFFF',
    borderRadius: 16,
    padding: 16,
    borderWidth: 1,
    borderColor: '#E2E8F0',
  },
  liveTopRow: {
    flexDirection: 'row',
    justifyContent: 'space-between',
    alignItems: 'center',
    gap: 10,
  },
  liveStatusLabel: {
    fontSize: 16,
    fontWeight: '900',
    color: '#29202A',
    flex: 1,
  },
  liveBadge: {
    borderRadius: 999,
    paddingHorizontal: 10,
    paddingVertical: 4,
  },
  liveBadgeActive: {
    backgroundColor: '#E6F6EC',
  },
  liveBadgeIdle: {
    backgroundColor: '#FFF3D6',
  },
  liveBadgeText: {
    fontSize: 11.5,
    fontWeight: '800',
  },
  liveBadgeTextActive: {
    color: '#16834A',
  },
  liveBadgeTextIdle: {
    color: '#8A6100',
  },
  liveMessage: {
    fontSize: 13.5,
    color: '#5E4B57',
    marginTop: 8,
    lineHeight: 20,
  },
  etaMetricsRow: {
    flexDirection: 'row',
    gap: 10,
    marginTop: 12,
  },
  metricPill: {
    flex: 1,
    backgroundColor: '#FFF7ED',
    borderRadius: 12,
    padding: 10,
    borderWidth: 1,
    borderColor: '#FED7AA',
  },
  metricLabel: {
    fontSize: 10,
    fontWeight: '800',
    color: '#0F2544',
    letterSpacing: 0.6,
  },
  metricValue: {
    fontSize: 16,
    fontWeight: '900',
    color: '#29202A',
    marginTop: 2,
  },
  driverName: {
    fontSize: 15,
    fontWeight: '800',
    color: '#29202A',
  },
  driverMeta: {
    fontSize: 13,
    color: '#6B5562',
    marginTop: 4,
  },
  coordLine: {
    fontSize: 12.5,
    color: '#5E4B57',
    marginBottom: 6,
  },
  mapBtn: {
    marginTop: 8,
    backgroundColor: '#0F5132',
    borderRadius: 12,
    paddingVertical: 13,
    alignItems: 'center',
  },
  mapBtnText: {
    color: '#FFFFFF',
    fontWeight: '800',
    fontSize: 14,
  },
  autoPollHint: {
    textAlign: 'center',
    fontSize: 12,
    color: '#8D7784',
    marginTop: 4,
  },
});

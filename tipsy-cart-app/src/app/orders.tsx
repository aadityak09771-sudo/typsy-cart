import React, { useCallback, useEffect, useRef, useState } from 'react';
import {
  ActivityIndicator,
  Alert,
  Linking,
  Modal,
  Pressable,
  RefreshControl,
  SafeAreaView,
  ScrollView,
  StatusBar,
  StyleSheet,
  Text,
  View,
} from 'react-native';
import { useFocusEffect, useLocalSearchParams, useRouter } from 'expo-router';
import { useStore } from '@/context/store-context';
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
  address?: string;
  city?: string;
  state?: string;
  pincode?: string;
  can_cancel?: boolean;
  step_info?: OrderStepInfo;
  eta_display?: OrderEtaDisplay;
  items: OrderItem[];
};

const TERMINAL_STATUSES = ['Delivered', 'Cancelled', 'Delivery Failed'];

export default function OrdersScreen() {
  const router = useRouter();
  const params = useLocalSearchParams<{ orderId?: string }>();
  const { refreshHomepage, refreshProducts, refreshNotifications, cartCount, openCart } = useStore();

  const [orders, setOrders] = useState<Order[]>([]);
  const [loading, setLoading] = useState(true);
  const [refreshing, setRefreshing] = useState(false);
  const [error, setError] = useState('');
  const [expandedOrders, setExpandedOrders] = useState<
    Record<number, boolean>
  >({});
  const [cancellingId, setCancellingId] = useState<number | null>(null);

  const [trackingOrderId, setTrackingOrderId] = useState<number | null>(null);
  const [trackingData, setTrackingData] = useState<OrderTrackingPayload | null>(null);
  const [trackingLoading, setTrackingLoading] = useState(false);
  const [trackingError, setTrackingError] = useState('');
  const trackingTerminalRef = useRef(false);

  useEffect(() => {
    const requestedId = Number(params.orderId);
    if (Number.isInteger(requestedId) && requestedId > 0) {
      const timer = setTimeout(() => {
        setExpandedOrders((prev) => ({ ...prev, [requestedId]: true }));
      }, 0);
      return () => clearTimeout(timer);
    }
    return undefined;
  }, [params.orderId]);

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
        throw new Error(data.error || 'Orders load nahi ho paye.');
      }

      setOrders(data.orders || []);
    } catch (err) {
      const parsed = parseApiError(err, 'Orders load nahi ho paye.');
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
        throw new Error(data?.error || 'Live tracking load nahi ho saki.');
      }
      trackingTerminalRef.current = Boolean(data.is_terminal);
      setTrackingData(data);
    } catch (err) {
      const parsed = parseApiError(err, 'Live tracking load nahi ho saki.');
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
          throw new Error(data?.error || 'Live tracking load nahi ho saki.');
        }
        trackingTerminalRef.current = Boolean(data.is_terminal);
        setTrackingData(data);
        setTrackingError('');
      } catch (err) {
        if (cancelled) {
          return;
        }
        const parsed = parseApiError(err, 'Live tracking load nahi ho saki.');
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
    Alert.alert(
      `Cancel Order #${order.id}?`,
      'Kya aap yeh order cancel karna chahte hain? Stock restore ho jayega aur coupon (agar laga ho) release ho jayega.',
      [
        { text: 'Keep Order', style: 'cancel' },
        {
          text: 'Cancel Order',
          style: 'destructive',
          onPress: async () => {
            try {
              setCancellingId(order.id);
              const token = await getAuthToken();
              if (!token) {
                Alert.alert('Login Required', 'Order cancel karne ke liye login karein.');
                return;
              }
              const res = await cancelCustomerOrder(order.id, token);
              if (!res?.success) {
                throw new Error(res?.error || 'Order cancel nahi ho paya.');
              }
              Alert.alert(
                'Order Cancelled',
                res.message || `Order #${order.id} cancelled successfully.`
              );
              await Promise.allSettled([
                loadOrders(),
                refreshHomepage(),
                refreshProducts(),
                refreshNotifications(token),
              ]);
            } catch (err) {
              const parsed = parseApiError(err, 'Order cancel nahi ho paya.');
              Alert.alert('Cancellation Failed', parsed.message);
            } finally {
              setCancellingId(null);
            }
          },
        },
      ]
    );
  };

  const openRouteInMaps = async (tracking: OrderTrackingPayload) => {
    let url = '';
    if (tracking.driver_location && tracking.destination) {
      url = `https://www.google.com/maps/dir/?api=1&origin=${tracking.driver_location.latitude},${tracking.driver_location.longitude}&destination=${tracking.destination.latitude},${tracking.destination.longitude}&travelmode=two-wheeler`;
    } else if (tracking.driver_location) {
      url = `https://www.google.com/maps/search/?api=1&query=${tracking.driver_location.latitude},${tracking.driver_location.longitude}`;
    } else if (tracking.destination) {
      url = `https://www.google.com/maps/search/?api=1&query=${tracking.destination.latitude},${tracking.destination.longitude}`;
    }
    if (!url) {
      return;
    }
    try {
      await Linking.openURL(url);
    } catch {
      Alert.alert('Map Error', 'Maps app open nahi ho saka.');
    }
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

  return (
    <SafeAreaView style={styles.container}>
      <StatusBar barStyle="dark-content" />

      <View style={styles.header}>
        <Pressable onPress={() => router.back()}>
          <Text style={styles.back}>‹ Back</Text>
        </Pressable>

        <Text style={styles.title}>My Orders</Text>

        <Pressable style={styles.cartHeaderPill} onPress={openCart} hitSlop={8}>
          <Text style={styles.cartHeaderPillText}>
            🛒 {cartCount > 0 ? `(${cartCount})` : ''}
          </Text>
        </Pressable>
      </View>

      {loading ? (
        <View style={styles.center}>
          <ActivityIndicator size="large" color="#D63384" />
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
      ) : (
        <ScrollView
          contentContainerStyle={styles.list}
          refreshControl={
            <RefreshControl refreshing={refreshing} onRefresh={onRefresh} />
          }
        >
          <Text style={styles.count}>
            {orders.length} order{orders.length !== 1 ? 's' : ''} found
          </Text>

          {orders.map((order) => {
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
        <SafeAreaView style={styles.modalContainer}>
          <View style={styles.header}>
            <Pressable
              onPress={() => {
                if (trackingOrderId != null) {
                  void loadLiveTracking(trackingOrderId, false);
                }
              }}
            >
              <Text style={styles.back}>↻ Refresh</Text>
            </Pressable>

            <Text style={styles.title}>
              Live Track #{trackingOrderId ?? ''}
            </Text>

            <Pressable onPress={() => setTrackingOrderId(null)}>
              <Text style={styles.closeBtn}>✕</Text>
            </Pressable>
          </View>

          <ScrollView contentContainerStyle={styles.trackingModalBody}>
            {trackingLoading && !trackingData ? (
              <View style={styles.center}>
                <ActivityIndicator size="large" color="#D63384" />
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
                  </View>
                ) : null}

                {trackingData.driver_location || trackingData.destination ? (
                  <View style={styles.liveCard}>
                    <Text style={styles.sectionTitle}>📍 Live Coordinates</Text>
                    {trackingData.driver_location ? (
                      <Text style={styles.coordLine}>
                        Driver GPS: {trackingData.driver_location.latitude.toFixed(5)},{' '}
                        {trackingData.driver_location.longitude.toFixed(5)} (
                        {trackingData.driver_location.age_seconds}s ago)
                      </Text>
                    ) : null}
                    {trackingData.destination ? (
                      <Text style={styles.coordLine}>
                        Destination: {trackingData.destination.city} -{' '}
                        {trackingData.destination.pincode} (
                        {trackingData.destination.latitude.toFixed(5)},{' '}
                        {trackingData.destination.longitude.toFixed(5)})
                      </Text>
                    ) : null}

                    <Pressable
                      style={styles.mapBtn}
                      onPress={() => void openRouteInMaps(trackingData)}
                    >
                      <Text style={styles.mapBtnText}>
                        🗺️ Open Route in Google Maps
                      </Text>
                    </Pressable>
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
        </SafeAreaView>
      </Modal>
    </SafeAreaView>
  );
}

const styles = StyleSheet.create({
  container: {
    flex: 1,
    backgroundColor: '#FFF7FA',
  },
  modalContainer: {
    flex: 1,
    backgroundColor: '#FFF7FA',
  },
  header: {
    flexDirection: 'row',
    justifyContent: 'space-between',
    alignItems: 'center',
    padding: 18,
    backgroundColor: '#FFFFFF',
    borderBottomWidth: 1,
    borderBottomColor: '#F3DFE9',
  },
  back: {
    color: '#D63384',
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
    fontSize: 20,
    fontWeight: '900',
    color: '#29202A',
  },
  cartHeaderPill: {
    backgroundColor: '#FDF2F8',
    borderWidth: 1,
    borderColor: '#FBCFE8',
    borderRadius: 999,
    paddingHorizontal: 11,
    paddingVertical: 6,
  },
  cartHeaderPillText: {
    color: '#A51655',
    fontSize: 12.5,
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
    backgroundColor: '#D63384',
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
    color: '#D63384',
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
    color: '#D63384',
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
    backgroundColor: '#FFF0F6',
    paddingHorizontal: 13,
    paddingVertical: 11,
    borderRadius: 11,
  },
  detailsButtonText: {
    color: '#D63384',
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
    backgroundColor: '#FFF0F6',
    borderWidth: 1,
    borderColor: '#FBCFE8',
    borderRadius: 12,
    padding: 12,
    marginBottom: 14,
  },
  etaTime: {
    fontSize: 15,
    fontWeight: '900',
    color: '#9D174D',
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
    borderColor: '#D63384',
    backgroundColor: '#D63384',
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
    backgroundColor: '#D63384',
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
    color: '#D63384',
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
    borderColor: '#F3DFE9',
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
    backgroundColor: '#FFF0F6',
    borderRadius: 12,
    padding: 10,
    borderWidth: 1,
    borderColor: '#FBCFE8',
  },
  metricLabel: {
    fontSize: 10,
    fontWeight: '800',
    color: '#9D174D',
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

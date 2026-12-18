import React, { useEffect, useState } from 'react';
import {
  ActivityIndicator,
  Linking,
  Pressable,
  SafeAreaView,
  ScrollView,
  StatusBar,
  StyleSheet,
  Text,
  TextInput,
  View,
} from 'react-native';
import { useLocalSearchParams, useRouter } from 'expo-router';

import { useStore } from '@/context/store-context';
import {
  fetchOrderLiveTracking,
  OrderTrackingPayload,
  parseApiError,
  trackOrderById,
  TrackOrderLookupResponse,
} from '@/services/api';
import { getAuthToken } from '@/services/auth-storage';

export default function TrackOrderScreen() {
  const router = useRouter();
  const params = useLocalSearchParams<{ orderId?: string }>();
  const { cartCount, openCart } = useStore();

  const [orderInput, setOrderInput] = useState(
    typeof params.orderId === 'string' ? params.orderId : ''
  );
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState('');
  const [result, setResult] = useState<TrackOrderLookupResponse | null>(null);
  const [liveTracking, setLiveTracking] = useState<OrderTrackingPayload | null>(
    null
  );

  const performLookup = async (rawQuery: string) => {
    const cleaned = rawQuery.trim().replace(/^#/, '');
    if (!cleaned || !/^\d+$/.test(cleaned)) {
      setError('Please enter a valid numeric Order ID (e.g. 1042).');
      setResult(null);
      setLiveTracking(null);
      return;
    }

    try {
      setLoading(true);
      setError('');
      const token = await getAuthToken();
      const data = await trackOrderById(cleaned, token ?? undefined);
      setResult(data);
      setLiveTracking(data.live_tracking ?? null);
    } catch (err) {
      const parsed = parseApiError(err, 'Order lookup failed.');
      setError(parsed.message);
      setResult(null);
      setLiveTracking(null);
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    const raw = typeof params.orderId === 'string' ? params.orderId.trim() : '';
    const cleaned = raw.replace(/^#/, '');
    if (!cleaned || !/^\d+$/.test(cleaned)) {
      return;
    }

    let cancelled = false;
    getAuthToken()
      .then((token) => trackOrderById(cleaned, token ?? undefined))
      .then((data) => {
        if (cancelled) return;
        setOrderInput(cleaned);
        setError('');
        setResult(data);
        setLiveTracking(data.live_tracking ?? null);
      })
      .catch((err) => {
        if (cancelled) return;
        const parsed = parseApiError(err, 'Order lookup failed.');
        setError(parsed.message);
        setResult(null);
        setLiveTracking(null);
      });

    return () => {
      cancelled = true;
    };
  }, [params.orderId]);

  const activeOrderId = result?.order_id ?? null;
  const canViewLiveTracking = Boolean(result?.can_view_live_tracking);
  const isTrackingTerminal = Boolean(liveTracking?.is_terminal);

  useEffect(() => {
    if (!activeOrderId || !canViewLiveTracking || isTrackingTerminal) {
      return;
    }

    let cancelled = false;
    const poll = async () => {
      try {
        const token = await getAuthToken();
        if (!token || cancelled) return;
        const fresh = await fetchOrderLiveTracking(activeOrderId, token);
        if (!cancelled) {
          setLiveTracking(fresh);
        }
      } catch {
        // Keep last valid snapshot if transient poll fails
      }
    };

    const timer = setInterval(() => {
      void poll();
    }, 10000);

    return () => {
      cancelled = true;
      clearInterval(timer);
    };
  }, [activeOrderId, canViewLiveTracking, isTrackingTerminal]);

  const openGoogleMapsRoute = () => {
    if (!liveTracking?.destination) return;
    const { latitude, longitude } = liveTracking.destination;
    const originPart = liveTracking.driver_location
      ? `&origin=${liveTracking.driver_location.latitude},${liveTracking.driver_location.longitude}`
      : '';
    const url = `https://www.google.com/maps/dir/?api=1${originPart}&destination=${latitude},${longitude}&travelmode=two-wheeler`;
    void Linking.openURL(url);
  };

  const getPaymentLabel = (method: string) => {
    if (!method) return 'Cash on Delivery';
    if (method.toUpperCase() === 'COD') return 'Cash on Delivery';
    if (method.toUpperCase() === 'UPI') return 'UPI / Razorpay';
    return method;
  };

  return (
    <SafeAreaView style={styles.safeArea}>
      <StatusBar barStyle="dark-content" />

      <View style={styles.header}>
        <Pressable onPress={() => router.back()} hitSlop={8}>
          <Text style={styles.backText}>‹ Back</Text>
        </Pressable>
        <Text style={styles.headerTitle}>Track Order</Text>
        <Pressable style={styles.cartPill} onPress={openCart} hitSlop={8}>
          <Text style={styles.cartPillText}>
            🛒 {cartCount > 0 ? `(${cartCount})` : ''}
          </Text>
        </Pressable>
      </View>

      <ScrollView
        contentContainerStyle={styles.content}
        keyboardShouldPersistTaps="handled"
        showsVerticalScrollIndicator={false}
      >
        <View style={styles.heroCard}>
          <Text style={styles.eyebrow}>LIVE DELIVERY TRACKING</Text>
          <Text style={styles.heroTitle}>Track Your TipsyCart Order</Text>
          <Text style={styles.heroSubtitle}>
            Enter your numeric Order ID to check real-time dispatch and delivery status.
          </Text>

          <View style={styles.searchRow}>
            <TextInput
              style={styles.searchInput}
              value={orderInput}
              onChangeText={setOrderInput}
              placeholder="e.g. 1042"
              placeholderTextColor="#9CA3AF"
              keyboardType="number-pad"
              returnKeyType="search"
              onSubmitEditing={() => void performLookup(orderInput)}
              maxLength={12}
            />
            <Pressable
              style={[styles.trackBtn, loading && styles.disabledBtn]}
              disabled={loading}
              onPress={() => void performLookup(orderInput)}
            >
              {loading ? (
                <ActivityIndicator size="small" color="#FFFFFF" />
              ) : (
                <Text style={styles.trackBtnText}>Track</Text>
              )}
            </Pressable>
          </View>
        </View>

        {error ? (
          <View style={styles.errorBox}>
            <Text style={styles.errorText}>⚠️ {error}</Text>
          </View>
        ) : null}

        {result ? (
          <View style={styles.resultCard}>
            <View style={styles.resultHeader}>
              <View>
                <Text style={styles.orderIdText}>Order #{result.order_id}</Text>
                <Text style={styles.dateText}>
                  {new Date(result.created_at).toLocaleString()}
                </Text>
              </View>
              <View style={styles.statusPill}>
                <Text style={styles.statusPillText}>{result.status}</Text>
              </View>
            </View>

            {result.eta_display ? (
              <View style={styles.etaBox}>
                <Text style={styles.etaTime}>{result.eta_display.time}</Text>
                <Text style={styles.etaSub}>{result.eta_display.sub}</Text>
              </View>
            ) : null}

            {result.step_info ? (
              <View style={styles.stepsBlock}>
                <Text style={styles.sectionTitle}>Order Progress</Text>
                {result.step_info.is_cancelled ? (
                  <View style={styles.cancelledBanner}>
                    <Text style={styles.cancelledBannerText}>
                      ✕ {result.step_info.status_label}
                    </Text>
                  </View>
                ) : (
                  result.step_info.steps.map((step) => {
                    const isDone = step.state === 'completed';
                    const isActive = step.state === 'active';
                    return (
                      <View key={step.num} style={styles.stepRow}>
                        <View
                          style={[
                            styles.stepDot,
                            isDone && styles.stepDotDone,
                            isActive && styles.stepDotActive,
                          ]}
                        >
                          <Text style={styles.stepDotText}>
                            {isDone ? '✓' : step.num}
                          </Text>
                        </View>
                        <View style={styles.stepBody}>
                          <Text
                            style={[
                              styles.stepTitle,
                              (isDone || isActive) && styles.stepTitleActive,
                            ]}
                          >
                            {step.name}
                          </Text>
                          <Text style={styles.stepDesc}>{step.desc}</Text>
                        </View>
                      </View>
                    );
                  })
                )}
              </View>
            ) : null}

            <View style={styles.detailsGrid}>
              <Text style={styles.detailRow}>
                <Text style={styles.detailLabel}>Customer: </Text>
                {result.customer_label}
              </Text>
              <Text style={styles.detailRow}>
                <Text style={styles.detailLabel}>Delivery Area: </Text>
                {result.delivery_area}
              </Text>
              <Text style={styles.detailRow}>
                <Text style={styles.detailLabel}>Payment: </Text>
                ₹{result.total_amount} ({getPaymentLabel(result.payment_method)}
                {result.payment_status ? ` • ${result.payment_status}` : ''})
              </Text>
            </View>

            {result.privacy_protected ? (
              <View style={styles.privacyCard}>
                <Text style={styles.privacyTitle}>🔒 Privacy Protection Active</Text>
                <Text style={styles.privacyText}>
                  Full delivery address aur live driver GPS sirf order owner ke logged-in account ko dikhta hai.
                </Text>
                <Pressable
                  style={styles.loginInlineBtn}
                  onPress={() => router.push('/login')}
                >
                  <Text style={styles.loginInlineBtnText}>Login to View Live GPS</Text>
                </Pressable>
              </View>
            ) : liveTracking ? (
              <View style={styles.liveCard}>
                <View style={styles.liveTopRow}>
                  <Text style={styles.sectionTitle}>🛵 Live Delivery Status</Text>
                  <Text style={styles.liveBadge}>
                    {liveTracking.tracking_active
                      ? liveTracking.is_stale
                        ? 'GPS Delayed'
                        : 'LIVE GPS'
                      : liveTracking.is_terminal
                      ? 'Completed'
                      : 'Waiting'}
                  </Text>
                </View>
                <Text style={styles.liveStatusMsg}>
                  {liveTracking.status_message}
                </Text>

                {liveTracking.driver ? (
                  <Text style={styles.driverMeta}>
                    Partner: {liveTracking.driver.name} ({liveTracking.driver.vehicle_type}
                    {liveTracking.driver.vehicle_number
                      ? ` • ${liveTracking.driver.vehicle_number}`
                      : ''}
                    )
                  </Text>
                ) : null}

                {liveTracking.eta_minutes != null ||
                liveTracking.distance_km != null ? (
                  <Text style={styles.driverMetrics}>
                    {liveTracking.eta_minutes != null
                      ? `ETA ~${liveTracking.eta_minutes} mins`
                      : ''}
                    {liveTracking.eta_minutes != null &&
                    liveTracking.distance_km != null
                      ? ' • '
                      : ''}
                    {liveTracking.distance_km != null
                      ? `${liveTracking.distance_km} km away`
                      : ''}
                  </Text>
                ) : null}

                {liveTracking.driver_location ? (
                  <Text style={styles.coordsText}>
                    Driver GPS: {liveTracking.driver_location.latitude.toFixed(5)},{' '}
                    {liveTracking.driver_location.longitude.toFixed(5)}
                  </Text>
                ) : null}

                {liveTracking.destination ? (
                  <Pressable style={styles.mapsBtn} onPress={openGoogleMapsRoute}>
                    <Text style={styles.mapsBtnText}>🗺️ Open Route in Google Maps</Text>
                  </Pressable>
                ) : null}
              </View>
            ) : null}
          </View>
        ) : null}
      </ScrollView>
    </SafeAreaView>
  );
}

const styles = StyleSheet.create({
  safeArea: { flex: 1, backgroundColor: '#FFF8FA' },
  header: {
    flexDirection: 'row',
    alignItems: 'center',
    justifyContent: 'space-between',
    paddingHorizontal: 16,
    paddingVertical: 14,
    backgroundColor: '#FFFFFF',
    borderBottomWidth: 1,
    borderBottomColor: '#F3DFE9',
  },
  backText: { color: '#D63384', fontSize: 16, fontWeight: '800' },
  headerTitle: { fontSize: 18, fontWeight: '900', color: '#2B1F30' },
  cartPill: {
    backgroundColor: '#FDF2F8',
    borderWidth: 1,
    borderColor: '#FBCFE8',
    borderRadius: 999,
    paddingHorizontal: 10,
    paddingVertical: 5,
  },
  cartPillText: { color: '#A51655', fontSize: 12.5, fontWeight: '800' },
  content: { padding: 16, paddingBottom: 40, gap: 14 },
  heroCard: {
    backgroundColor: '#FFF0F6',
    borderWidth: 1,
    borderColor: '#FBCFE8',
    borderRadius: 20,
    padding: 18,
    alignItems: 'center',
  },
  eyebrow: {
    backgroundColor: '#FFFFFF',
    color: '#9D174D',
    fontSize: 10.5,
    fontWeight: '800',
    letterSpacing: 1.4,
    paddingHorizontal: 12,
    paddingVertical: 4,
    borderRadius: 999,
    overflow: 'hidden',
    marginBottom: 8,
  },
  heroTitle: {
    fontSize: 21,
    fontWeight: '900',
    color: '#2B1F30',
    textAlign: 'center',
  },
  heroSubtitle: {
    fontSize: 13,
    color: '#5B4655',
    textAlign: 'center',
    marginTop: 5,
    marginBottom: 14,
    lineHeight: 19,
  },
  searchRow: {
    flexDirection: 'row',
    alignItems: 'center',
    width: '100%',
    gap: 8,
  },
  searchInput: {
    flex: 1,
    backgroundColor: '#FFFFFF',
    borderWidth: 1.5,
    borderColor: '#F472B6',
    borderRadius: 999,
    paddingHorizontal: 16,
    paddingVertical: 11,
    fontSize: 15,
    fontWeight: '700',
    color: '#111827',
  },
  trackBtn: {
    backgroundColor: '#BE185D',
    borderRadius: 999,
    paddingHorizontal: 20,
    paddingVertical: 12,
    minWidth: 82,
    alignItems: 'center',
  },
  disabledBtn: { opacity: 0.6 },
  trackBtnText: { color: '#FFFFFF', fontSize: 14, fontWeight: '800' },
  errorBox: {
    backgroundColor: '#FEF2F2',
    borderWidth: 1,
    borderColor: '#FECACA',
    borderRadius: 12,
    padding: 13,
  },
  errorText: { color: '#991B1B', fontSize: 13.5, fontWeight: '700' },
  resultCard: {
    backgroundColor: '#FFFFFF',
    borderWidth: 1,
    borderColor: '#F5D5E5',
    borderRadius: 18,
    padding: 16,
    gap: 14,
  },
  resultHeader: {
    flexDirection: 'row',
    justifyContent: 'space-between',
    alignItems: 'center',
  },
  orderIdText: { fontSize: 18, fontWeight: '900', color: '#2B1F30' },
  dateText: { fontSize: 12, color: '#6A5363', marginTop: 2 },
  statusPill: {
    backgroundColor: '#FDF2F8',
    borderWidth: 1,
    borderColor: '#FBCFE8',
    borderRadius: 999,
    paddingHorizontal: 12,
    paddingVertical: 5,
  },
  statusPillText: { color: '#9D174D', fontSize: 12.5, fontWeight: '800' },
  etaBox: {
    backgroundColor: '#ECFDF5',
    borderWidth: 1,
    borderColor: '#A7F3D0',
    borderRadius: 12,
    padding: 12,
  },
  etaTime: { fontSize: 14.5, fontWeight: '800', color: '#065F46' },
  etaSub: { fontSize: 12.5, color: '#047857', marginTop: 2 },
  stepsBlock: { gap: 10 },
  sectionTitle: { fontSize: 14.5, fontWeight: '800', color: '#2B1F30' },
  cancelledBanner: {
    backgroundColor: '#FEF2F2',
    borderRadius: 10,
    padding: 10,
  },
  cancelledBannerText: { color: '#991B1B', fontWeight: '800', fontSize: 13 },
  stepRow: { flexDirection: 'row', alignItems: 'flex-start', gap: 10 },
  stepDot: {
    width: 26,
    height: 26,
    borderRadius: 999,
    backgroundColor: '#F3F4F6',
    alignItems: 'center',
    justifyContent: 'center',
  },
  stepDotDone: { backgroundColor: '#16A34A' },
  stepDotActive: { backgroundColor: '#D63384' },
  stepDotText: { color: '#FFFFFF', fontSize: 12, fontWeight: '800' },
  stepBody: { flex: 1 },
  stepTitle: { fontSize: 13.5, fontWeight: '700', color: '#6B7280' },
  stepTitleActive: { color: '#111827', fontWeight: '800' },
  stepDesc: { fontSize: 12, color: '#6B7280', marginTop: 1 },
  detailsGrid: {
    borderTopWidth: 1,
    borderTopColor: '#F3E5EC',
    paddingTop: 12,
    gap: 5,
  },
  detailRow: { fontSize: 13, color: '#374151', lineHeight: 19 },
  detailLabel: { fontWeight: '800', color: '#111827' },
  privacyCard: {
    backgroundColor: '#F8FAFC',
    borderWidth: 1,
    borderColor: '#E2E8F0',
    borderRadius: 12,
    padding: 13,
    gap: 8,
  },
  privacyTitle: { fontSize: 13.5, fontWeight: '800', color: '#1E293B' },
  privacyText: { fontSize: 12.5, color: '#475569', lineHeight: 18 },
  loginInlineBtn: {
    alignSelf: 'flex-start',
    backgroundColor: '#D63384',
    borderRadius: 9,
    paddingHorizontal: 14,
    paddingVertical: 8,
  },
  loginInlineBtnText: { color: '#FFFFFF', fontSize: 12.5, fontWeight: '800' },
  liveCard: {
    backgroundColor: '#FFF9FC',
    borderWidth: 1,
    borderColor: '#F5D5E5',
    borderRadius: 14,
    padding: 14,
    gap: 6,
  },
  liveTopRow: {
    flexDirection: 'row',
    justifyContent: 'space-between',
    alignItems: 'center',
  },
  liveBadge: {
    fontSize: 11.5,
    fontWeight: '800',
    color: '#047857',
    backgroundColor: '#ECFDF5',
    paddingHorizontal: 9,
    paddingVertical: 3,
    borderRadius: 999,
  },
  liveStatusMsg: { fontSize: 13, color: '#475569' },
  driverMeta: { fontSize: 13, fontWeight: '700', color: '#2B1F30' },
  driverMetrics: { fontSize: 13, fontWeight: '800', color: '#BE185D' },
  coordsText: { fontSize: 12, color: '#64748B' },
  mapsBtn: {
    marginTop: 6,
    backgroundColor: '#0F172A',
    borderRadius: 10,
    paddingVertical: 11,
    alignItems: 'center',
  },
  mapsBtnText: { color: '#FFFFFF', fontSize: 13, fontWeight: '800' },
});

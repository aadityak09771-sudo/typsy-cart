import React, { useCallback, useMemo, useState } from 'react';
import {
  ActivityIndicator,
  FlatList,
  Pressable,
  RefreshControl,
  SafeAreaView,
  StatusBar,
  StyleSheet,
  Text,
  View,
} from 'react-native';
import { useFocusEffect, useRouter } from 'expo-router';

import { useStore } from '@/context/store-context';
import { NotificationRecord } from '@/services/api';

type FilterMode = 'all' | 'unread';

export default function NotificationsScreen() {
  const router = useRouter();
  const {
    notifications,
    unreadNotificationCount,
    notificationsLoading,
    notificationsError,
    notificationsAuthRequired,
    refreshNotifications,
    markNotificationAsRead,
    markAllNotificationsAsRead,
    cartCount,
    openCart,
  } = useStore();

  const [filterMode, setFilterMode] = useState<FilterMode>('all');
  const [refreshing, setRefreshing] = useState(false);

  useFocusEffect(
    useCallback(() => {
      void refreshNotifications();
    }, [refreshNotifications])
  );

  const visibleItems = useMemo(() => {
    if (filterMode === 'unread') {
      return notifications.filter((item) => !item.is_read);
    }
    return notifications;
  }, [filterMode, notifications]);

  const handleRefresh = async () => {
    setRefreshing(true);
    try {
      await refreshNotifications();
    } finally {
      setRefreshing(false);
    }
  };

  const handlePressNotification = async (item: NotificationRecord) => {
    if (!item.is_read) {
      await markNotificationAsRead(item.id);
    }
    if (item.order_id) {
      router.push({
        pathname: '/orders',
        params: { orderId: String(item.order_id) },
      });
    }
  };

  const getEventEmoji = (eventType: string) => {
    const key = eventType.toLowerCase();
    if (key.includes('delivered')) return '🎉';
    if (key.includes('out_for_delivery')) return '🚚';
    if (key.includes('picked_up')) return '📦';
    if (key.includes('assigned') || key.includes('driver')) return '🛵';
    if (key.includes('cancelled')) return '✕';
    if (key.includes('placed') || key.includes('confirmed')) return '🛍️';
    return '🔔';
  };

  return (
    <SafeAreaView style={styles.container}>
      <StatusBar barStyle="dark-content" />

      <View style={styles.header}>
        <Pressable onPress={() => router.back()} hitSlop={8}>
          <Text style={styles.backText}>‹ Back</Text>
        </Pressable>

        <View style={styles.headerTitleWrap}>
          <Text style={styles.title}>Notifications</Text>
          {unreadNotificationCount > 0 ? (
            <View style={styles.unreadPill}>
              <Text style={styles.unreadPillText}>{unreadNotificationCount} unread</Text>
            </View>
          ) : null}
        </View>

        <View style={styles.headerRight}>
          {unreadNotificationCount > 0 ? (
            <Pressable
              onPress={() => void markAllNotificationsAsRead()}
              hitSlop={8}
            >
              <Text style={styles.markAllText}>Read All</Text>
            </Pressable>
          ) : null}
          <Pressable style={styles.cartPillBtn} onPress={openCart} hitSlop={8}>
            <Text style={styles.cartPillText}>
              🛒 {cartCount > 0 ? `(${cartCount})` : ''}
            </Text>
          </Pressable>
        </View>
      </View>

      {!notificationsAuthRequired ? (
        <View style={styles.filterBar}>
          <Pressable
            style={[
              styles.filterChip,
              filterMode === 'all' && styles.filterChipActive,
            ]}
            onPress={() => setFilterMode('all')}
          >
            <Text
              style={[
                styles.filterChipText,
                filterMode === 'all' && styles.filterChipTextActive,
              ]}
            >
              All ({notifications.length})
            </Text>
          </Pressable>

          <Pressable
            style={[
              styles.filterChip,
              filterMode === 'unread' && styles.filterChipActive,
            ]}
            onPress={() => setFilterMode('unread')}
          >
            <Text
              style={[
                styles.filterChipText,
                filterMode === 'unread' && styles.filterChipTextActive,
              ]}
            >
              Unread ({unreadNotificationCount})
            </Text>
          </Pressable>
        </View>
      ) : null}

      {notificationsAuthRequired ? (
        <View style={styles.centerBox}>
          <Text style={styles.emptyEmoji}>🔔</Text>
          <Text style={styles.emptyTitle}>Login for Notifications</Text>
          <Text style={styles.emptySubtitle}>
            Order confirmations, dispatch updates aur delivery alerts dekhne ke liye login karein.
          </Text>
          <Pressable
            style={styles.primaryBtn}
            onPress={() => router.push('/login')}
          >
            <Text style={styles.primaryBtnText}>Login</Text>
          </Pressable>
        </View>
      ) : notificationsLoading && notifications.length === 0 ? (
        <View style={styles.centerBox}>
          <ActivityIndicator size="large" color="#D63384" />
          <Text style={styles.emptySubtitle}>Loading notifications...</Text>
        </View>
      ) : notificationsError && notifications.length === 0 ? (
        <View style={styles.centerBox}>
          <Text style={styles.emptyEmoji}>⚠️</Text>
          <Text style={styles.emptyTitle}>Could not load notifications</Text>
          <Text style={styles.emptySubtitle}>{notificationsError}</Text>
          <Pressable
            style={styles.primaryBtn}
            onPress={() => void refreshNotifications()}
          >
            <Text style={styles.primaryBtnText}>Retry</Text>
          </Pressable>
        </View>
      ) : (
        <FlatList
          data={visibleItems}
          keyExtractor={(item) => String(item.id)}
          contentContainerStyle={
            visibleItems.length === 0 ? styles.emptyListContainer : styles.listContent
          }
          refreshControl={
            <RefreshControl
              refreshing={refreshing}
              onRefresh={() => void handleRefresh()}
              colors={['#D63384']}
              tintColor="#D63384"
            />
          }
          renderItem={({ item }) => (
            <Pressable
              style={[styles.card, !item.is_read && styles.cardUnread]}
              onPress={() => void handlePressNotification(item)}
            >
              <View style={styles.iconCircle}>
                <Text style={styles.iconEmoji}>{getEventEmoji(item.event_type)}</Text>
              </View>

              <View style={styles.cardBody}>
                <View style={styles.cardTopRow}>
                  <Text
                    style={[styles.cardTitle, !item.is_read && styles.cardTitleUnread]}
                    numberOfLines={2}
                  >
                    {item.title}
                  </Text>
                  {!item.is_read ? <View style={styles.unreadDot} /> : null}
                </View>

                <Text style={styles.cardMessage}>{item.message}</Text>

                <View style={styles.cardMetaRow}>
                  <Text style={styles.cardTime}>{item.created_at_display}</Text>
                  {item.order_id ? (
                    <Text style={styles.orderChip}>Order #{item.order_id} ›</Text>
                  ) : null}
                </View>
              </View>
            </Pressable>
          )}
          ListEmptyComponent={
            <View style={styles.centerBox}>
              <Text style={styles.emptyEmoji}>✨</Text>
              <Text style={styles.emptyTitle}>
                {filterMode === 'unread' ? 'No unread notifications' : 'No notifications yet'}
              </Text>
              <Text style={styles.emptySubtitle}>
                {filterMode === 'unread'
                  ? 'Aapke saare notifications read ho chuke hain.'
                  : 'Order updates aur alerts yahan dikhai denge.'}
              </Text>
            </View>
          }
        />
      )}
    </SafeAreaView>
  );
}

const styles = StyleSheet.create({
  container: {
    flex: 1,
    backgroundColor: '#FFF7FA',
  },
  header: {
    flexDirection: 'row',
    alignItems: 'center',
    justifyContent: 'space-between',
    paddingHorizontal: 18,
    paddingVertical: 15,
    backgroundColor: '#FFFFFF',
    borderBottomWidth: 1,
    borderBottomColor: '#F3DFE9',
  },
  backText: {
    color: '#D63384',
    fontSize: 17,
    fontWeight: '800',
  },
  headerTitleWrap: {
    flexDirection: 'row',
    alignItems: 'center',
    gap: 8,
  },
  title: {
    fontSize: 19,
    fontWeight: '900',
    color: '#29202A',
  },
  unreadPill: {
    backgroundColor: '#FCE0ED',
    paddingHorizontal: 8,
    paddingVertical: 3,
    borderRadius: 999,
  },
  unreadPillText: {
    color: '#B51F68',
    fontSize: 11,
    fontWeight: '800',
  },
  headerRight: {
    minWidth: 56,
    flexDirection: 'row',
    alignItems: 'center',
    justifyContent: 'flex-end',
    gap: 8,
  },
  cartPillBtn: {
    backgroundColor: '#FDF2F8',
    borderWidth: 1,
    borderColor: '#FBCFE8',
    borderRadius: 999,
    paddingHorizontal: 10,
    paddingVertical: 5,
  },
  cartPillText: {
    color: '#A51655',
    fontSize: 12,
    fontWeight: '800',
  },
  markAllText: {
    color: '#D63384',
    fontSize: 13,
    fontWeight: '800',
  },
  filterBar: {
    flexDirection: 'row',
    gap: 10,
    paddingHorizontal: 16,
    paddingVertical: 12,
    backgroundColor: '#FFF7FA',
  },
  filterChip: {
    backgroundColor: '#FFFFFF',
    borderWidth: 1,
    borderColor: '#E9D4E0',
    borderRadius: 999,
    paddingHorizontal: 14,
    paddingVertical: 7,
  },
  filterChipActive: {
    backgroundColor: '#D63384',
    borderColor: '#D63384',
  },
  filterChipText: {
    color: '#513347',
    fontSize: 12.5,
    fontWeight: '800',
  },
  filterChipTextActive: {
    color: '#FFFFFF',
  },
  listContent: {
    paddingHorizontal: 16,
    paddingBottom: 28,
    gap: 10,
  },
  emptyListContainer: {
    flexGrow: 1,
    justifyContent: 'center',
    padding: 24,
  },
  card: {
    flexDirection: 'row',
    backgroundColor: '#FFFFFF',
    borderRadius: 16,
    padding: 14,
    borderWidth: 1,
    borderColor: '#F3DFE9',
    gap: 12,
  },
  cardUnread: {
    backgroundColor: '#FFF0F6',
    borderColor: '#F472B6',
  },
  iconCircle: {
    width: 40,
    height: 40,
    borderRadius: 20,
    backgroundColor: '#FFFFFF',
    borderWidth: 1,
    borderColor: '#F3DFE9',
    alignItems: 'center',
    justifyContent: 'center',
  },
  iconEmoji: {
    fontSize: 18,
  },
  cardBody: {
    flex: 1,
  },
  cardTopRow: {
    flexDirection: 'row',
    alignItems: 'flex-start',
    justifyContent: 'space-between',
    gap: 8,
  },
  cardTitle: {
    flex: 1,
    fontSize: 14.5,
    fontWeight: '700',
    color: '#3D2B38',
  },
  cardTitleUnread: {
    fontWeight: '900',
    color: '#29202A',
  },
  unreadDot: {
    width: 9,
    height: 9,
    borderRadius: 5,
    backgroundColor: '#D63384',
    marginTop: 5,
  },
  cardMessage: {
    fontSize: 13,
    color: '#5E4B57',
    marginTop: 4,
    lineHeight: 19,
  },
  cardMetaRow: {
    flexDirection: 'row',
    justifyContent: 'space-between',
    alignItems: 'center',
    marginTop: 8,
  },
  cardTime: {
    fontSize: 11.5,
    color: '#8D7784',
    fontWeight: '600',
  },
  orderChip: {
    fontSize: 11.5,
    fontWeight: '800',
    color: '#B51F68',
  },
  centerBox: {
    flex: 1,
    alignItems: 'center',
    justifyContent: 'center',
    padding: 28,
  },
  emptyEmoji: {
    fontSize: 52,
    marginBottom: 12,
  },
  emptyTitle: {
    fontSize: 20,
    fontWeight: '900',
    color: '#29202A',
    textAlign: 'center',
  },
  emptySubtitle: {
    fontSize: 13.5,
    color: '#7A6472',
    textAlign: 'center',
    marginTop: 8,
    lineHeight: 20,
  },
  primaryBtn: {
    marginTop: 20,
    backgroundColor: '#D63384',
    paddingHorizontal: 28,
    paddingVertical: 13,
    borderRadius: 12,
  },
  primaryBtnText: {
    color: '#FFFFFF',
    fontWeight: '800',
    fontSize: 15,
  },
});

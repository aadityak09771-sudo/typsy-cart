
import React, { useCallback, useState } from 'react';
import {
  ActivityIndicator,
  BackHandler,
  KeyboardAvoidingView,
  Platform,
  Pressable,
  ScrollView,
  StatusBar,
  StyleSheet,
  Text,
  TextInput,
  View,
} from 'react-native';
import { useSafeAreaInsets } from 'react-native-safe-area-context';
import { useFocusEffect, useRouter } from 'expo-router';
import { StoreHeader } from '@/components/store-header';
import { useResponsiveLayout } from '@/hooks/use-responsive-layout';
import { useStore } from '@/context/store-context';
import {
  fetchCustomerProfile,
  logoutCustomer,
  parseApiError,
  setApiAuthToken,
  updateCustomerProfile,
} from '@/services/api';
import {
  AuthUser,
  clearAuthSession,
  getAuthToken,
  getStoredUser,
  setStoredUser,
} from '@/services/auth-storage';

type User = AuthUser;

const MenuItem = ({
  emoji,
  title,
  subtitle,
  onPress,
}: {
  emoji: string;
  title: string;
  subtitle: string;
  onPress: () => void;
}) => (
  <Pressable style={styles.menuItem} onPress={onPress}>
    <View style={styles.menuIcon}>
      <Text style={styles.menuEmoji}>{emoji}</Text>
    </View>

    <View style={styles.menuTextContainer}>
      <Text style={styles.menuTitle}>{title}</Text>
      <Text style={styles.menuSubtitle}>{subtitle}</Text>
    </View>

    <Text style={styles.arrow}>›</Text>
  </Pressable>
);

export default function ProfileScreen() {
  const insets = useSafeAreaInsets();
  const layout = useResponsiveLayout();
  const router = useRouter();
  const {
    wishlistCount,
    refreshCart,
    clearCartLocal,
    refreshWishlist,
    clearWishlistLocal,
    addresses,
    selectedLocation,
    refreshAddresses,
    clearAddressesLocal,
    unreadNotificationCount,
    refreshNotifications,
    clearNotificationsLocal,
    showDialog,
    showToast,
  } = useStore();

  const [loading, setLoading] = useState(true);
  const [loggingOut, setLoggingOut] = useState(false);
  const [token, setToken] = useState<string | null>(null);
  const [user, setUser] = useState<User | null>(null);
  const [searchQuery, setSearchQuery] = useState('');

  const [editingProfile, setEditingProfile] = useState(false);
  const [savingProfile, setSavingProfile] = useState(false);
  const [editFirstName, setEditFirstName] = useState('');
  const [editLastName, setEditLastName] = useState('');
  const [editUsername, setEditUsername] = useState('');
  const [profileEditError, setProfileEditError] = useState('');

  const loadProfile = useCallback(async () => {
    try {
      setLoading(true);

      const savedToken = await getAuthToken();
      const savedUser = await getStoredUser();

      setToken(savedToken);

      if (!savedToken) {
        setApiAuthToken(null);
        setUser(null);
        return;
      }

      setApiAuthToken(savedToken);

      if (savedUser) {
        setUser(savedUser);
      }

      const data = await fetchCustomerProfile(savedToken);

      if (!data.success || !data.user) {
        throw new Error(data.error || 'Profile load nahi ho paya.');
      }

      setUser(data.user);
      await setStoredUser(data.user);
    } catch (error) {
      const parsed = parseApiError(error, 'Profile load nahi ho paya.');
      if (parsed.status === 401) {
        await clearAuthSession();
        setApiAuthToken(null);
        setToken(null);
        setUser(null);
        return;
      }
      console.log('Profile error:', parsed.message);
    } finally {
      setLoading(false);
    }
  }, []);

  useFocusEffect(
    useCallback(() => {
      loadProfile();
      void refreshCart(undefined, { throttleMs: 3000 });
      void refreshWishlist();
      void refreshAddresses();
      void refreshNotifications();
      const sub = BackHandler.addEventListener('hardwareBackPress', () => {
        router.replace('/(tabs)');
        return true;
      });
      return () => sub.remove();
    }, [loadProfile, refreshCart, refreshWishlist, refreshAddresses, refreshNotifications, router])
  );

  const handleLogout = () => {
    showDialog({
      title: 'Logout?',
      message: 'Are you sure you want to log out of TipsyCart?',
      tone: 'warning',
      buttons: [
        { text: 'Cancel', style: 'cancel' },
        {
          text: 'Logout',
          style: 'destructive',
          onPress: () => {
            void (async () => {
              try {
                setLoggingOut(true);

                const savedToken = await getAuthToken();

                if (savedToken) {
                  try {
                    await logoutCustomer(savedToken);
                  } catch (logoutErr) {
                    const parsed = parseApiError(logoutErr, 'Logout failed.');
                    if (parsed.status !== 401) {
                      throw logoutErr;
                    }
                  }
                }

                await clearAuthSession();
                setApiAuthToken(null);
                await Promise.all([
                  clearCartLocal(),
                  clearWishlistLocal(),
                  clearAddressesLocal(),
                ]);
                clearNotificationsLocal();

                setToken(null);
                setUser(null);

                showToast('Logged Out', 'You have been logged out successfully.', 'success');
              } catch {
                showDialog({
                  title: 'Logout Error',
                  message:
                    'Could not complete logout. Please check your internet connection and try again.',
                  tone: 'error',
                });
              } finally {
                setLoggingOut(false);
              }
            })();
          },
        },
      ],
    });
  };

  const goToOrders = () => {
    router.push('/orders');
  };

  const goToAddresses = () => {
    router.push('/addresses');
  };

  const goToWishlist = () => {
    router.push('/wishlist');
  };

  function openProfileEditor() {
    if (!user) {
      return;
    }
    setProfileEditError('');
    setEditFirstName(user.first_name || '');
    setEditLastName(user.last_name || '');
    setEditUsername(user.username || '');
    setEditingProfile(true);
  }

  async function handleSaveProfile() {
    const cleanUsername = editUsername.trim();
    if (!cleanUsername) {
      setProfileEditError('Username cannot be empty.');
      return;
    }
    try {
      setSavingProfile(true);
      setProfileEditError('');
      const savedToken = await getAuthToken();
      const res = await updateCustomerProfile(
        {
          first_name: editFirstName.trim(),
          last_name: editLastName.trim(),
          username: cleanUsername,
        },
        savedToken ?? undefined
      );
      if (!res.success || !res.user) {
        throw new Error(res.error || res.message || 'Profile update failed.');
      }
      setUser(res.user);
      await setStoredUser(res.user);
      setEditingProfile(false);
      showToast('Profile Updated', 'Your profile has been saved.', 'success');
    } catch (error) {
      const parsed = parseApiError(error, 'Could not update profile.');
      setProfileEditError(parsed.message);
    } finally {
      setSavingProfile(false);
    }
  }

  if (loading) {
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
        />
        <View style={styles.center}>
          <ActivityIndicator size="large" color="#0F2544" />
          <Text style={styles.loadingText}>Loading account...</Text>
        </View>
      </View>
    );
  }

  const displayName = user
    ? [user.first_name, user.last_name].filter(Boolean).join(' ') || user.username
    : '';

  return (
    <View style={[styles.container, { paddingTop: insets.top }]}>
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
      />
      <KeyboardAvoidingView
        style={{ flex: 1 }}
        behavior={Platform.OS === 'ios' ? 'padding' : 'height'}
      >
        <ScrollView
          contentContainerStyle={[
            styles.content,
            {
              paddingHorizontal: layout.horizontalPadding,
              maxWidth: layout.readingMaxWidth,
              width: '100%',
              alignSelf: 'center',
            },
          ]}
          showsVerticalScrollIndicator={false}
          keyboardShouldPersistTaps="handled"
        >
        <View style={styles.profileCard}>
          <View style={styles.profileCardHead}>
            <Text style={styles.heading}>My Profile</Text>
            {token && user && !editingProfile ? (
              <Pressable style={styles.editPillBtn} onPress={openProfileEditor}>
                <Text style={styles.editPillText}>✎ Edit Profile</Text>
              </Pressable>
            ) : null}
          </View>

          {token && user ? (
            <>
              <View style={styles.avatar}>
                <Text style={styles.avatarText}>
                  {(displayName || user.username || 'U').charAt(0).toUpperCase()}
                </Text>
              </View>

              <Text style={styles.username}>{displayName}</Text>
              <Text style={styles.handleText}>@{user.username}</Text>
              <Text style={styles.email}>{user.email}</Text>

              {editingProfile ? (
                <View style={styles.editFormCard}>
                  <View style={styles.editRow}>
                    <View style={styles.editCol}>
                      <Text style={styles.editLabel}>First Name</Text>
                      <TextInput
                        style={styles.editInput}
                        value={editFirstName}
                        onChangeText={setEditFirstName}
                        placeholder="First name"
                        editable={!savingProfile}
                      />
                    </View>
                    <View style={styles.editCol}>
                      <Text style={styles.editLabel}>Last Name</Text>
                      <TextInput
                        style={styles.editInput}
                        value={editLastName}
                        onChangeText={setEditLastName}
                        placeholder="Last name"
                        editable={!savingProfile}
                      />
                    </View>
                  </View>

                  <Text style={styles.editLabel}>Username *</Text>
                  <TextInput
                    style={styles.editInput}
                    value={editUsername}
                    onChangeText={setEditUsername}
                    placeholder="Username"
                    autoCapitalize="none"
                    editable={!savingProfile}
                  />

                  {profileEditError ? (
                    <Text style={styles.editErrorText}>{profileEditError}</Text>
                  ) : null}

                  <View style={styles.editActionsRow}>
                    <Pressable
                      style={styles.editCancelBtn}
                      disabled={savingProfile}
                      onPress={() => setEditingProfile(false)}
                    >
                      <Text style={styles.editCancelText}>Cancel</Text>
                    </Pressable>
                    <Pressable
                      style={styles.editSaveBtn}
                      disabled={savingProfile}
                      onPress={() => void handleSaveProfile()}
                    >
                      {savingProfile ? (
                        <ActivityIndicator size="small" color="#FFFFFF" />
                      ) : (
                        <Text style={styles.editSaveText}>Save Profile</Text>
                      )}
                    </Pressable>
                  </View>
                </View>
              ) : null}

              <Pressable style={styles.primaryButton} onPress={goToOrders}>
                <Text style={styles.primaryButtonText}>📦  My Orders</Text>
              </Pressable>

              <Pressable
                style={styles.secondaryButton}
                onPress={() => router.push('/login')}
              >
                <Text style={styles.secondaryButtonText}>
                  Switch Account
                </Text>
              </Pressable>
            </>
          ) : (
            <>
              <View style={styles.avatar}>
                <Text style={styles.avatarText}>👤</Text>
              </View>

              <Text style={styles.welcome}>Welcome to Tipsy Cart!</Text>

              <Text style={styles.description}>
                Login or register to manage your orders, wishlist, and saved delivery addresses.
              </Text>

              <Pressable
                style={styles.primaryButton}
                onPress={() => router.push('/login')}
              >
                <Text style={styles.primaryButtonText}>Login</Text>
              </Pressable>

              <Pressable
                style={styles.secondaryButton}
                onPress={() => router.push('/register')}
              >
                <Text style={styles.secondaryButtonText}>
                  Create New Account
                </Text>
              </Pressable>
            </>
          )}
        </View>

        <Text style={styles.sectionTitle}>My Account &amp; Orders</Text>

        <View style={styles.menuCard}>
          <MenuItem
            emoji="📦"
            title="My Orders"
            subtitle="View all past orders &amp; live delivery tracking"
            onPress={goToOrders}
          />

          <View style={styles.separator} />

          <MenuItem
            emoji="🔍"
            title="Track Order"
            subtitle="Check order status using your Order ID"
            onPress={() => router.push('/track-order')}
          />

          <View style={styles.separator} />

          <MenuItem
            emoji="📍"
            title="My Addresses"
            subtitle={
              selectedLocation
                ? `Active: ${selectedLocation.display}`
                : addresses.length > 0
                  ? `${addresses.length} saved ${addresses.length === 1 ? 'address' : 'addresses'}`
                  : 'Manage saved delivery addresses & pins'
            }
            onPress={goToAddresses}
          />

          <View style={styles.separator} />

          <MenuItem
            emoji="❤️"
            title="My Wishlist"
            subtitle={
              wishlistCount > 0
                ? `${wishlistCount} saved ${wishlistCount === 1 ? 'product' : 'products'}`
                : 'Your saved favourite products'
            }
            onPress={goToWishlist}
          />

          <View style={styles.separator} />

          <MenuItem
            emoji="🔔"
            title="Notifications"
            subtitle={
              unreadNotificationCount > 0
                ? `${unreadNotificationCount} unread alert${unreadNotificationCount === 1 ? '' : 's'}`
                : 'Order & delivery updates'
            }
            onPress={() => router.push('/notifications')}
          />

          <View style={styles.separator} />

          <MenuItem
            emoji="🔑"
            title="Reset Password"
            subtitle="Set or update your password via email OTP"
            onPress={() => router.push('/forgot-password')}
          />
        </View>

        <Text style={styles.sectionTitle}>Help &amp; Information</Text>

        <View style={styles.menuCard}>
          <MenuItem
            emoji="🎧"
            title="Help Center"
            subtitle="Support, orders, policies &amp; quick answers"
            onPress={() => router.push('/help')}
          />

          <View style={styles.separator} />

          <MenuItem
            emoji="✉️"
            title="Contact Us"
            subtitle="Reach our Kanpur support team"
            onPress={() => router.push('/contact')}
          />

          <View style={styles.separator} />

          <MenuItem
            emoji="❓"
            title="FAQs"
            subtitle="Common questions &amp; answers"
            onPress={() => router.push('/faqs')}
          />

          <View style={styles.separator} />

          <MenuItem
            emoji="ℹ️"
            title="About Us"
            subtitle="Know more about TipsyCart Kanpur"
            onPress={() => router.push('/about')}
          />
        </View>

        <Text style={styles.sectionTitle}>Policies &amp; Legal</Text>

        <View style={styles.menuCard}>
          <MenuItem
            emoji="🚚"
            title="Shipping & Delivery Policy"
            subtitle="Kanpur 10 km service area, packaging &amp; tracking"
            onPress={() => router.push('/shipping')}
          />

          <View style={styles.separator} />

          <MenuItem
            emoji="↩️"
            title="Return & Refund Policy"
            subtitle="Replacement, hygiene &amp; refund guidelines"
            onPress={() => router.push('/returns')}
          />

          <View style={styles.separator} />

          <MenuItem
            emoji="🔒"
            title="Privacy Policy"
            subtitle="How we protect your personal &amp; payment data"
            onPress={() => router.push('/privacy')}
          />

          <View style={styles.separator} />

          <MenuItem
            emoji="📜"
            title="Terms & Conditions"
            subtitle="Platform guidelines &amp; governing law"
            onPress={() => router.push('/terms')}
          />
        </View>

        {token && user ? (
          <Pressable
            style={styles.logoutButton}
            onPress={handleLogout}
            disabled={loggingOut}
          >
            <Text style={styles.logoutText}>
              {loggingOut ? 'Logging out...' : '🚪  Logout'}
            </Text>
          </Pressable>
        ) : null}

        <Text style={styles.footer}>
          Shopping that cares for you. ❤️
        </Text>
        <Text style={styles.version}>TipsyCart • Version 1.0.0</Text>
      </ScrollView>
      </KeyboardAvoidingView>
    </View>
  );
}

const styles = StyleSheet.create({
  safeArea: {
    flex: 1,
    backgroundColor: '#F8FAFC',
  },
  container: {
    flex: 1,
    backgroundColor: '#F8FAFC',
  },
  center: {
    flex: 1,
    justifyContent: 'center',
    alignItems: 'center',
    backgroundColor: '#F8FAFC',
  },
  loadingText: {
    marginTop: 12,
    color: '#777',
  },
  content: {
    padding: 16,
    paddingBottom: 32,
    flexGrow: 1,
  },
  profileCardHead: {
    flexDirection: 'row',
    alignItems: 'center',
    justifyContent: 'space-between',
    marginBottom: 16,
  },
  editPillBtn: {
    backgroundColor: '#FFF7ED',
    borderWidth: 1,
    borderColor: '#0F2544',
    borderRadius: 999,
    paddingHorizontal: 12,
    paddingVertical: 5,
  },
  editPillText: {
    fontSize: 12,
    fontWeight: '800',
    color: '#0F2544',
  },
  handleText: {
    fontSize: 13,
    fontWeight: '700',
    color: '#0F2544',
    textAlign: 'center',
    marginTop: 2,
  },
  editFormCard: {
    backgroundColor: '#FFF8FB',
    borderWidth: 1,
    borderColor: '#FED7AA',
    borderRadius: 14,
    padding: 12,
    marginBottom: 14,
  },
  editRow: {
    flexDirection: 'row',
    flexWrap: 'wrap',
    gap: 8,
  },
  editCol: {
    flex: 1,
    minWidth: 120,
  },
  editLabel: {
    fontSize: 11,
    fontWeight: '800',
    color: '#1E293B',
    marginTop: 6,
    marginBottom: 4,
  },
  editInput: {
    backgroundColor: '#FFFFFF',
    borderWidth: 1,
    borderColor: '#E2E8F0',
    borderRadius: 10,
    paddingHorizontal: 10,
    paddingVertical: 8,
    fontSize: 13,
    color: '#0F172A',
  },
  editErrorText: {
    color: '#B91C1C',
    fontSize: 12,
    fontWeight: '700',
    marginTop: 6,
  },
  editActionsRow: {
    flexDirection: 'row',
    gap: 8,
    marginTop: 10,
  },
  editCancelBtn: {
    flex: 1,
    backgroundColor: '#FFFFFF',
    borderWidth: 1,
    borderColor: '#CBD5E1',
    borderRadius: 10,
    paddingVertical: 9,
    alignItems: 'center',
  },
  editCancelText: {
    color: '#334155',
    fontSize: 13,
    fontWeight: '700',
  },
  editSaveBtn: {
    flex: 1.4,
    backgroundColor: '#0F2544',
    borderRadius: 10,
    paddingVertical: 9,
    alignItems: 'center',
  },
  editSaveText: {
    color: '#FFFFFF',
    fontSize: 13,
    fontWeight: '800',
  },
  profileCard: {
    backgroundColor: '#FFFFFF',
    borderRadius: 22,
    padding: 20,
    borderWidth: 1,
    borderColor: '#E2E8F0',
    elevation: 3,
    shadowColor: '#000',
    shadowOpacity: 0.06,
    shadowRadius: 10,
  },
  heading: {
    fontSize: 21,
    fontWeight: '900',
    color: '#29202A',
  },
  avatar: {
    width: 82,
    height: 82,
    borderRadius: 41,
    backgroundColor: '#FCE0ED',
    alignSelf: 'center',
    justifyContent: 'center',
    alignItems: 'center',
    marginBottom: 14,
  },
  avatarText: {
    fontSize: 34,
    fontWeight: '900',
    color: '#F97316',
  },
  username: {
    fontSize: 21,
    fontWeight: '900',
    color: '#29202A',
    textAlign: 'center',
  },
  email: {
    fontSize: 14,
    color: '#888',
    textAlign: 'center',
    marginTop: 5,
    marginBottom: 18,
  },
  welcome: {
    fontSize: 19,
    fontWeight: '800',
    color: '#29202A',
    textAlign: 'center',
  },
  description: {
    fontSize: 14,
    lineHeight: 22,
    color: '#777',
    textAlign: 'center',
    marginTop: 10,
    marginBottom: 15,
  },
  primaryButton: {
    backgroundColor: '#F97316',
    padding: 15,
    borderRadius: 13,
    alignItems: 'center',
    marginTop: 10,
  },
  primaryButtonText: {
    color: '#FFFFFF',
    fontSize: 16,
    fontWeight: '800',
  },
  secondaryButton: {
    backgroundColor: '#FCE0ED',
    padding: 15,
    borderRadius: 13,
    alignItems: 'center',
    marginTop: 12,
  },
  secondaryButtonText: {
    color: '#B51F68',
    fontSize: 15,
    fontWeight: '800',
  },
  sectionTitle: {
    fontSize: 19,
    fontWeight: '900',
    color: '#29202A',
    marginTop: 27,
    marginBottom: 13,
    marginLeft: 3,
  },
  menuCard: {
    backgroundColor: '#FFFFFF',
    borderRadius: 20,
    paddingHorizontal: 15,
    borderWidth: 1,
    borderColor: '#E2E8F0',
    elevation: 2,
    shadowColor: '#000',
    shadowOpacity: 0.04,
    shadowRadius: 8,
  },
  menuItem: {
    flexDirection: 'row',
    alignItems: 'center',
    paddingVertical: 16,
  },
  menuIcon: {
    width: 43,
    height: 43,
    borderRadius: 13,
    backgroundColor: '#FFF7ED',
    justifyContent: 'center',
    alignItems: 'center',
  },
  menuEmoji: {
    fontSize: 21,
  },
  menuTextContainer: {
    flex: 1,
    marginLeft: 13,
  },
  menuTitle: {
    fontSize: 15,
    fontWeight: '800',
    color: '#302430',
  },
  menuSubtitle: {
    fontSize: 12,
    color: '#999',
    marginTop: 4,
  },
  arrow: {
    fontSize: 27,
    color: '#C78BA8',
    marginLeft: 8,
  },
  separator: {
    height: 1,
    backgroundColor: '#F5E8EE',
  },
  logoutButton: {
    backgroundColor: '#FFFFFF',
    borderWidth: 1,
    borderColor: '#F3D5DF',
    padding: 16,
    borderRadius: 14,
    alignItems: 'center',
    marginTop: 20,
  },
  logoutText: {
    color: '#D32F2F',
    fontWeight: '800',
    fontSize: 15,
  },
  footer: {
    textAlign: 'center',
    color: '#A36F88',
    marginTop: 27,
    fontWeight: '700',
  },
  version: {
    textAlign: 'center',
    color: '#B5A1AB',
    fontSize: 11,
    marginTop: 8,
  },
});

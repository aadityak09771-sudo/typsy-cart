import { Platform } from 'react-native';
import AsyncStorage from '@react-native-async-storage/async-storage';
import * as SecureStore from 'expo-secure-store';

// SecureStore keys only permit [A-Za-z0-9._-]
const SECURE_TOKEN_KEY = 'tipsy_cart_auth_token_v1';
const LEGACY_TOKEN_KEY = '@tipsy_cart_auth_token_v1';
const USER_KEY = '@tipsy_cart_auth_user_v1';

export type AuthUser = {
  id?: number;
  username: string;
  email: string;
  first_name?: string;
  last_name?: string;
  date_joined?: string;
};

async function canUseSecureStore(): Promise<boolean> {
  if (Platform.OS === 'web') {
    return false;
  }
  try {
    return await SecureStore.isAvailableAsync();
  } catch {
    return false;
  }
}

export async function setAuthToken(token: string): Promise<void> {
  if (await canUseSecureStore()) {
    await SecureStore.setItemAsync(SECURE_TOKEN_KEY, token);
    // Remove any legacy plaintext token from AsyncStorage
    await AsyncStorage.removeItem(LEGACY_TOKEN_KEY).catch(() => {});
    return;
  }
  await AsyncStorage.setItem(LEGACY_TOKEN_KEY, token);
}

export async function getAuthToken(): Promise<string | null> {
  if (await canUseSecureStore()) {
    const secureToken = await SecureStore.getItemAsync(SECURE_TOKEN_KEY);
    if (secureToken) {
      return secureToken;
    }

    // One-time migration for existing logged-in sessions stored in AsyncStorage
    const legacyToken = await AsyncStorage.getItem(LEGACY_TOKEN_KEY);
    if (legacyToken) {
      await SecureStore.setItemAsync(SECURE_TOKEN_KEY, legacyToken).catch(() => {});
      await AsyncStorage.removeItem(LEGACY_TOKEN_KEY).catch(() => {});
      return legacyToken;
    }

    return null;
  }

  return AsyncStorage.getItem(LEGACY_TOKEN_KEY);
}

export async function setStoredUser(user: AuthUser): Promise<void> {
  await AsyncStorage.setItem(USER_KEY, JSON.stringify(user));
}

export async function getStoredUser(): Promise<AuthUser | null> {
  const raw = await AsyncStorage.getItem(USER_KEY);
  if (!raw) {
    return null;
  }
  try {
    return JSON.parse(raw) as AuthUser;
  } catch {
    return null;
  }
}

export async function clearAuthSession(): Promise<void> {
  if (await canUseSecureStore()) {
    await SecureStore.deleteItemAsync(SECURE_TOKEN_KEY).catch(() => {});
  }
  await AsyncStorage.multiRemove([LEGACY_TOKEN_KEY, USER_KEY]).catch(() => {});
}

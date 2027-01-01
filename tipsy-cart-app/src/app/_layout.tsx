
import { useEffect } from 'react';
import { DarkTheme, DefaultTheme, Stack, ThemeProvider } from 'expo-router';
import * as SplashScreen from 'expo-splash-screen';
import { useColorScheme } from 'react-native';
import { initialWindowMetrics, SafeAreaProvider } from 'react-native-safe-area-context';

import { AnimatedSplashOverlay } from '@/components/animated-icon';
import { StoreProvider } from '@/context/store-context';
import { GlobalCartOverlay } from '@/components/global-cart-overlay';
import { hydrateAuthSession } from '@/services/api';

SplashScreen.preventAutoHideAsync();

export default function RootLayout() {
  const colorScheme = useColorScheme();

  useEffect(() => {
    void hydrateAuthSession();
  }, []);

  return (
    <SafeAreaProvider initialMetrics={initialWindowMetrics}>
      <ThemeProvider
        value={colorScheme === 'dark' ? DarkTheme : DefaultTheme}
      >
        <StoreProvider>
          <AnimatedSplashOverlay />

          <Stack
            screenOptions={{
              headerShown: false,
              animation: 'slide_from_right',
            }}
          >
            <Stack.Screen
              name="(tabs)"
              options={{ headerShown: false }}
            />

            <Stack.Screen
              name="product/[id]"
              options={{ headerShown: false }}
            />

            <Stack.Screen
              name="login"
              options={{ headerShown: false }}
            />

            <Stack.Screen
              name="register"
              options={{ headerShown: false }}
            />

            <Stack.Screen
              name="orders"
              options={{ headerShown: false }}
            />

            <Stack.Screen
              name="wishlist"
              options={{ headerShown: false }}
            />

            <Stack.Screen
              name="addresses"
              options={{ headerShown: false }}
            />

            <Stack.Screen
              name="notifications"
              options={{ headerShown: false }}
            />
            <Stack.Screen name="about" options={{ headerShown: false }} />
            <Stack.Screen name="contact" options={{ headerShown: false }} />
            <Stack.Screen name="faqs" options={{ headerShown: false }} />
            <Stack.Screen name="help" options={{ headerShown: false }} />
            <Stack.Screen name="terms" options={{ headerShown: false }} />
            <Stack.Screen name="privacy" options={{ headerShown: false }} />
            <Stack.Screen name="shipping" options={{ headerShown: false }} />
            <Stack.Screen name="returns" options={{ headerShown: false }} />
            <Stack.Screen name="track-order" options={{ headerShown: false }} />
            <Stack.Screen name="forgot-password" options={{ headerShown: false }} />
          </Stack>
          <GlobalCartOverlay />
        </StoreProvider>
      </ThemeProvider>
    </SafeAreaProvider>
  );
}

import { Ionicons } from '@expo/vector-icons';
import React, { useEffect, useRef, useState } from 'react';
import { Animated, Image, Platform, Pressable, StyleSheet, Text, View } from 'react-native';
import { Tabs } from 'expo-router';

import { useStore } from '@/context/store-context';
import { useResponsiveLayout } from '@/hooks/use-responsive-layout';

type WebsiteTabBarProps = Parameters<
  NonNullable<React.ComponentProps<typeof Tabs>['tabBar']>
>[0];

const TAB_CONFIG: Record<
  string,
  {
    label: string;
    iconSource?: ReturnType<typeof require>;
    ionicon?: React.ComponentProps<typeof Ionicons>['name'];
  }
> = {
  index: {
    label: 'Home',
    iconSource: require('@/assets/images/tabIcons/home.png'),
  },
  explore: {
    label: 'Categories',
    iconSource: require('@/assets/images/tabIcons/explore.png'),
  },
  deals: {
    label: 'Deals',
    ionicon: 'flash',
  },
  cart: {
    label: 'Cart',
    ionicon: 'cart',
  },
  profile: {
    label: 'Account',
    ionicon: 'person',
  },
};

function WebsiteBottomTabBar({
  state,
  descriptors,
  emitter,
  navigateToTab,
  insets,
}: WebsiteTabBarProps) {
  const { cartCount } = useStore();
  const { isTablet, isSmallPhone } = useResponsiveLayout();
  const bottomPad = Math.max(insets.bottom, Platform.OS === 'android' ? 6 : 6);
  const [badgeScale] = useState(() => new Animated.Value(1));
  const prevCartCountRef = useRef(cartCount);

  useEffect(() => {
    if (cartCount > 0 && cartCount !== prevCartCountRef.current) {
      badgeScale.setValue(0.82);
      Animated.spring(badgeScale, {
        toValue: 1,
        friction: 4,
        tension: 180,
        useNativeDriver: true,
      }).start();
    }
    prevCartCountRef.current = cartCount;
  }, [cartCount, badgeScale]);

  return (
    <View
      style={[
        styles.tabBarContainer,
        {
          paddingBottom: bottomPad,
          paddingLeft: Math.max(insets.left, 6),
          paddingRight: Math.max(insets.right, 6),
        },
      ]}
    >
      <View style={[styles.tabBarInner, isTablet && styles.tabBarInnerWide]}>
        {state.routes.map((route, index) => {
          const config = TAB_CONFIG[route.name];
          if (!config) {
            return null;
          }
          const isFocused = state.index === index;
          const { options } = descriptors[route.key];

          const onPress = () => {
            const event = emitter.emit({
              type: 'tabPress',
              target: route.key,
              canPreventDefault: true,
            });
            if (!isFocused && !event.defaultPrevented) {
              navigateToTab(route.key);
            }
          };

          const onLongPress = () => {
            emitter.emit({
              type: 'tabLongPress',
              target: route.key,
            });
          };

          return (
            <Pressable
              key={route.key}
              accessibilityRole="button"
              accessibilityState={isFocused ? { selected: true } : {}}
              accessibilityLabel={options.tabBarAccessibilityLabel ?? config.label}
              onPress={onPress}
              onLongPress={onLongPress}
              style={[
                styles.tabItem,
                isSmallPhone && styles.tabItemCompact,
                isFocused && styles.tabItemActive,
              ]}
            >
              <View style={styles.iconWrap}>
                {config.iconSource ? (
                  <Image
                    source={config.iconSource}
                    style={[
                      styles.tabImgIcon,
                      { tintColor: isFocused ? '#FFFFFF' : '#0F2544' },
                    ]}
                    resizeMode="contain"
                  />
                ) : (
                  <Ionicons
                    name={config.ionicon || 'ellipse'}
                    size={19}
                    color={isFocused ? '#FFFFFF' : '#0F2544'}
                  />
                )}

                {route.name === 'cart' && cartCount > 0 ? (
                  <Animated.View
                    style={[
                      styles.cartBadge,
                      isFocused && styles.cartBadgeActive,
                      { transform: [{ scale: badgeScale }] },
                    ]}
                  >
                    <Text
                      style={[
                        styles.cartBadgeText,
                        isFocused && styles.cartBadgeTextActive,
                      ]}
                      maxFontSizeMultiplier={1.2}
                    >
                      {cartCount > 99 ? '99+' : cartCount}
                    </Text>
                  </Animated.View>
                ) : null}
              </View>

              <Text
                style={[
                  styles.tabLabel,
                  isSmallPhone && styles.tabLabelCompact,
                  isFocused && styles.tabLabelActive,
                ]}
                numberOfLines={1}
                maxFontSizeMultiplier={1.25}
              >
                {config.label}
              </Text>
            </Pressable>
          );
        })}
      </View>
    </View>
  );
}

export default function AppTabs() {
  return (
    <Tabs
      screenOptions={{
        headerShown: false,
        tabBarHideOnKeyboard: false,
      }}
      tabBar={(props) => <WebsiteBottomTabBar {...props} />}
    >
      <Tabs.Screen name="index" options={{ title: 'Home' }} />
      <Tabs.Screen name="explore" options={{ title: 'Categories' }} />
      <Tabs.Screen name="deals" options={{ title: 'Deals' }} />
      <Tabs.Screen name="cart" options={{ title: 'Cart' }} />
      <Tabs.Screen name="profile" options={{ title: 'Account' }} />
    </Tabs>
  );
}

const styles = StyleSheet.create({
  tabBarContainer: {
    backgroundColor: '#FFFFFF',
    borderTopWidth: 1,
    borderTopColor: '#E2E8F0',
    paddingTop: 5,
    elevation: 12,
    shadowColor: '#0F2544',
    shadowOpacity: 0.08,
    shadowRadius: 12,
    shadowOffset: { width: 0, height: -4 },
    alignItems: 'center',
  },
  tabBarInner: {
    width: '100%',
    flexDirection: 'row',
    alignItems: 'center',
    gap: 2,
  },
  tabBarInnerWide: {
    maxWidth: 720,
    gap: 8,
  },
  tabItem: {
    flex: 1,
    minWidth: 0,
    alignItems: 'center',
    justifyContent: 'center',
    paddingVertical: 5,
    paddingHorizontal: 2,
    borderRadius: 14,
    gap: 2,
  },
  tabItemCompact: {
    paddingVertical: 4,
    paddingHorizontal: 1,
    borderRadius: 11,
  },
  tabItemActive: {
    backgroundColor: '#F97316',
    shadowColor: '#EA580C',
    shadowOpacity: 0.28,
    shadowRadius: 8,
    elevation: 4,
  },
  iconWrap: {
    position: 'relative',
    alignItems: 'center',
    justifyContent: 'center',
    height: 21,
  },
  tabImgIcon: {
    width: 19,
    height: 19,
  },
  cartBadge: {
    position: 'absolute',
    top: -4,
    right: -11,
    minWidth: 16,
    height: 16,
    borderRadius: 8,
    paddingHorizontal: 3,
    backgroundColor: '#F97316',
    alignItems: 'center',
    justifyContent: 'center',
    borderWidth: 1.5,
    borderColor: '#FFFFFF',
  },
  cartBadgeActive: {
    backgroundColor: '#FFFFFF',
    borderColor: '#F97316',
  },
  cartBadgeText: {
    color: '#FFFFFF',
    fontSize: 9,
    fontWeight: '900',
    lineHeight: 11,
  },
  cartBadgeTextActive: {
    color: '#F97316',
  },
  tabLabel: {
    fontSize: 10.5,
    fontWeight: '700',
    color: '#0F2544',
    lineHeight: 12,
  },
  tabLabelCompact: {
    fontSize: 9.5,
  },
  tabLabelActive: {
    color: '#FFFFFF',
    fontWeight: '800',
  },
});

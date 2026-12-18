import React from 'react';
import { Image, Platform, Pressable, StyleSheet, Text, View } from 'react-native';
import { Tabs } from 'expo-router';

import { useStore } from '@/context/store-context';

type WebsiteTabBarProps = Parameters<
  NonNullable<React.ComponentProps<typeof Tabs>['tabBar']>
>[0];

const TAB_CONFIG: Record<
  string,
  {
    label: string;
    iconSource?: ReturnType<typeof require>;
    emoji?: string;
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
    emoji: '⚡',
  },
  cart: {
    label: 'Cart',
    emoji: '🛒',
  },
  profile: {
    label: 'Account',
    emoji: '👤',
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
  const bottomPad = Math.max(insets.bottom, Platform.OS === 'android' ? 6 : 6);

  return (
    <View style={[styles.tabBarContainer, { paddingBottom: bottomPad }]}>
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
            style={[styles.tabItem, isFocused && styles.tabItemActive]}
          >
            <View style={styles.iconWrap}>
              {config.iconSource ? (
                <Image
                  source={config.iconSource}
                  style={[
                    styles.tabImgIcon,
                    { tintColor: isFocused ? '#FFFFFF' : '#475569' },
                  ]}
                  resizeMode="contain"
                />
              ) : (
                <Text style={[styles.emojiIcon, isFocused && styles.emojiIconActive]}>
                  {config.emoji}
                </Text>
              )}

              {route.name === 'cart' && cartCount > 0 ? (
                <View style={[styles.cartBadge, isFocused && styles.cartBadgeActive]}>
                  <Text
                    style={[
                      styles.cartBadgeText,
                      isFocused && styles.cartBadgeTextActive,
                    ]}
                  >
                    {cartCount > 99 ? '99+' : cartCount}
                  </Text>
                </View>
              ) : null}
            </View>

            <Text
              style={[styles.tabLabel, isFocused && styles.tabLabelActive]}
              numberOfLines={1}
            >
              {config.label}
            </Text>
          </Pressable>
        );
      })}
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
    flexDirection: 'row',
    alignItems: 'center',
    backgroundColor: '#FFFFFF',
    borderTopWidth: 1,
    borderTopColor: '#F1E6EE',
    paddingTop: 5,
    paddingHorizontal: 6,
    gap: 2,
    elevation: 12,
    shadowColor: '#0F172A',
    shadowOpacity: 0.08,
    shadowRadius: 12,
    shadowOffset: { width: 0, height: -4 },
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
  tabItemActive: {
    backgroundColor: '#BE185D',
    shadowColor: '#E11D48',
    shadowOpacity: 0.24,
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
  emojiIcon: {
    fontSize: 16,
    lineHeight: 20,
    color: '#475569',
  },
  emojiIconActive: {
    color: '#FFFFFF',
  },
  cartBadge: {
    position: 'absolute',
    top: -4,
    right: -11,
    minWidth: 16,
    height: 16,
    borderRadius: 8,
    paddingHorizontal: 3,
    backgroundColor: '#E11D48',
    alignItems: 'center',
    justifyContent: 'center',
    borderWidth: 1.5,
    borderColor: '#FFFFFF',
  },
  cartBadgeActive: {
    backgroundColor: '#FFFFFF',
    borderColor: '#BE185D',
  },
  cartBadgeText: {
    color: '#FFFFFF',
    fontSize: 9,
    fontWeight: '900',
    lineHeight: 11,
  },
  cartBadgeTextActive: {
    color: '#E11D48',
  },
  tabLabel: {
    fontSize: 10.5,
    fontWeight: '600',
    color: '#475569',
    lineHeight: 12,
  },
  tabLabelActive: {
    color: '#FFFFFF',
    fontWeight: '800',
  },
});

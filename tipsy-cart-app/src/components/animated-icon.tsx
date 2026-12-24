import { MaterialCommunityIcons } from '@expo/vector-icons';
import { Image } from 'expo-image';
import * as SplashScreen from 'expo-splash-screen';
import React, { useEffect, useRef, useState } from 'react';
import {
  Animated,
  Easing,
  StyleSheet,
  Text,
  useWindowDimensions,
  View,
} from 'react-native';
import { useSafeAreaInsets } from 'react-native-safe-area-context';

import { useStore } from '@/context/store-context';

const MIN_SPLASH_MS = 2600;
const MAX_SPLASH_MS = 3300;

type ProductIconItem = {
  icon: React.ComponentProps<typeof MaterialCommunityIcons>['name'];
  color: string;
};

const PRODUCT_ICON_SEQUENCE: ProductIconItem[] = [
  { icon: 'lipstick', color: '#F472B6' },             // Lipstick
  { icon: 'bottle-tonic-outline', color: '#FFFFFF' }, // Milk
  { icon: 'fish', color: '#38BDF8' },                 // Fish
  { icon: 'basket-outline', color: '#FBBF24' },       // Grocery
  { icon: 'teddy-bear', color: '#FDBA74' },           // Toy
  { icon: 'tshirt-crew-outline', color: '#FDE047' },  // Clothes
  { icon: 'tools', color: '#93C5FD' },                // Tools
];

export function AnimatedSplashOverlay() {
  const { width, height } = useWindowDimensions();
  const insets = useSafeAreaInsets();
  const { homepageLoading, categoriesLoading, markSplashDone } = useStore();

  const [visible, setVisible] = useState(true);
  const [minElapsed, setMinElapsed] = useState(false);
  const [activeIndex, setActiveIndex] = useState(0);

  const [overlayOpacity] = useState(() => new Animated.Value(1));
  const [logoScale] = useState(() => new Animated.Value(0.92));
  const [sideFloatAnim] = useState(() => new Animated.Value(0));
  const [itemOpacity] = useState(() => new Animated.Value(0));
  const [itemTranslateY] = useState(() => new Animated.Value(16));
  const [itemScale] = useState(() => new Animated.Value(0.85));
  const dismissedRef = useRef(false);

  useEffect(() => {
    Animated.timing(logoScale, {
      toValue: 1,
      duration: 420,
      easing: Easing.out(Easing.cubic),
      useNativeDriver: true,
    }).start();

    const sideLoop = Animated.loop(
      Animated.sequence([
        Animated.timing(sideFloatAnim, {
          toValue: 1,
          duration: 1900,
          easing: Easing.inOut(Easing.sin),
          useNativeDriver: true,
        }),
        Animated.timing(sideFloatAnim, {
          toValue: 0,
          duration: 1900,
          easing: Easing.inOut(Easing.sin),
          useNativeDriver: true,
        }),
      ])
    );
    sideLoop.start();

    const minTimer = setTimeout(() => setMinElapsed(true), MIN_SPLASH_MS);
    const maxTimer = setTimeout(() => setMinElapsed(true), MAX_SPLASH_MS);

    return () => {
      sideLoop.stop();
      clearTimeout(minTimer);
      clearTimeout(maxTimer);
    };
  }, [logoScale, sideFloatAnim]);

  useEffect(() => {
    if (!visible) {
      return;
    }

    let cancelled = false;

    itemOpacity.setValue(0);
    itemTranslateY.setValue(16);
    itemScale.setValue(0.85);

    const sequence = Animated.sequence([
      Animated.parallel([
        Animated.timing(itemOpacity, {
          toValue: 1,
          duration: 95,
          easing: Easing.out(Easing.cubic),
          useNativeDriver: true,
        }),
        Animated.timing(itemTranslateY, {
          toValue: 0,
          duration: 105,
          easing: Easing.out(Easing.cubic),
          useNativeDriver: true,
        }),
        Animated.timing(itemScale, {
          toValue: 1,
          duration: 105,
          easing: Easing.out(Easing.cubic),
          useNativeDriver: true,
        }),
      ]),
      Animated.delay(120),
      Animated.parallel([
        Animated.timing(itemOpacity, {
          toValue: 0,
          duration: 95,
          easing: Easing.in(Easing.cubic),
          useNativeDriver: true,
        }),
        Animated.timing(itemTranslateY, {
          toValue: -20,
          duration: 105,
          easing: Easing.in(Easing.cubic),
          useNativeDriver: true,
        }),
        Animated.timing(itemScale, {
          toValue: 0.9,
          duration: 105,
          easing: Easing.in(Easing.cubic),
          useNativeDriver: true,
        }),
      ]),
    ]);

    sequence.start(({ finished }) => {
      if (finished && !cancelled) {
        setActiveIndex((prev) => (prev + 1) % PRODUCT_ICON_SEQUENCE.length);
      }
    });

    return () => {
      cancelled = true;
      sequence.stop();
    };
  }, [visible, activeIndex, itemOpacity, itemTranslateY, itemScale]);

  useEffect(() => {
    const initReady = minElapsed && (!homepageLoading || !categoriesLoading);
    if (!initReady || dismissedRef.current) {
      return;
    }
    dismissedRef.current = true;
    Animated.timing(overlayOpacity, {
      toValue: 0,
      duration: 280,
      easing: Easing.out(Easing.ease),
      useNativeDriver: true,
    }).start(() => {
      setVisible(false);
      markSplashDone();
    });
  }, [
    minElapsed,
    homepageLoading,
    categoriesLoading,
    overlayOpacity,
    markSplashDone,
  ]);

  if (!visible) {
    return null;
  }

  const sideFloatY = sideFloatAnim.interpolate({
    inputRange: [0, 1],
    outputRange: [-4, 4],
  });
  const sideFloatReverseY = sideFloatAnim.interpolate({
    inputRange: [0, 1],
    outputRange: [4, -4],
  });

  const isCompact = width < 360 || height < 680;
  const emblemSize = isCompact ? 88 : 104;
  const logoSize = isCompact ? 64 : 78;
  const stageIconSize = isCompact ? 38 : 44;

  const sideLeft = Math.max(16, insets.left + 16);
  const sideRight = Math.max(16, insets.right + 16);
  const topAnchor = insets.top + Math.round(height * 0.12);
  const midAnchor = Math.round(height * 0.48);
  const bottomAnchor = insets.bottom + Math.round(height * 0.13);
  const centerHorizontalPadding = Math.max(58, Math.round(width * 0.16));

  const currentItem =
    PRODUCT_ICON_SEQUENCE[activeIndex % PRODUCT_ICON_SEQUENCE.length];

  return (
    <Animated.View
      onLayout={() => {
        void SplashScreen.hideAsync();
      }}
      style={[styles.overlay, { opacity: overlayOpacity }]}
    >
      <Image
        source={require('@/assets/images/splash-bg.jpg')}
        style={styles.bgImage}
        contentFit="cover"
      />

      {/* Subtle Floating Generic Side Icons inside Safe Area */}
      <Animated.View
        pointerEvents="none"
        style={[
          styles.sideIconWrap,
          { top: topAnchor, left: sideLeft, transform: [{ translateY: sideFloatY }] },
        ]}
      >
        <MaterialCommunityIcons name="food-apple-outline" size={24} color="rgba(255, 255, 255, 0.34)" />
      </Animated.View>

      <Animated.View
        pointerEvents="none"
        style={[
          styles.sideIconWrap,
          { top: topAnchor + 14, right: sideRight, transform: [{ translateY: sideFloatReverseY }] },
        ]}
      >
        <MaterialCommunityIcons name="bottle-tonic-outline" size={24} color="rgba(255, 255, 255, 0.34)" />
      </Animated.View>

      <Animated.View
        pointerEvents="none"
        style={[
          styles.sideIconWrap,
          { top: midAnchor, left: sideLeft, transform: [{ translateY: sideFloatReverseY }] },
        ]}
      >
        <MaterialCommunityIcons name="basket-outline" size={24} color="rgba(255, 255, 255, 0.32)" />
      </Animated.View>

      <Animated.View
        pointerEvents="none"
        style={[
          styles.sideIconWrap,
          { top: midAnchor - 10, right: sideRight, transform: [{ translateY: sideFloatY }] },
        ]}
      >
        <MaterialCommunityIcons name="lipstick" size={23} color="rgba(255, 255, 255, 0.32)" />
      </Animated.View>

      <Animated.View
        pointerEvents="none"
        style={[
          styles.sideIconWrap,
          { bottom: bottomAnchor + 10, left: sideLeft, transform: [{ translateY: sideFloatY }] },
        ]}
      >
        <MaterialCommunityIcons name="fish" size={24} color="rgba(255, 255, 255, 0.32)" />
      </Animated.View>

      <Animated.View
        pointerEvents="none"
        style={[
          styles.sideIconWrap,
          { bottom: bottomAnchor, right: sideRight, transform: [{ translateY: sideFloatReverseY }] },
        ]}
      >
        <MaterialCommunityIcons name="carrot" size={24} color="rgba(255, 255, 255, 0.32)" />
      </Animated.View>

      {/* Center Branding & Sequential Icon Animation */}
      <Animated.View
        style={[
          styles.centerBlock,
          {
            paddingHorizontal: centerHorizontalPadding,
            paddingTop: insets.top,
            paddingBottom: insets.bottom,
            transform: [{ scale: logoScale }],
          },
        ]}
      >
        <View
          style={[
            styles.logoEmblem,
            {
              width: emblemSize,
              height: emblemSize,
              borderRadius: isCompact ? 24 : 28,
            },
          ]}
        >
          <Image
            style={{ width: logoSize, height: logoSize }}
            source={require('@/assets/images/tipsycart-logo.png')}
            contentFit="contain"
          />
        </View>

        <View style={styles.wordmarkPill}>
          <Text
            style={[
              styles.brandWordmark,
              isCompact && styles.brandWordmarkCompact,
            ]}
          >
            <Text style={styles.brandNavy}>Tipsy</Text>
            <Text style={styles.brandYellow}>Cart</Text>
          </Text>
        </View>

        <Text style={[styles.tagline, isCompact && styles.taglineCompact]}>
          Everything you need, delivered with ease.
        </Text>

        <View style={styles.iconStage}>
          <Animated.View
            style={[
              styles.animatedIconWrap,
              {
                opacity: itemOpacity,
                transform: [
                  { translateY: itemTranslateY },
                  { scale: itemScale },
                ],
              },
            ]}
          >
            <MaterialCommunityIcons
              name={currentItem.icon}
              size={stageIconSize}
              color={currentItem.color}
            />
          </Animated.View>
        </View>
      </Animated.View>
    </Animated.View>
  );
}

const styles = StyleSheet.create({
  overlay: {
    ...StyleSheet.absoluteFill,
    zIndex: 999,
    backgroundColor: '#042466',
    alignItems: 'center',
    justifyContent: 'center',
    overflow: 'hidden',
  },
  bgImage: {
    ...StyleSheet.absoluteFill,
    width: '100%',
    height: '100%',
  },
  sideIconWrap: {
    position: 'absolute',
    width: 34,
    height: 34,
    alignItems: 'center',
    justifyContent: 'center',
  },
  centerBlock: {
    alignItems: 'center',
    justifyContent: 'center',
    width: '100%',
  },
  logoEmblem: {
    backgroundColor: '#FFFFFF',
    alignItems: 'center',
    justifyContent: 'center',
    borderWidth: 2,
    borderColor: 'rgba(255, 255, 255, 0.85)',
    shadowColor: '#000000',
    shadowOpacity: 0.22,
    shadowRadius: 14,
    shadowOffset: { width: 0, height: 6 },
    elevation: 10,
    marginBottom: 14,
  },
  wordmarkPill: {
    backgroundColor: '#FFFFFF',
    paddingHorizontal: 18,
    paddingVertical: 5,
    borderRadius: 999,
    marginBottom: 12,
    shadowColor: '#000000',
    shadowOpacity: 0.16,
    shadowRadius: 8,
    shadowOffset: { width: 0, height: 3 },
    elevation: 4,
  },
  brandWordmark: {
    fontSize: 28,
    fontWeight: '900',
    letterSpacing: 0.3,
  },
  brandWordmarkCompact: {
    fontSize: 24,
  },
  brandNavy: {
    color: '#0F2544',
  },
  brandYellow: {
    color: '#F59E0B',
  },
  tagline: {
    fontSize: 16,
    fontWeight: '700',
    color: '#FFFFFF',
    textAlign: 'center',
    lineHeight: 23,
    letterSpacing: 0.25,
    marginBottom: 20,
  },
  taglineCompact: {
    fontSize: 14.5,
    lineHeight: 20,
    marginBottom: 16,
  },
  iconStage: {
    height: 60,
    alignItems: 'center',
    justifyContent: 'center',
    width: '100%',
  },
  animatedIconWrap: {
    alignItems: 'center',
    justifyContent: 'center',
  },
});

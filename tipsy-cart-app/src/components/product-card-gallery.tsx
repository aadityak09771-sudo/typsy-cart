import React, { useCallback, useState } from 'react';
import { Ionicons } from '@expo/vector-icons';
import { Image } from 'expo-image';
import {
  LayoutChangeEvent,
  NativeScrollEvent,
  NativeSyntheticEvent,
  Pressable,
  ScrollView,
  StyleSheet,
  Text,
  View,
} from 'react-native';

import { optimizeThumbnailUrl } from '@/services/catalog';

type ProductCardGalleryProps = {
  images: string[];
  height?: number;
  width?: number;
  onPress?: () => void;
  fallbackIconSize?: number;
};

export const ProductCardGallery = React.memo(function ProductCardGallery({
  images,
  height = 112,
  width,
  onPress,
  fallbackIconSize = 28,
}: ProductCardGalleryProps) {
  const [measuredWidth, setMeasuredWidth] = useState(0);
  const [activeIndex, setActiveIndex] = useState(0);
  const [failedMap, setFailedMap] = useState<Record<string, true>>({});

  const containerWidth = width && width > 0 ? width : measuredWidth;

  const handleLayout = useCallback(
    (event: LayoutChangeEvent) => {
      if (width && width > 0) {
        return;
      }
      const nextWidth = Math.round(event.nativeEvent.layout.width);
      if (nextWidth > 0 && nextWidth !== measuredWidth) {
        setMeasuredWidth(nextWidth);
      }
    },
    [measuredWidth, width]
  );

  const handleScrollEnd = useCallback(
    (event: NativeSyntheticEvent<NativeScrollEvent>) => {
      if (containerWidth <= 0) {
        return;
      }
      const offsetX = event.nativeEvent.contentOffset.x;
      const nextIndex = Math.max(
        0,
        Math.min(images.length - 1, Math.round(offsetX / containerWidth))
      );
      setActiveIndex((prev) => (prev !== nextIndex ? nextIndex : prev));
    },
    [containerWidth, images.length]
  );

  const markFailed = useCallback((uri: string) => {
    setFailedMap((prev) => (prev[uri] ? prev : { ...prev, [uri]: true }));
  }, []);

  if (images.length === 0) {
    return (
      <View style={[styles.root, { height }]} onLayout={width ? undefined : handleLayout}>
        <Ionicons
          name="bag-handle-outline"
          size={fallbackIconSize}
          color="#94A3B8"
        />
      </View>
    );
  }

  if (images.length === 1) {
    const thumbUri = optimizeThumbnailUrl(images[0], 360);
    const failed = !thumbUri || Boolean(failedMap[thumbUri]);
    return (
      <View style={[styles.root, { height }]} onLayout={width ? undefined : handleLayout}>
        {failed ? (
          <Ionicons
            name="bag-handle-outline"
            size={fallbackIconSize}
            color="#94A3B8"
          />
        ) : (
          <Image
            source={{ uri: thumbUri }}
            style={styles.singleImage}
            contentFit="contain"
            cachePolicy="memory-disk"
            recyclingKey={thumbUri}
            transition={120}
            onError={() => markFailed(thumbUri)}
          />
        )}
      </View>
    );
  }

  const maxDots = Math.min(images.length, 6);
  const activeDotIndex =
    images.length <= 6
      ? activeIndex
      : Math.min(
          maxDots - 1,
          Math.floor((activeIndex / Math.max(1, images.length - 1)) * (maxDots - 1))
        );

  return (
    <View style={[styles.root, { height }]} onLayout={width ? undefined : handleLayout}>
      {containerWidth > 0 ? (
        <ScrollView
          horizontal
          pagingEnabled
          nestedScrollEnabled
          directionalLockEnabled
          showsHorizontalScrollIndicator={false}
          scrollEventThrottle={32}
          onMomentumScrollEnd={handleScrollEnd}
          style={{ width: containerWidth, height }}
        >
          {images.map((rawUri, idx) => {
            const thumbUri = optimizeThumbnailUrl(rawUri, 360);
            const failed = !thumbUri || Boolean(failedMap[thumbUri]);
            return (
              <Pressable
                key={`${rawUri}-${idx}`}
                onPress={onPress}
                style={[styles.slide, { width: containerWidth, height }]}
              >
                {failed ? (
                  <Ionicons
                    name="bag-handle-outline"
                    size={fallbackIconSize}
                    color="#94A3B8"
                  />
                ) : (
                  <Image
                    source={{ uri: thumbUri }}
                    style={styles.slideImage}
                    contentFit="contain"
                    cachePolicy="memory-disk"
                    recyclingKey={thumbUri}
                    transition={120}
                    onError={() => markFailed(thumbUri)}
                  />
                )}
              </Pressable>
            );
          })}
        </ScrollView>
      ) : (() => {
        const thumbUri = optimizeThumbnailUrl(images[0], 360);
        return !thumbUri || failedMap[thumbUri] ? (
          <Ionicons
            name="bag-handle-outline"
            size={fallbackIconSize}
            color="#94A3B8"
          />
        ) : (
          <Image
            source={{ uri: thumbUri }}
            style={styles.singleImage}
            contentFit="contain"
            cachePolicy="memory-disk"
            recyclingKey={thumbUri}
            transition={120}
            onError={() => markFailed(thumbUri)}
          />
        );
      })()}

      <View style={styles.dotsRow} pointerEvents="none">
        {Array.from({ length: maxDots }).map((_, dotIdx) => (
          <View
            key={dotIdx}
            style={[
              styles.dot,
              dotIdx === activeDotIndex && styles.dotActive,
            ]}
          />
        ))}
      </View>

      <View style={styles.counterPill} pointerEvents="none">
        <Text style={styles.counterText}>
          {activeIndex + 1}/{images.length}
        </Text>
      </View>
    </View>
  );
});

const styles = StyleSheet.create({
  root: {
    width: '100%',
    alignItems: 'center',
    justifyContent: 'center',
    position: 'relative',
    overflow: 'hidden',
  },
  singleImage: {
    width: '92%',
    height: '92%',
  },
  slide: {
    alignItems: 'center',
    justifyContent: 'center',
    paddingHorizontal: 6,
    paddingVertical: 4,
  },
  slideImage: {
    width: '94%',
    height: '92%',
  },
  dotsRow: {
    position: 'absolute',
    bottom: 5,
    alignSelf: 'center',
    flexDirection: 'row',
    alignItems: 'center',
    gap: 4,
    backgroundColor: 'rgba(255, 255, 255, 0.85)',
    paddingHorizontal: 6,
    paddingVertical: 3,
    borderRadius: 999,
  },
  dot: {
    width: 4.5,
    height: 4.5,
    borderRadius: 2.5,
    backgroundColor: '#CBD5E1',
  },
  dotActive: {
    width: 10,
    backgroundColor: '#F97316',
  },
  counterPill: {
    position: 'absolute',
    bottom: 5,
    right: 6,
    backgroundColor: 'rgba(15, 37, 68, 0.78)',
    paddingHorizontal: 5.5,
    paddingVertical: 2,
    borderRadius: 6,
  },
  counterText: {
    color: '#FFFFFF',
    fontSize: 9,
    fontWeight: '800',
  },
});

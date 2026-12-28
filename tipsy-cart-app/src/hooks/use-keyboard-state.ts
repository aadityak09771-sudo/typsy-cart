import React, { useCallback, useEffect, useRef, useState } from 'react';
import { Keyboard, KeyboardEvent, Platform, ScrollView } from 'react-native';

export type AppScrollViewRef = React.ComponentRef<typeof ScrollView>;

/**
 * Tracks soft-keyboard height across Android and iOS (including inside Modals)
 * and provides smooth field scroll-into-view helpers so lower form inputs stay accessible.
 */
export function useKeyboardState(active = true) {
  const [rawKeyboardHeight, setRawKeyboardHeight] = useState(0);
  const fieldPositionsRef = useRef<Record<string, number>>({});

  useEffect(() => {
    if (!active) {
      return;
    }

    const showEvent = Platform.OS === 'ios' ? 'keyboardWillShow' : 'keyboardDidShow';
    const hideEvent = Platform.OS === 'ios' ? 'keyboardWillHide' : 'keyboardDidHide';

    const onShow = (event: KeyboardEvent) => {
      const height = Math.max(0, event.endCoordinates?.height ?? 0);
      setRawKeyboardHeight(height);
    };

    const onHide = () => {
      setRawKeyboardHeight(0);
    };

    const showSub = Keyboard.addListener(showEvent, onShow);
    const hideSub = Keyboard.addListener(hideEvent, onHide);

    return () => {
      showSub.remove();
      hideSub.remove();
    };
  }, [active]);

  const keyboardHeight = active ? rawKeyboardHeight : 0;

  const registerFieldY = useCallback((fieldKey: string, y: number) => {
    fieldPositionsRef.current[fieldKey] = y;
  }, []);

  const scrollToField = useCallback(
    (
      scrollRef: React.RefObject<AppScrollViewRef | null>,
      fieldKey: string,
      extraOffset = 24
    ) => {
      const targetY = fieldPositionsRef.current[fieldKey];
      if (typeof targetY !== 'number') {
        return;
      }
      const delayMs = Platform.OS === 'android' ? 140 : 60;
      setTimeout(() => {
        scrollRef.current?.scrollTo({
          y: Math.max(0, targetY - extraOffset),
          animated: true,
        });
      }, delayMs);
    },
    []
  );

  return {
    keyboardHeight,
    registerFieldY,
    scrollToField,
  };
}

import { Ionicons } from '@expo/vector-icons';
import React, { useEffect, useState } from 'react';
import {
  Animated,
  Easing,
  Modal,
  Pressable,
  ScrollView,
  StyleSheet,
  Text,
  View,
} from 'react-native';
import { useSafeAreaInsets } from 'react-native-safe-area-context';

import { useResponsiveLayout } from '@/hooks/use-responsive-layout';

export type BrandToastTone = 'success' | 'info' | 'error';

export type BrandToastState = {
  id: number;
  title: string;
  message?: string;
  tone: BrandToastTone;
  actionLabel?: string;
  onAction?: () => void;
};

export type BrandDialogButton = {
  text: string;
  style?: 'default' | 'cancel' | 'destructive';
  onPress?: () => void;
};

export type BrandDialogConfig = {
  title: string;
  message: string;
  tone?: 'info' | 'warning' | 'error' | 'success';
  buttons?: BrandDialogButton[];
};

export type OrderSuccessEta =
  | string
  | {
      time?: string | null;
      sub?: string | null;
    };

export type OrderSuccessInfo = {
  orderId: string | number;
  amountText: string;
  paymentStatus: string;
  itemTotalText?: string;
  tipText?: string;
  addressText?: string;
  etaText?: OrderSuccessEta | null;
  etaSubText?: string;
  stepLabel?: string;
  discountLine?: string;
  noteLine?: string;
};

function toSafeText(value: unknown, fallback = ''): string {
  if (typeof value === 'string') {
    return value.trim();
  }
  if (typeof value === 'number' && Number.isFinite(value)) {
    return String(value);
  }
  return fallback;
}

function resolveOrderSuccessEta(
  rawEta: OrderSuccessInfo['etaText'],
  explicitSub?: string
): { timeText: string; subText: string } {
  if (typeof rawEta === 'string') {
    return {
      timeText: rawEta.trim(),
      subText: toSafeText(explicitSub),
    };
  }
  if (rawEta && typeof rawEta === 'object') {
    const timeVal = toSafeText((rawEta as { time?: unknown }).time);
    const subVal = toSafeText((rawEta as { sub?: unknown }).sub) || toSafeText(explicitSub);
    return {
      timeText: timeVal || subVal,
      subText: timeVal && subVal !== timeVal ? subVal : '',
    };
  }
  return {
    timeText: '',
    subText: toSafeText(explicitSub),
  };
}

export function BrandedToast({
  toast,
  onDismiss,
}: {
  toast: BrandToastState | null;
  onDismiss: () => void;
}) {
  const insets = useSafeAreaInsets();
  const [anim] = useState(() => new Animated.Value(0));

  useEffect(() => {
    if (!toast) {
      return;
    }
    anim.setValue(0);
    Animated.timing(anim, {
      toValue: 1,
      duration: 220,
      easing: Easing.out(Easing.cubic),
      useNativeDriver: true,
    }).start();

    const timer = setTimeout(() => {
      Animated.timing(anim, {
        toValue: 0,
        duration: 180,
        easing: Easing.in(Easing.cubic),
        useNativeDriver: true,
      }).start(() => {
        onDismiss();
      });
    }, 2500);

    return () => clearTimeout(timer);
  }, [toast, anim, onDismiss]);

  if (!toast) {
    return null;
  }

  const translateY = anim.interpolate({
    inputRange: [0, 1],
    outputRange: [-24, 0],
  });

  const iconName =
    toast.tone === 'error'
      ? 'alert-circle'
      : toast.tone === 'info'
        ? 'information-circle'
        : 'checkmark-circle';
  const iconColor =
    toast.tone === 'error'
      ? '#FCA5A5'
      : toast.tone === 'info'
        ? '#93C5FD'
        : '#4ADE80';

  return (
    <View
      pointerEvents="box-none"
      style={[styles.toastHost, { top: Math.max(insets.top + 8, 18) }]}
    >
      <Animated.View
        style={[
          styles.toastCard,
          toast.tone === 'error' && styles.toastCardError,
          { opacity: anim, transform: [{ translateY }] },
        ]}
      >
        <Ionicons name={iconName} size={20} color={iconColor} />
        <View style={styles.toastTextCol}>
          <Text style={styles.toastTitle} numberOfLines={1}>
            {toast.title}
          </Text>
          {toast.message ? (
            <Text style={styles.toastMessage} numberOfLines={2}>
              {toast.message}
            </Text>
          ) : null}
        </View>
        {toast.actionLabel && toast.onAction ? (
          <Pressable
            style={styles.toastActionBtn}
            onPress={() => {
              const handler = toast.onAction;
              onDismiss();
              handler?.();
            }}
          >
            <Text style={styles.toastActionText}>{toast.actionLabel}</Text>
          </Pressable>
        ) : null}
      </Animated.View>
    </View>
  );
}

export function BrandedDialogModal({
  dialog,
  onClose,
}: {
  dialog: BrandDialogConfig | null;
  onClose: () => void;
}) {
  if (!dialog) {
    return null;
  }

  const buttons =
    dialog.buttons && dialog.buttons.length > 0
      ? dialog.buttons
      : [{ text: 'OK', style: 'default' as const }];

  const tone = dialog.tone || 'info';
  const iconName =
    tone === 'error'
      ? 'alert-circle'
      : tone === 'warning'
        ? 'warning'
        : tone === 'success'
          ? 'checkmark-circle'
          : 'information-circle';
  const iconBg =
    tone === 'error'
      ? '#FEE2E2'
      : tone === 'warning'
        ? '#FFEDD5'
        : tone === 'success'
          ? '#DCFCE7'
          : '#EFF6FF';
  const iconColor =
    tone === 'error'
      ? '#DC2626'
      : tone === 'warning'
        ? '#EA580C'
        : tone === 'success'
          ? '#16A34A'
          : '#0F2544';

  return (
    <Modal
      visible
      transparent
      animationType="fade"
      onRequestClose={onClose}
    >
      <View style={styles.backdrop}>
        <View style={styles.dialogCard}>
          <View style={[styles.dialogIconCircle, { backgroundColor: iconBg }]}>
            <Ionicons name={iconName} size={26} color={iconColor} />
          </View>
          <Text style={styles.dialogTitle}>{dialog.title}</Text>
          <Text style={styles.dialogMessage}>{dialog.message}</Text>

          <View style={styles.dialogBtnRow}>
            {buttons.map((btn, idx) => {
              const isCancel = btn.style === 'cancel';
              const isDestructive = btn.style === 'destructive';
              return (
                <Pressable
                  key={`${btn.text}-${idx}`}
                  style={[
                    styles.dialogBtn,
                    isCancel
                      ? styles.dialogBtnCancel
                      : isDestructive
                        ? styles.dialogBtnDestructive
                        : styles.dialogBtnPrimary,
                  ]}
                  onPress={() => {
                    onClose();
                    btn.onPress?.();
                  }}
                >
                  <Text
                    style={[
                      styles.dialogBtnText,
                      isCancel && styles.dialogBtnCancelText,
                    ]}
                  >
                    {btn.text}
                  </Text>
                </Pressable>
              );
            })}
          </View>
        </View>
      </View>
    </Modal>
  );
}

export function OrderSuccessModal({
  info,
  onViewOrder,
  onContinueShopping,
}: {
  info: OrderSuccessInfo | null;
  onViewOrder: () => void;
  onContinueShopping: () => void;
}) {
  const layout = useResponsiveLayout();
  if (!info) {
    return null;
  }

  const orderIdText = toSafeText(info.orderId);
  const stepLabelText = toSafeText(info.stepLabel);
  const { timeText: etaTimeText, subText: etaSubText } = resolveOrderSuccessEta(
    info.etaText,
    info.etaSubText
  );
  const itemTotalText = toSafeText(info.itemTotalText);
  const tipText = toSafeText(info.tipText);
  const amountText = toSafeText(info.amountText);
  const paymentStatusText = toSafeText(info.paymentStatus);
  const addressText = toSafeText(info.addressText);
  const discountLineText = toSafeText(info.discountLine);
  const noteLineText = toSafeText(info.noteLine);

  return (
    <Modal
      visible
      transparent
      animationType="fade"
      onRequestClose={onContinueShopping}
    >
      <View style={styles.backdrop}>
        <View
          style={[
            styles.dialogCard,
            { maxHeight: Math.round(layout.height * 0.88) },
          ]}
        >
          <ScrollView
            style={styles.orderScroll}
            contentContainerStyle={styles.orderScrollContent}
            showsVerticalScrollIndicator={false}
            bounces={false}
          >
            <View style={[styles.dialogIconCircle, { backgroundColor: '#DCFCE7' }]}>
              <Ionicons name="checkmark-circle" size={32} color="#16A34A" />
            </View>
            <Text style={styles.dialogTitle}>Order Confirmed!</Text>
            <Text style={styles.dialogMessage}>
              Thank you for shopping with TipsyCart. Your order has been placed successfully.
            </Text>

            <View style={styles.orderMetaBox}>
              <View style={styles.orderMetaRow}>
                <Text style={styles.orderMetaLabel}>Order ID</Text>
                <Text style={styles.orderMetaValue}>#{orderIdText}</Text>
              </View>
              {stepLabelText ? (
                <View style={styles.orderMetaRow}>
                  <Text style={styles.orderMetaLabel}>Current Stage</Text>
                  <Text style={styles.orderMetaStatus}>{stepLabelText}</Text>
                </View>
              ) : null}
              {etaTimeText ? (
                <View style={styles.orderMetaRow}>
                  <Text style={styles.orderMetaLabel}>Estimated Delivery</Text>
                  <Text style={styles.orderMetaValue}>{etaTimeText}</Text>
                </View>
              ) : null}
              {etaSubText ? (
                <Text style={styles.orderMetaSubNote}>{etaSubText}</Text>
              ) : null}
              {itemTotalText ? (
                <View style={styles.orderMetaRow}>
                  <Text style={styles.orderMetaLabel}>Item Total</Text>
                  <Text style={styles.orderMetaValue}>{itemTotalText}</Text>
                </View>
              ) : null}
              {tipText ? (
                <View style={styles.orderMetaRow}>
                  <Text style={styles.orderMetaLabel}>Rider Tip</Text>
                  <Text style={styles.orderMetaValue}>{tipText}</Text>
                </View>
              ) : null}
              <View style={styles.orderMetaRow}>
                <Text style={styles.orderMetaLabel}>Total Payable</Text>
                <Text style={styles.orderMetaValue}>{amountText}</Text>
              </View>
              <View style={styles.orderMetaRow}>
                <Text style={styles.orderMetaLabel}>Payment Mode</Text>
                <Text style={styles.orderMetaStatus}>{paymentStatusText}</Text>
              </View>
              {addressText ? (
                <Text style={styles.orderMetaExtra}>📍 {addressText}</Text>
              ) : null}
              {discountLineText ? (
                <Text style={styles.orderMetaExtra}>{discountLineText}</Text>
              ) : null}
              {noteLineText ? (
                <Text style={styles.orderMetaExtra}>{noteLineText}</Text>
              ) : null}
            </View>

            <View style={styles.dialogBtnCol}>
              <Pressable style={styles.orderPrimaryBtn} onPress={onViewOrder}>
                <Text style={styles.dialogBtnText}>View Order</Text>
              </Pressable>
              <Pressable
                style={styles.orderSecondaryBtn}
                onPress={onContinueShopping}
              >
                <Text style={styles.orderSecondaryBtnText}>Continue Shopping</Text>
              </Pressable>
            </View>
          </ScrollView>
        </View>
      </View>
    </Modal>
  );
}

const styles = StyleSheet.create({
  toastHost: {
    position: 'absolute',
    left: 14,
    right: 14,
    zIndex: 2000,
    alignItems: 'center',
  },
  toastCard: {
    flexDirection: 'row',
    alignItems: 'center',
    gap: 10,
    backgroundColor: '#0F2544',
    borderWidth: 1.5,
    borderColor: '#F97316',
    borderRadius: 14,
    paddingHorizontal: 14,
    paddingVertical: 10,
    maxWidth: 420,
    width: '100%',
    shadowColor: '#000000',
    shadowOpacity: 0.22,
    shadowRadius: 10,
    shadowOffset: { width: 0, height: 4 },
    elevation: 8,
  },
  toastCardError: {
    backgroundColor: '#7F1D1D',
    borderColor: '#FCA5A5',
  },
  toastTextCol: {
    flex: 1,
    minWidth: 0,
  },
  toastTitle: {
    color: '#FFFFFF',
    fontSize: 13,
    fontWeight: '800',
  },
  toastMessage: {
    color: '#E2E8F0',
    fontSize: 11.5,
    fontWeight: '600',
    marginTop: 1,
  },
  toastActionBtn: {
    backgroundColor: '#F97316',
    borderRadius: 999,
    paddingHorizontal: 11,
    paddingVertical: 6,
    marginLeft: 4,
  },
  toastActionText: {
    color: '#FFFFFF',
    fontSize: 11.5,
    fontWeight: '800',
  },
  backdrop: {
    flex: 1,
    backgroundColor: 'rgba(15, 23, 42, 0.56)',
    alignItems: 'center',
    justifyContent: 'center',
    paddingHorizontal: 20,
  },
  dialogCard: {
    width: '100%',
    maxWidth: 380,
    backgroundColor: '#FFFFFF',
    borderRadius: 20,
    padding: 20,
    alignItems: 'center',
    borderWidth: 1,
    borderColor: '#E2E8F0',
    shadowColor: '#0F2544',
    shadowOpacity: 0.2,
    shadowRadius: 14,
    shadowOffset: { width: 0, height: 6 },
    elevation: 10,
  },
  dialogIconCircle: {
    width: 52,
    height: 52,
    borderRadius: 26,
    alignItems: 'center',
    justifyContent: 'center',
    marginBottom: 12,
  },
  dialogTitle: {
    fontSize: 17.5,
    fontWeight: '900',
    color: '#0F2544',
    textAlign: 'center',
  },
  dialogMessage: {
    fontSize: 13.5,
    lineHeight: 19,
    color: '#475569',
    textAlign: 'center',
    marginTop: 6,
    fontWeight: '500',
  },
  dialogBtnRow: {
    flexDirection: 'row',
    gap: 10,
    marginTop: 18,
    width: '100%',
  },
  dialogBtn: {
    flex: 1,
    borderRadius: 12,
    paddingVertical: 11,
    paddingHorizontal: 12,
    alignItems: 'center',
    justifyContent: 'center',
  },
  dialogBtnPrimary: {
    backgroundColor: '#F97316',
  },
  dialogBtnDestructive: {
    backgroundColor: '#DC2626',
  },
  dialogBtnCancel: {
    backgroundColor: '#F1F5F9',
    borderWidth: 1,
    borderColor: '#CBD5E1',
  },
  dialogBtnText: {
    color: '#FFFFFF',
    fontSize: 13.5,
    fontWeight: '800',
  },
  dialogBtnCancelText: {
    color: '#0F2544',
  },
  orderMetaBox: {
    width: '100%',
    backgroundColor: '#F8FAFC',
    borderRadius: 14,
    borderWidth: 1,
    borderColor: '#E2E8F0',
    padding: 12,
    marginTop: 14,
    gap: 6,
  },
  orderMetaRow: {
    flexDirection: 'row',
    justifyContent: 'space-between',
    alignItems: 'center',
    gap: 10,
  },
  orderMetaLabel: {
    fontSize: 12.5,
    color: '#64748B',
    fontWeight: '700',
  },
  orderMetaValue: {
    fontSize: 13.5,
    color: '#0F2544',
    fontWeight: '900',
    flexShrink: 1,
    textAlign: 'right',
  },
  orderMetaStatus: {
    fontSize: 12.5,
    color: '#EA580C',
    fontWeight: '800',
    flexShrink: 1,
    textAlign: 'right',
  },
  orderMetaSubNote: {
    fontSize: 11.5,
    color: '#475569',
    fontWeight: '600',
    marginTop: -2,
    textAlign: 'right',
  },
  orderMetaExtra: {
    fontSize: 11.5,
    color: '#0F766E',
    fontWeight: '700',
    marginTop: 2,
  },
  dialogBtnCol: {
    width: '100%',
    gap: 8,
    marginTop: 16,
  },
  orderPrimaryBtn: {
    backgroundColor: '#0F2544',
    borderRadius: 12,
    paddingVertical: 12,
    alignItems: 'center',
  },
  orderSecondaryBtn: {
    backgroundColor: '#FFF7ED',
    borderWidth: 1,
    borderColor: '#FDBA74',
    borderRadius: 12,
    paddingVertical: 11,
    alignItems: 'center',
  },
  orderSecondaryBtnText: {
    color: '#EA580C',
    fontSize: 13.5,
    fontWeight: '800',
  },
  orderScroll: {
    width: '100%',
  },
  orderScrollContent: {
    alignItems: 'center',
  },
});

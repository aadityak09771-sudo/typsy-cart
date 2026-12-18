import React from 'react';
import {
  Pressable,
  SafeAreaView,
  ScrollView,
  StatusBar,
  StyleSheet,
  Text,
  View,
} from 'react-native';
import { useRouter } from 'expo-router';

import { useStore } from '@/context/store-context';

type InfoPageLayoutProps = {
  headerTitle: string;
  eyebrow: string;
  heroTitle: string;
  heroSubtitle: string;
  children: React.ReactNode;
};

/**
 * Shared TipsyCart wrapper for editorial, help, FAQ, contact, and policy screens.
 */
export function InfoPageLayout({
  headerTitle,
  eyebrow,
  heroTitle,
  heroSubtitle,
  children,
}: InfoPageLayoutProps) {
  const router = useRouter();
  const { cartCount, openCart } = useStore();

  return (
    <SafeAreaView style={styles.safeArea}>
      <StatusBar barStyle="dark-content" />

      <View style={styles.header}>
        <Pressable onPress={() => router.back()} hitSlop={8}>
          <Text style={styles.backText}>‹ Back</Text>
        </Pressable>

        <Text style={styles.headerTitle} numberOfLines={1}>
          {headerTitle}
        </Text>

        <Pressable style={styles.cartPill} onPress={openCart} hitSlop={8}>
          <Text style={styles.cartPillText}>
            🛒 {cartCount > 0 ? `(${cartCount})` : ''}
          </Text>
        </Pressable>
      </View>

      <ScrollView
        contentContainerStyle={styles.scrollContent}
        showsVerticalScrollIndicator={false}
      >
        <View style={styles.heroCard}>
          <Text style={styles.eyebrow}>{eyebrow}</Text>
          <Text style={styles.heroTitle}>{heroTitle}</Text>
          <Text style={styles.heroSubtitle}>{heroSubtitle}</Text>
        </View>

        {children}
      </ScrollView>
    </SafeAreaView>
  );
}

export function InfoSectionCard({
  title,
  children,
}: {
  title: string;
  children: React.ReactNode;
}) {
  return (
    <View style={styles.card}>
      <Text style={styles.cardTitle}>{title}</Text>
      {children}
    </View>
  );
}

export function InfoParagraph({ children }: { children: React.ReactNode }) {
  return <Text style={styles.bodyText}>{children}</Text>;
}

export function InfoBullet({
  lead,
  text,
}: {
  lead?: string;
  text: string;
}) {
  return (
    <View style={styles.bulletRow}>
      <Text style={styles.bulletDot}>•</Text>
      <Text style={styles.bulletText}>
        {lead ? <Text style={styles.bulletLead}>{lead}: </Text> : null}
        {text}
      </Text>
    </View>
  );
}

const styles = StyleSheet.create({
  safeArea: {
    flex: 1,
    backgroundColor: '#FFF8FA',
  },
  header: {
    flexDirection: 'row',
    alignItems: 'center',
    justifyContent: 'space-between',
    paddingHorizontal: 16,
    paddingVertical: 14,
    backgroundColor: '#FFFFFF',
    borderBottomWidth: 1,
    borderBottomColor: '#F3DFE9',
    gap: 10,
  },
  backText: {
    color: '#D63384',
    fontSize: 16,
    fontWeight: '800',
  },
  headerTitle: {
    flex: 1,
    textAlign: 'center',
    fontSize: 18,
    fontWeight: '900',
    color: '#2B1F30',
  },
  cartPill: {
    backgroundColor: '#FDF2F8',
    borderWidth: 1,
    borderColor: '#FBCFE8',
    borderRadius: 999,
    paddingHorizontal: 10,
    paddingVertical: 5,
  },
  cartPillText: {
    color: '#A51655',
    fontSize: 12.5,
    fontWeight: '800',
  },
  scrollContent: {
    padding: 16,
    paddingBottom: 40,
    gap: 14,
  },
  heroCard: {
    backgroundColor: '#FFF0F6',
    borderWidth: 1,
    borderColor: '#FBCFE8',
    borderRadius: 20,
    padding: 20,
    alignItems: 'center',
  },
  eyebrow: {
    backgroundColor: '#FFFFFF',
    color: '#9D174D',
    fontSize: 11,
    fontWeight: '800',
    letterSpacing: 1.5,
    textTransform: 'uppercase',
    paddingHorizontal: 12,
    paddingVertical: 4,
    borderRadius: 999,
    overflow: 'hidden',
    marginBottom: 10,
  },
  heroTitle: {
    fontSize: 23,
    fontWeight: '900',
    color: '#2B1F30',
    textAlign: 'center',
    marginBottom: 8,
  },
  heroSubtitle: {
    fontSize: 13.5,
    lineHeight: 20,
    color: '#5B4655',
    textAlign: 'center',
  },
  card: {
    backgroundColor: '#FFFFFF',
    borderWidth: 1,
    borderColor: '#FCE7F3',
    borderRadius: 16,
    padding: 16,
    gap: 8,
  },
  cardTitle: {
    fontSize: 16.5,
    fontWeight: '800',
    color: '#1E293B',
    marginBottom: 2,
  },
  bodyText: {
    fontSize: 13.8,
    lineHeight: 21,
    color: '#475569',
  },
  bulletRow: {
    flexDirection: 'row',
    alignItems: 'flex-start',
    gap: 8,
  },
  bulletDot: {
    fontSize: 15,
    lineHeight: 21,
    color: '#BE185D',
    fontWeight: '900',
  },
  bulletText: {
    flex: 1,
    fontSize: 13.6,
    lineHeight: 20,
    color: '#475569',
  },
  bulletLead: {
    fontWeight: '800',
    color: '#1E293B',
  },
});

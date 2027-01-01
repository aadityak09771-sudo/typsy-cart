import React from 'react';
import {
  Linking,
  Pressable,
  ScrollView,
  StatusBar,
  StyleSheet,
  Text,
  View,
} from 'react-native';
import { SafeAreaView } from 'react-native-safe-area-context';
import { useRouter } from 'expo-router';

import { useStore } from '@/context/store-context';
import { useResponsiveLayout } from '@/hooks/use-responsive-layout';

type InfoPageLayoutProps = {
  headerTitle: string;
  eyebrow: string;
  heroTitle: string;
  heroSubtitle: string;
  webUrl?: string;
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
  webUrl,
  children,
}: InfoPageLayoutProps) {
  const router = useRouter();
  const layout = useResponsiveLayout();
  const { cartCount, openCart } = useStore();

  return (
    <SafeAreaView style={styles.safeArea} edges={['top', 'bottom', 'left', 'right']}>
      <StatusBar barStyle="dark-content" />

      <View style={styles.header}>
        <View style={[styles.headerInner, { maxWidth: layout.readingMaxWidth }]}>
          <Pressable onPress={() => router.back()} hitSlop={8}>
            <Text style={styles.backText}>‹ Back</Text>
          </Pressable>

          <Text style={styles.headerTitle} numberOfLines={1}>
            {headerTitle}
          </Text>

          <Pressable style={styles.cartPill} onPress={openCart} hitSlop={8}>
            <Text style={styles.cartPillText} maxFontSizeMultiplier={1.25}>
              🛒 {cartCount > 0 ? `(${cartCount})` : ''}
            </Text>
          </Pressable>
        </View>
      </View>

      <ScrollView
        contentContainerStyle={[
          styles.scrollContent,
          {
            padding: layout.horizontalPadding,
            maxWidth: layout.readingMaxWidth,
            width: '100%',
            alignSelf: 'center',
          },
        ]}
        showsVerticalScrollIndicator={false}
      >
        <View style={styles.heroCard}>
          <Text style={styles.eyebrow}>{eyebrow}</Text>
          <Text style={styles.heroTitle}>{heroTitle}</Text>
          <Text style={styles.heroSubtitle}>{heroSubtitle}</Text>
          {webUrl ? (
            <Pressable
              style={styles.webLinkPill}
              onPress={() => void Linking.openURL(webUrl)}
            >
              <Text style={styles.webLinkPillText}>View on Website ↗</Text>
            </Pressable>
          ) : null}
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
    backgroundColor: '#F8FAFC',
  },
  header: {
    paddingHorizontal: 16,
    paddingVertical: 14,
    backgroundColor: '#FFFFFF',
    borderBottomWidth: 1,
    borderBottomColor: '#E2E8F0',
    alignItems: 'center',
  },
  headerInner: {
    width: '100%',
    flexDirection: 'row',
    alignItems: 'center',
    justifyContent: 'space-between',
    gap: 10,
  },
  backText: {
    color: '#F97316',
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
    backgroundColor: '#FFF7ED',
    borderWidth: 1,
    borderColor: '#FED7AA',
    borderRadius: 999,
    paddingHorizontal: 10,
    paddingVertical: 5,
  },
  cartPillText: {
    color: '#0F2544',
    fontSize: 12.5,
    fontWeight: '800',
  },
  scrollContent: {
    padding: 16,
    paddingBottom: 40,
    gap: 14,
  },
  heroCard: {
    backgroundColor: '#FFF7ED',
    borderWidth: 1,
    borderColor: '#FED7AA',
    borderRadius: 20,
    padding: 20,
    alignItems: 'center',
  },
  eyebrow: {
    backgroundColor: '#FFFFFF',
    color: '#0F2544',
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
    color: '#475569',
    textAlign: 'center',
  },
  card: {
    backgroundColor: '#FFFFFF',
    borderWidth: 1,
    borderColor: '#FFF7ED',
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
    color: '#0F2544',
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
  webLinkPill: {
    marginTop: 12,
    paddingHorizontal: 14,
    paddingVertical: 7,
    borderRadius: 999,
    backgroundColor: '#FFFFFF',
    borderWidth: 1,
    borderColor: '#0F2544',
  },
  webLinkPillText: {
    color: '#0F2544',
    fontSize: 12,
    fontWeight: '800',
  },
});

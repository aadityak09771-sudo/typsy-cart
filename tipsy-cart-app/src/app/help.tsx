import React from 'react';
import { Linking, Pressable, StyleSheet, Text, View } from 'react-native';
import { useRouter } from 'expo-router';

import { InfoPageLayout, InfoSectionCard } from '@/components/info-page-layout';
import { useStore } from '@/context/store-context';

export default function HelpCenterScreen() {
  const router = useRouter();
  const { homepage } = useStore();
  const supportEmail =
    homepage?.store_setting?.contact_email || 'support@tipsycart.in';
  const primaryPhone = '+91 91518 55005';
  const secondaryPhone = '+91 91518 55112';
  const operatingHours = homepage?.store_setting?.operating_hours || '';

  const tiles = [
    {
      emoji: '🔍',
      title: 'Track Any Order by ID',
      desc: 'Enter your Order ID to inspect delivery progress and ETA.',
      onPress: () => router.push('/track-order'),
    },
    {
      emoji: '📦',
      title: 'My Orders & Live Tracking',
      desc: 'Check real-time order progress, driver status, and cancel eligible orders.',
      onPress: () => router.push('/orders'),
    },
    {
      emoji: '↩️',
      title: 'Returns & Refunds',
      desc: 'Review return, replacement, and refund rules for Kanpur orders.',
      onPress: () => router.push('/returns'),
    },
    {
      emoji: '🚚',
      title: 'Shipping & Delivery',
      desc: 'Learn how TipsyCart handles packaging and hyperlocal deliveries.',
      onPress: () => router.push('/shipping'),
    },
    {
      emoji: '❓',
      title: 'Frequently Asked Questions',
      desc: 'Quick answers on checkout, coupons, UPI payments, and addresses.',
      onPress: () => router.push('/faqs'),
    },
    {
      emoji: '✉️',
      title: 'Contact Support',
      desc: 'Send a direct support enquiry for product, order, or delivery help.',
      onPress: () => router.push('/contact'),
    },
    {
      emoji: '🔒',
      title: 'Privacy Policy',
      desc: 'How we protect your personal information, OTPs, and payments.',
      onPress: () => router.push('/privacy'),
    },
    {
      emoji: '📜',
      title: 'Terms & Conditions',
      desc: 'Platform terms governing orders, pricing, and delivery.',
      onPress: () => router.push('/terms'),
    },
  ];

  return (
    <InfoPageLayout
      headerTitle="Help Center"
      eyebrow="HELP & SUPPORT"
      heroTitle="How can we help you today?"
      heroSubtitle="Get answers, track deliveries, review policies, and contact our Kanpur support team."
    >
      {tiles.map((tile) => (
        <Pressable
          key={tile.title}
          style={styles.helpCard}
          onPress={tile.onPress}
        >
          <View style={styles.iconBox}>
            <Text style={styles.iconText}>{tile.emoji}</Text>
          </View>
          <View style={styles.tileTextWrap}>
            <Text style={styles.tileTitle}>{tile.title}</Text>
            <Text style={styles.tileDesc}>{tile.desc}</Text>
          </View>
          <Text style={styles.arrow}>›</Text>
        </Pressable>
      ))}

      <InfoSectionCard title="Direct Support">
        <Pressable
          style={styles.contactRow}
          onPress={() => void Linking.openURL(`mailto:${supportEmail}`)}
        >
          <Text style={styles.contactLabel}>Email:</Text>
          <Text style={styles.contactLink}>{supportEmail}</Text>
        </Pressable>
        <Pressable
          style={styles.contactRow}
          onPress={() => void Linking.openURL('tel:+919151855005')}
        >
          <Text style={styles.contactLabel}>Phone:</Text>
          <Text style={styles.contactLink}>{primaryPhone}</Text>
        </Pressable>
        <Pressable
          style={styles.contactRow}
          onPress={() => void Linking.openURL('tel:+919151855112')}
        >
          <Text style={styles.contactLabel}>Alt Phone:</Text>
          <Text style={styles.contactLink}>{secondaryPhone}</Text>
        </Pressable>
        {operatingHours ? (
          <Text style={styles.hoursText}>Hours: {operatingHours}</Text>
        ) : null}
      </InfoSectionCard>
    </InfoPageLayout>
  );
}

const styles = StyleSheet.create({
  helpCard: {
    flexDirection: 'row',
    alignItems: 'center',
    backgroundColor: '#FFFFFF',
    borderWidth: 1,
    borderColor: '#FFF7ED',
    borderRadius: 16,
    padding: 14,
    gap: 12,
  },
  iconBox: {
    width: 44,
    height: 44,
    borderRadius: 12,
    backgroundColor: '#FFF7ED',
    borderWidth: 1,
    borderColor: '#FED7AA',
    alignItems: 'center',
    justifyContent: 'center',
  },
  iconText: {
    fontSize: 20,
  },
  tileTextWrap: {
    flex: 1,
  },
  tileTitle: {
    fontSize: 15,
    fontWeight: '800',
    color: '#2B1F30',
  },
  tileDesc: {
    fontSize: 12.5,
    color: '#64748B',
    marginTop: 2,
    lineHeight: 17,
  },
  arrow: {
    fontSize: 22,
    color: '#0F2544',
    fontWeight: '700',
  },
  contactRow: {
    flexDirection: 'row',
    alignItems: 'center',
    gap: 8,
  },
  contactLabel: {
    fontSize: 13.5,
    fontWeight: '700',
    color: '#374151',
  },
  contactLink: {
    fontSize: 13.5,
    fontWeight: '800',
    color: '#0F2544',
  },
  hoursText: {
    fontSize: 13,
    color: '#6B7280',
    marginTop: 2,
  },
});

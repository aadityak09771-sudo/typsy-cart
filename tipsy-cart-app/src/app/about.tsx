import React from 'react';
import { Linking, Pressable, StyleSheet, Text, View } from 'react-native';
import { useRouter } from 'expo-router';

import {
  InfoPageLayout,
  InfoParagraph,
  InfoSectionCard,
} from '@/components/info-page-layout';
import { useStore } from '@/context/store-context';

export default function AboutScreen() {
  const router = useRouter();
  const { homepage, categories, products } = useStore();
  const supportEmail =
    homepage?.store_setting?.contact_email || 'support@tipsycart.in';

  return (
    <InfoPageLayout
      headerTitle="About TipsyCart"
      eyebrow="ABOUT US"
      heroTitle="Online Shopping in Kanpur, Uttar Pradesh."
      heroSubtitle="TipsyCart is a Kanpur-based online e-commerce platform where customers can explore and order everyday products across multiple categories directly through our website and Android app."
    >
      <InfoSectionCard title="What is TipsyCart?">
        <InfoParagraph>
          TipsyCart serves customers across Kanpur, Uttar Pradesh, India. Browse{' '}
          {categories.length > 0 ? `${categories.length} active categories` : 'curated essentials'}
          {products.length > 0 ? ` (${products.length} products available)` : ''}, add items to your cart,
          and complete checkout seamlessly.
        </InfoParagraph>

        {categories.length > 0 ? (
          <View style={styles.chipWrap}>
            {categories.slice(0, 12).map((cat) => (
              <Pressable
                key={cat.id}
                style={styles.categoryChip}
                onPress={() =>
                  router.push({
                    pathname: '/(tabs)',
                    params: { categorySlug: cat.slug },
                  })
                }
              >
                <Text style={styles.categoryChipText}>{cat.name}</Text>
              </Pressable>
            ))}
          </View>
        ) : null}

        <Pressable
          style={styles.ctaButton}
          onPress={() => router.replace('/(tabs)')}
        >
          <Text style={styles.ctaButtonText}>Explore Products →</Text>
        </Pressable>
      </InfoSectionCard>

      <InfoSectionCard title="How Customers Use TipsyCart">
        <InfoParagraph>
          Browse products by category or search, choose available variants or options, pin your Kanpur delivery coordinates, and pay via Cash on Delivery or Razorpay UPI.
        </InfoParagraph>
      </InfoSectionCard>

      <InfoSectionCard title="Our Values">
        <View style={styles.valuesRow}>
          <View style={styles.valueCard}>
            <Text style={styles.valueEmoji}>💖</Text>
            <Text style={styles.valueTitle}>Care</Text>
            <Text style={styles.valueDesc}>Respectful service for everyday needs.</Text>
          </View>
          <View style={styles.valueCard}>
            <Text style={styles.valueEmoji}>🔒</Text>
            <Text style={styles.valueTitle}>Privacy</Text>
            <Text style={styles.valueDesc}>A customer experience that respects personal choices.</Text>
          </View>
          <View style={styles.valueCard}>
            <Text style={styles.valueEmoji}>🤝</Text>
            <Text style={styles.valueTitle}>Empowerment</Text>
            <Text style={styles.valueDesc}>Working towards more opportunities for women.</Text>
          </View>
        </View>
      </InfoSectionCard>

      <InfoSectionCard title="Customer Support">
        <InfoParagraph>
          Need assistance? Reach out via our Contact Support screen or email us directly at{' '}
          <Text
            style={styles.linkText}
            onPress={() => void Linking.openURL(`mailto:${supportEmail}`)}
          >
            {supportEmail}
          </Text>
          .
        </InfoParagraph>
        <Pressable
          style={styles.secondaryBtn}
          onPress={() => router.push('/contact')}
        >
          <Text style={styles.secondaryBtnText}>Open Contact Support</Text>
        </Pressable>
      </InfoSectionCard>
    </InfoPageLayout>
  );
}

const styles = StyleSheet.create({
  chipWrap: {
    flexDirection: 'row',
    flexWrap: 'wrap',
    gap: 8,
    marginTop: 6,
  },
  categoryChip: {
    backgroundColor: '#FFF7ED',
    borderWidth: 1,
    borderColor: '#FED7AA',
    borderRadius: 999,
    paddingHorizontal: 12,
    paddingVertical: 6,
  },
  categoryChipText: {
    color: '#0F2544',
    fontSize: 12.5,
    fontWeight: '700',
  },
  ctaButton: {
    marginTop: 8,
    backgroundColor: '#F97316',
    borderRadius: 12,
    paddingVertical: 13,
    alignItems: 'center',
  },
  ctaButtonText: {
    color: '#FFFFFF',
    fontSize: 14.5,
    fontWeight: '800',
  },
  valuesRow: {
    gap: 10,
  },
  valueCard: {
    backgroundColor: '#F8FAFC',
    borderWidth: 1,
    borderColor: '#FFF7ED',
    borderRadius: 12,
    padding: 12,
  },
  valueEmoji: {
    fontSize: 20,
    marginBottom: 4,
  },
  valueTitle: {
    fontSize: 14.5,
    fontWeight: '800',
    color: '#2B1F30',
  },
  valueDesc: {
    fontSize: 13,
    color: '#475569',
    marginTop: 2,
  },
  linkText: {
    color: '#0F2544',
    fontWeight: '700',
    textDecorationLine: 'underline',
  },
  secondaryBtn: {
    marginTop: 6,
    backgroundColor: '#FFF7ED',
    borderWidth: 1,
    borderColor: '#FED7AA',
    borderRadius: 12,
    paddingVertical: 11,
    alignItems: 'center',
  },
  secondaryBtnText: {
    color: '#0F2544',
    fontSize: 13.5,
    fontWeight: '800',
  },
});

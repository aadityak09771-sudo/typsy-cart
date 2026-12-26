import React from 'react';
import { Linking, Pressable, StyleSheet, Text } from 'react-native';
import { useRouter } from 'expo-router';

import {
  InfoBullet,
  InfoPageLayout,
  InfoParagraph,
  InfoSectionCard,
} from '@/components/info-page-layout';
import { useStore } from '@/context/store-context';

export default function ShippingScreen() {
  const router = useRouter();
  const { homepage } = useStore();
  const supportEmail =
    homepage?.store_setting?.contact_email || 'support@tipsycart.in';

  return (
    <InfoPageLayout
      headerTitle="Shipping & Delivery"
      eyebrow="KANPUR SERVICE AREA"
      heroTitle="Shipping & Delivery Policy"
      heroSubtitle="Learn how TipsyCart handles online orders and deliveries in Kanpur, Uttar Pradesh."
      webUrl="https://tipsycart.in/shipping-delivery-policy/"
    >
      <InfoSectionCard title="📍 1. Service Area & Order Processing">
        <InfoBullet text="TipsyCart currently fulfills online orders for customers within our Kanpur delivery zone." />
        <InfoBullet text="Applicable delivery fees and location eligibility are verified during checkout prior to order confirmation." />
        <InfoBullet text="Please review your delivery address and map pin carefully at checkout so our delivery partner can reach you smoothly." />
      </InfoSectionCard>

      <InfoSectionCard title="📦 2. Order Packaging & Verification">
        <InfoBullet text="Orders are packed securely prior to dispatch and handed over at your delivery address in Kanpur." />
        <InfoParagraph>
          Please inspect your order upon arrival and reach out to{' '}
          <Text
            style={styles.linkText}
            onPress={() => void Linking.openURL(`mailto:${supportEmail}`)}
          >
            {supportEmail}
          </Text>{' '}
          if an item is damaged or missing.
        </InfoParagraph>
      </InfoSectionCard>

      <InfoSectionCard title="🛵 3. Order Tracking">
        <InfoParagraph>
          You can track any order by Order ID or follow live partner GPS from My Orders in the app.
        </InfoParagraph>
        <Pressable
          style={styles.trackBtn}
          onPress={() => router.push('/track-order')}
        >
          <Text style={styles.trackBtnText}>Track Order by ID →</Text>
        </Pressable>
        <Pressable
          style={styles.trackBtn}
          onPress={() => router.push('/orders')}
        >
          <Text style={styles.trackBtnText}>View My Orders →</Text>
        </Pressable>
      </InfoSectionCard>
    </InfoPageLayout>
  );
}

const styles = StyleSheet.create({
  linkText: {
    color: '#0F2544',
    fontWeight: '700',
    textDecorationLine: 'underline',
  },
  trackBtn: {
    marginTop: 6,
    backgroundColor: '#FFF7ED',
    borderWidth: 1,
    borderColor: '#FED7AA',
    borderRadius: 10,
    paddingVertical: 10,
    alignItems: 'center',
  },
  trackBtnText: {
    color: '#0F2544',
    fontSize: 13.5,
    fontWeight: '800',
  },
});

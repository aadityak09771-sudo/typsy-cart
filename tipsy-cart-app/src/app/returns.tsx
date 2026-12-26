import React from 'react';
import { Linking, Pressable, StyleSheet, Text, View } from 'react-native';
import { useRouter } from 'expo-router';

import {
  InfoBullet,
  InfoPageLayout,
  InfoParagraph,
  InfoSectionCard,
} from '@/components/info-page-layout';
import { useStore } from '@/context/store-context';

export default function ReturnsScreen() {
  const router = useRouter();
  const { homepage } = useStore();
  const supportEmail =
    homepage?.store_setting?.contact_email || 'support@tipsycart.in';

  return (
    <InfoPageLayout
      headerTitle="Returns & Refunds"
      eyebrow="CUSTOMER PROTECTION"
      heroTitle="Returns & Refunds Policy"
      heroSubtitle="Simple, honest doorstep return and replacement terms for Kanpur shoppers."
      webUrl="https://tipsycart.in/return-refund-policy/"
    >
      <InfoSectionCard title="📦 Returns & Replacements">
        <InfoParagraph>
          If an item you receive from TipsyCart in Kanpur arrives damaged, defective, or incorrect, please contact our customer support team with your Order ID so we can review and assist with a replacement or refund.
        </InfoParagraph>
        <InfoBullet
          lead="Damaged or Expired Products"
          text="Contact us promptly after delivery with order details and photos of the issue."
        />
        <InfoBullet
          lead="Incorrect or Missing Items"
          text="Share your Order ID with our team so we can verify and resolve the discrepancy."
        />
      </InfoSectionCard>

      <View style={styles.highlightBox}>
        <Text style={styles.highlightText}>
          💡 Support Email: Please contact{' '}
          <Text
            style={styles.linkText}
            onPress={() => void Linking.openURL(`mailto:${supportEmail}`)}
          >
            {supportEmail}
          </Text>{' '}
          with your Order ID for return or refund queries.
        </Text>
      </View>

      <InfoSectionCard title="🌸 Personal Care & Hygiene Products">
        <InfoParagraph>
          Due to health, sanitation, and safety regulations, intimate hygiene items and opened personal care or cosmetic products are not eligible for return once unsealed, unless the product arrived damaged or defective.
        </InfoParagraph>
      </InfoSectionCard>

      <InfoSectionCard title="💳 Refunds">
        <InfoParagraph>
          Approved refunds are processed according to the payment method used at checkout (online payment via Razorpay or Cash on Delivery adjustment).
        </InfoParagraph>
      </InfoSectionCard>

      <InfoSectionCard title="❓ Need Help With a Return?">
        <InfoParagraph>
          Submit a support enquiry with your Order ID or email {supportEmail} directly.
        </InfoParagraph>
        <Pressable
          style={styles.contactBtn}
          onPress={() => router.push('/contact')}
        >
          <Text style={styles.contactBtnText}>Contact Support Team →</Text>
        </Pressable>
      </InfoSectionCard>
    </InfoPageLayout>
  );
}

const styles = StyleSheet.create({
  highlightBox: {
    backgroundColor: '#FFF7ED',
    borderLeftWidth: 4,
    borderLeftColor: '#0F2544',
    borderRadius: 12,
    padding: 14,
  },
  highlightText: {
    color: '#0F2544',
    fontSize: 13.5,
    fontWeight: '700',
    lineHeight: 20,
  },
  linkText: {
    color: '#0F2544',
    fontWeight: '800',
    textDecorationLine: 'underline',
  },
  contactBtn: {
    marginTop: 6,
    backgroundColor: '#F97316',
    borderRadius: 12,
    paddingVertical: 12,
    alignItems: 'center',
  },
  contactBtnText: {
    color: '#FFFFFF',
    fontSize: 14,
    fontWeight: '800',
  },
});

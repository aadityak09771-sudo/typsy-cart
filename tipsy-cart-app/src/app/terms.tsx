import React from 'react';
import { Pressable, StyleSheet, Text } from 'react-native';
import { useRouter } from 'expo-router';

import {
  InfoBullet,
  InfoPageLayout,
  InfoParagraph,
  InfoSectionCard,
} from '@/components/info-page-layout';

export default function TermsScreen() {
  const router = useRouter();

  return (
    <InfoPageLayout
      headerTitle="Terms & Conditions"
      eyebrow="CUSTOMER AGREEMENT"
      heroTitle="Terms & Conditions"
      heroSubtitle="Please review our terms of service governing purchases, deliveries, and accounts on TipsyCart."
      webUrl="https://tipsycart.in/terms-and-conditions/"
    >
      <InfoSectionCard title="📜 1. Platform Use & Eligibility">
        <InfoParagraph>
          By accessing TipsyCart or placing an order, you agree to comply with these terms. You must provide accurate delivery information to ensure timely fulfillment.
        </InfoParagraph>
      </InfoSectionCard>

      <InfoSectionCard title="🛍️ 2. Orders & Pricing">
        <InfoBullet text="All prices are in Indian Rupees (INR) and inclusive of applicable taxes." />
        <InfoBullet text="We make every effort to display accurate product images, prices, and stock quantities." />
        <InfoBullet text="In the event of an out-of-stock item, our customer support will contact you immediately for substitution or full refund." />
      </InfoSectionCard>

      <InfoSectionCard title="🛵 3. Delivery in Kanpur">
        <InfoBullet text="TipsyCart currently fulfills online orders for customers in Kanpur, Uttar Pradesh." />
        <InfoBullet text="Customers should inspect products upon arrival. Any damaged, defective, or incorrect items can be reported under our Returns & Refunds Policy." />
        <Pressable
          style={styles.linkBtn}
          onPress={() => router.push('/returns')}
        >
          <Text style={styles.linkBtnText}>View Returns & Refunds Policy →</Text>
        </Pressable>
      </InfoSectionCard>

      <InfoSectionCard title="⚖️ 4. Governing Law">
        <InfoParagraph>
          These terms shall be governed by and construed in accordance with the laws of India. Any disputes are subject to the jurisdiction of courts in Kanpur, Uttar Pradesh.
        </InfoParagraph>
      </InfoSectionCard>
    </InfoPageLayout>
  );
}

const styles = StyleSheet.create({
  linkBtn: {
    marginTop: 6,
    backgroundColor: '#FFF7ED',
    borderWidth: 1,
    borderColor: '#FED7AA',
    borderRadius: 10,
    paddingVertical: 10,
    paddingHorizontal: 14,
    alignItems: 'center',
  },
  linkBtnText: {
    color: '#0F2544',
    fontSize: 13.5,
    fontWeight: '800',
  },
});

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

export default function PrivacyScreen() {
  const router = useRouter();
  const { homepage } = useStore();
  const supportEmail =
    homepage?.store_setting?.contact_email || 'support@tipsycart.in';

  return (
    <InfoPageLayout
      headerTitle="Privacy Policy"
      eyebrow="DATA PROTECTION & SECURITY"
      heroTitle="TipsyCart Privacy Policy"
      heroSubtitle="Your privacy and trust are our top priorities. Here is how we safeguard your personal information."
      webUrl="https://tipsycart.in/privacy-policy/"
    >
      <InfoSectionCard title="🔒 1. Information We Collect">
        <InfoParagraph>
          When you use TipsyCart to shop, we collect the necessary information required to fulfill your orders safely:
        </InfoParagraph>
        <InfoBullet
          lead="Contact Information"
          text="Your name, email address, phone number, and delivery address."
        />
        <InfoBullet
          lead="Order History"
          text="Products purchased, order amounts, and delivery timestamps."
        />
        <InfoBullet
          lead="Authentication"
          text="Secure 6-digit one-time password (OTP) verification records. We never store passwords in plaintext."
        />
      </InfoSectionCard>

      <InfoSectionCard title="🛡️ 2. How We Use Your Information">
        <InfoBullet text="To dispatch and deliver your everyday essentials quickly in Kanpur." />
        <InfoBullet text="To send order status updates and OTP verification codes via official email." />
        <InfoBullet text="To improve our hyperlocal catalog and provide customer support." />
        <InfoBullet text="We do not sell, rent, or trade your personal information to third-party advertisers." />
      </InfoSectionCard>

      <InfoSectionCard title="💳 3. Payment Security">
        <InfoParagraph>
          All online payment transactions are processed securely through certified, PCI-DSS compliant payment gateways (Razorpay/UPI). TipsyCart never stores your credit card numbers, CVVs, or bank account PINs.
        </InfoParagraph>
      </InfoSectionCard>

      <InfoSectionCard title="📞 4. Contact Us Regarding Privacy">
        <InfoParagraph>
          If you have any questions about our privacy practices or wish to review your data, contact our support team at{' '}
          <Text
            style={styles.linkText}
            onPress={() => void Linking.openURL(`mailto:${supportEmail}`)}
          >
            {supportEmail}
          </Text>
          .
        </InfoParagraph>
        <Pressable
          style={styles.contactBtn}
          onPress={() => router.push('/contact')}
        >
          <Text style={styles.contactBtnText}>Contact Support Team</Text>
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
  contactBtn: {
    marginTop: 6,
    backgroundColor: '#FFF7ED',
    borderWidth: 1,
    borderColor: '#FED7AA',
    borderRadius: 10,
    paddingVertical: 10,
    alignItems: 'center',
  },
  contactBtnText: {
    color: '#0F2544',
    fontSize: 13.5,
    fontWeight: '800',
  },
});

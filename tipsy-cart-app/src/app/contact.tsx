import React, { useEffect, useState } from 'react';
import {
  ActivityIndicator,
  Alert,
  Linking,
  Pressable,
  StyleSheet,
  Text,
  TextInput,
  View,
} from 'react-native';

import {
  InfoPageLayout,
  InfoParagraph,
  InfoSectionCard,
} from '@/components/info-page-layout';
import { useStore } from '@/context/store-context';
import {
  ContactTopic,
  parseApiError,
  submitContactSupport,
} from '@/services/api';
import { getStoredUser } from '@/services/auth-storage';

const TOPICS: { value: ContactTopic; label: string }[] = [
  { value: 'product', label: 'Product enquiry' },
  { value: 'order', label: 'Order enquiry' },
  { value: 'delivery', label: 'Delivery enquiry' },
  { value: 'other', label: 'Other' },
];

export default function ContactScreen() {
  const { homepage } = useStore();
  const supportEmail =
    homepage?.store_setting?.contact_email || 'support@tipsycart.in';
  const primaryPhone = '+91 91518 55005';
  const secondaryPhone = '+91 91518 55112';

  const [name, setName] = useState('');
  const [email, setEmail] = useState('');
  const [subject, setSubject] = useState<ContactTopic>('order');
  const [message, setMessage] = useState('');
  const [submitting, setSubmitting] = useState(false);
  const [feedback, setFeedback] = useState<{ ok: boolean; text: string } | null>(null);

  useEffect(() => {
    void getStoredUser().then((u) => {
      if (u?.username) {
        setName((prev) => prev || u.username);
      }
      if (u?.email) {
        setEmail((prev) => prev || u.email);
      }
    });
  }, []);

  async function handleSubmit() {
    if (submitting) return;
    setFeedback(null);

    const trimmedName = name.trim();
    const trimmedEmail = email.trim();
    const trimmedMsg = message.trim();

    if (trimmedName.length < 2) {
      setFeedback({ ok: false, text: 'Please enter your name (at least 2 characters).' });
      return;
    }
    if (!/^[^\s@]+@[^\s@]+\.[^\s@]+$/.test(trimmedEmail)) {
      setFeedback({ ok: false, text: 'Please enter a valid email address.' });
      return;
    }
    if (trimmedMsg.length < 10) {
      setFeedback({ ok: false, text: 'Please enter a message of at least 10 characters.' });
      return;
    }

    setSubmitting(true);
    try {
      const res = await submitContactSupport({
        name: trimmedName,
        email: trimmedEmail,
        subject,
        message: trimmedMsg,
      });
      if (!res.success) {
        setFeedback({ ok: false, text: res.error || 'Could not send message.' });
        return;
      }
      setFeedback({
        ok: true,
        text: res.message || 'Thank you! Your message has been sent to TipsyCart support.',
      });
      setMessage('');
      Alert.alert(
        'Message Sent',
        res.message || 'Our customer support team will reply to your email soon.'
      );
    } catch (error) {
      const parsed = parseApiError(error, 'Could not send support message. Please try again.');
      setFeedback({ ok: false, text: parsed.message });
    } finally {
      setSubmitting(false);
    }
  }

  return (
    <InfoPageLayout
      headerTitle="Contact Us"
      eyebrow="CUSTOMER SUPPORT"
      heroTitle="Contact TipsyCart"
      heroSubtitle="Questions about products, categories, or an order in Kanpur? Message our support team below or reach out directly."
      webUrl="https://tipsycart.in/contact-us/"
    >
      <InfoSectionCard title="Get in Touch">
        <Pressable
          style={styles.infoRow}
          onPress={() => void Linking.openURL(`mailto:${supportEmail}`)}
        >
          <Text style={styles.infoIcon}>✉️</Text>
          <View style={styles.infoTextWrap}>
            <Text style={styles.infoLabel}>Customer Support Email</Text>
            <Text style={styles.infoLink}>{supportEmail}</Text>
          </View>
        </Pressable>

        <Pressable
          style={styles.infoRow}
          onPress={() => void Linking.openURL('tel:+919151855005')}
        >
          <Text style={styles.infoIcon}>📞</Text>
          <View style={styles.infoTextWrap}>
            <Text style={styles.infoLabel}>Support Phone (Primary)</Text>
            <Text style={styles.infoLink}>{primaryPhone}</Text>
          </View>
        </Pressable>

        <Pressable
          style={styles.infoRow}
          onPress={() => void Linking.openURL('tel:+919151855112')}
        >
          <Text style={styles.infoIcon}>📞</Text>
          <View style={styles.infoTextWrap}>
            <Text style={styles.infoLabel}>Support Phone (Alternate)</Text>
            <Text style={styles.infoLink}>{secondaryPhone}</Text>
          </View>
        </Pressable>

        <View style={styles.infoRow}>
          <Text style={styles.infoIcon}>📍</Text>
          <View style={styles.infoTextWrap}>
            <Text style={styles.infoLabel}>Service Area</Text>
            <InfoParagraph>
              Kanpur, Uttar Pradesh, India (online e-commerce platform; include Order ID for faster support).
            </InfoParagraph>
          </View>
        </View>
      </InfoSectionCard>

      <InfoSectionCard title="Send a Message to Support">
        <Text style={styles.fieldLabel}>Your Name *</Text>
        <TextInput
          style={styles.input}
          value={name}
          onChangeText={setName}
          placeholder="Enter your name"
          maxLength={100}
        />

        <Text style={styles.fieldLabel}>Your Email Address *</Text>
        <TextInput
          style={styles.input}
          value={email}
          onChangeText={setEmail}
          placeholder="you@example.com"
          keyboardType="email-address"
          autoCapitalize="none"
          maxLength={254}
        />

        <Text style={styles.fieldLabel}>Topic *</Text>
        <View style={styles.topicWrap}>
          {TOPICS.map((item) => {
            const active = subject === item.value;
            return (
              <Pressable
                key={item.value}
                style={[styles.topicChip, active && styles.topicChipActive]}
                onPress={() => setSubject(item.value)}
              >
                <Text
                  style={[
                    styles.topicChipText,
                    active && styles.topicChipTextActive,
                  ]}
                >
                  {item.label}
                </Text>
              </Pressable>
            );
          })}
        </View>

        <Text style={styles.fieldLabel}>Your Message *</Text>
        <TextInput
          style={[styles.input, styles.textArea]}
          value={message}
          onChangeText={setMessage}
          placeholder="Share details such as your Order ID or product name..."
          multiline
          maxLength={2000}
        />

        {feedback ? (
          <View
            style={[
              styles.feedbackBanner,
              feedback.ok ? styles.feedbackSuccess : styles.feedbackError,
            ]}
          >
            <Text
              style={[
                styles.feedbackText,
                { color: feedback.ok ? '#166534' : '#991B1B' },
              ]}
            >
              {feedback.text}
            </Text>
          </View>
        ) : null}

        <Pressable
          style={[styles.submitBtn, submitting && styles.disabledBtn]}
          disabled={submitting}
          onPress={() => void handleSubmit()}
        >
          {submitting ? (
            <ActivityIndicator size="small" color="#FFFFFF" />
          ) : (
            <Text style={styles.submitBtnText}>Send Message</Text>
          )}
        </Pressable>
      </InfoSectionCard>
    </InfoPageLayout>
  );
}

const styles = StyleSheet.create({
  infoRow: {
    flexDirection: 'row',
    alignItems: 'flex-start',
    gap: 10,
    paddingVertical: 6,
  },
  infoIcon: {
    fontSize: 20,
    marginTop: 2,
  },
  infoTextWrap: {
    flex: 1,
  },
  infoLabel: {
    fontSize: 13,
    fontWeight: '800',
    color: '#2B1F30',
    marginBottom: 2,
  },
  infoLink: {
    color: '#0F2544',
    fontSize: 14,
    fontWeight: '700',
  },
  fieldLabel: {
    fontSize: 13,
    fontWeight: '700',
    color: '#374151',
    marginTop: 6,
  },
  input: {
    backgroundColor: '#F8FAFC',
    borderWidth: 1,
    borderColor: '#E5E7EB',
    borderRadius: 11,
    paddingHorizontal: 13,
    paddingVertical: 11,
    fontSize: 14,
    color: '#111827',
  },
  textArea: {
    minHeight: 108,
    textAlignVertical: 'top',
  },
  topicWrap: {
    flexDirection: 'row',
    flexWrap: 'wrap',
    gap: 8,
  },
  topicChip: {
    backgroundColor: '#F8FAFC',
    borderWidth: 1,
    borderColor: '#E5E7EB',
    borderRadius: 999,
    paddingHorizontal: 12,
    paddingVertical: 7,
  },
  topicChipActive: {
    backgroundColor: '#F97316',
    borderColor: '#F97316',
  },
  topicChipText: {
    fontSize: 12.5,
    fontWeight: '700',
    color: '#4B5563',
  },
  topicChipTextActive: {
    color: '#FFFFFF',
  },
  feedbackBanner: {
    borderRadius: 10,
    padding: 12,
    borderWidth: 1,
  },
  feedbackSuccess: {
    backgroundColor: '#ECFDF5',
    borderColor: '#A7F3D0',
  },
  feedbackError: {
    backgroundColor: '#FEF2F2',
    borderColor: '#FECACA',
  },
  feedbackText: {
    fontSize: 13,
    fontWeight: '700',
  },
  submitBtn: {
    marginTop: 6,
    backgroundColor: '#F97316',
    borderRadius: 12,
    paddingVertical: 14,
    alignItems: 'center',
  },
  disabledBtn: {
    opacity: 0.6,
  },
  submitBtnText: {
    color: '#FFFFFF',
    fontSize: 15,
    fontWeight: '800',
  },
});

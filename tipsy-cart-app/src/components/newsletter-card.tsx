import React, { useState } from 'react';
import {
  ActivityIndicator,
  Pressable,
  StyleSheet,
  Text,
  TextInput,
  View,
} from 'react-native';

import { parseApiError, subscribeToNewsletter } from '@/services/api';

/**
 * Reusable Newsletter subscription card synced with POST /api/newsletter/subscribe/.
 */
export function NewsletterCard() {
  const [email, setEmail] = useState('');
  const [submitting, setSubmitting] = useState(false);
  const [feedback, setFeedback] = useState<{ ok: boolean; text: string } | null>(
    null
  );

  async function handleSubscribe() {
    if (submitting) return;
    const trimmed = email.trim();
    if (!/^[^\s@]+@[^\s@]+\.[^\s@]+$/.test(trimmed)) {
      setFeedback({
        ok: false,
        text: 'Please enter a valid email address (e.g. name@example.com).',
      });
      return;
    }

    setSubmitting(true);
    setFeedback(null);
    try {
      const res = await subscribeToNewsletter(trimmed);
      if (!res.success) {
        setFeedback({
          ok: false,
          text: res.error || res.message || 'Subscription failed.',
        });
        return;
      }
      setFeedback({
        ok: true,
        text:
          res.message ||
          'Thank you for subscribing! Watch your inbox for TipsyCart updates.',
      });
      if (!res.already_subscribed) {
        setEmail('');
      }
    } catch (err) {
      const parsed = parseApiError(err, 'Could not subscribe right now.');
      setFeedback({ ok: false, text: parsed.message });
    } finally {
      setSubmitting(false);
    }
  }

  return (
    <View style={styles.card}>
      <Text style={styles.eyebrow}>TIPSYCART NEWSLETTER</Text>
      <Text style={styles.title}>Get Deals &amp; Restock Alerts</Text>
      <Text style={styles.subtitle}>
        Subscribe for festive offers, new arrivals, and discount drops in Kanpur.
      </Text>

      <View style={styles.inputRow}>
        <TextInput
          style={styles.input}
          value={email}
          onChangeText={setEmail}
          placeholder="Enter your email address"
          placeholderTextColor="#9CA3AF"
          keyboardType="email-address"
          autoCapitalize="none"
          autoCorrect={false}
          editable={!submitting}
          maxLength={254}
        />
        <Pressable
          style={[styles.button, submitting && styles.buttonDisabled]}
          disabled={submitting}
          onPress={() => void handleSubscribe()}
        >
          {submitting ? (
            <ActivityIndicator size="small" color="#FFFFFF" />
          ) : (
            <Text style={styles.buttonText}>Subscribe</Text>
          )}
        </Pressable>
      </View>

      {feedback ? (
        <Text
          style={[
            styles.feedbackText,
            { color: feedback.ok ? '#15803D' : '#B91C1C' },
          ]}
        >
          {feedback.text}
        </Text>
      ) : null}
    </View>
  );
}

const styles = StyleSheet.create({
  card: {
    backgroundColor: '#FFF0F6',
    borderWidth: 1,
    borderColor: '#FBCFE8',
    borderRadius: 18,
    padding: 16,
    marginBottom: 14,
  },
  eyebrow: {
    fontSize: 10.5,
    fontWeight: '800',
    letterSpacing: 1.2,
    color: '#9D174D',
    marginBottom: 4,
  },
  title: {
    fontSize: 16.5,
    fontWeight: '900',
    color: '#2B1F30',
  },
  subtitle: {
    fontSize: 12.5,
    lineHeight: 18,
    color: '#5B4655',
    marginTop: 4,
    marginBottom: 12,
  },
  inputRow: {
    flexDirection: 'row',
    alignItems: 'center',
    gap: 8,
  },
  input: {
    flex: 1,
    backgroundColor: '#FFFFFF',
    borderWidth: 1,
    borderColor: '#F472B6',
    borderRadius: 12,
    paddingHorizontal: 12,
    paddingVertical: 11,
    fontSize: 13.5,
    color: '#111827',
  },
  button: {
    backgroundColor: '#D63384',
    borderRadius: 12,
    paddingHorizontal: 16,
    paddingVertical: 12,
    alignItems: 'center',
    justifyContent: 'center',
    minWidth: 96,
  },
  buttonDisabled: {
    opacity: 0.6,
  },
  buttonText: {
    color: '#FFFFFF',
    fontSize: 13.5,
    fontWeight: '800',
  },
  feedbackText: {
    marginTop: 8,
    fontSize: 12.5,
    fontWeight: '700',
  },
});

import React, { useCallback, useEffect, useState } from 'react';
import {
  ActivityIndicator,
  Pressable,
  StyleSheet,
  Text,
  View,
} from 'react-native';
import { useRouter } from 'expo-router';

import {
  InfoPageLayout,
  InfoParagraph,
  InfoSectionCard,
} from '@/components/info-page-layout';
import { FAQItemRecord, fetchFaqs, parseApiError } from '@/services/api';

export default function FaqsScreen() {
  const router = useRouter();
  const [faqs, setFaqs] = useState<FAQItemRecord[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState('');
  const [expandedId, setExpandedId] = useState<number | null>(null);

  const loadFaqs = useCallback(async () => {
    try {
      setLoading(true);
      setError('');
      const res = await fetchFaqs();
      const rows = Array.isArray(res.faqs) ? res.faqs : [];
      setFaqs(rows);
      setExpandedId((prev) => (prev === null && rows.length > 0 ? rows[0].id : prev));
    } catch (err) {
      const parsed = parseApiError(err, 'Could not load FAQs.');
      setError(parsed.message);
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    let active = true;
    fetchFaqs()
      .then((res) => {
        if (!active) return;
        const rows = Array.isArray(res.faqs) ? res.faqs : [];
        setFaqs(rows);
        if (rows.length > 0) {
          setExpandedId((prev) => (prev === null ? rows[0].id : prev));
        }
        setError('');
      })
      .catch((err) => {
        if (!active) return;
        const parsed = parseApiError(err, 'Could not load FAQs.');
        setError(parsed.message);
      })
      .finally(() => {
        if (active) setLoading(false);
      });
    return () => {
      active = false;
    };
  }, []);

  return (
    <InfoPageLayout
      headerTitle="FAQs"
      eyebrow="FREQUENTLY ASKED QUESTIONS"
      heroTitle="Common Questions & Answers"
      heroSubtitle="Find quick answers about ordering, Kanpur delivery zones, payments, returns, and support."
    >
      {loading ? (
        <View style={styles.centerBox}>
          <ActivityIndicator size="large" color="#F97316" />
          <Text style={styles.muted}>Loading FAQs...</Text>
        </View>
      ) : error ? (
        <InfoSectionCard title="Unable to load FAQs">
          <InfoParagraph>{error}</InfoParagraph>
          <Pressable style={styles.retryBtn} onPress={() => void loadFaqs()}>
            <Text style={styles.retryBtnText}>Retry</Text>
          </Pressable>
        </InfoSectionCard>
      ) : (
        faqs.map((item) => {
          const isOpen = expandedId === item.id;
          return (
            <Pressable
              key={item.id}
              style={[styles.faqCard, isOpen && styles.faqCardOpen]}
              onPress={() => setExpandedId(isOpen ? null : item.id)}
            >
              <View style={styles.questionRow}>
                <Text style={styles.questionText}>{item.question}</Text>
                <Text style={styles.chevron}>{isOpen ? '−' : '+'}</Text>
              </View>
              {isOpen ? (
                <Text style={styles.answerText}>{item.answer}</Text>
              ) : null}
            </Pressable>
          );
        })
      )}

      <InfoSectionCard title="Still need help?">
        <InfoParagraph>
          Our Kanpur customer support team is happy to answer any additional questions.
        </InfoParagraph>
        <Pressable
          style={styles.contactBtn}
          onPress={() => router.push('/contact')}
        >
          <Text style={styles.contactBtnText}>Contact Support</Text>
        </Pressable>
      </InfoSectionCard>
    </InfoPageLayout>
  );
}

const styles = StyleSheet.create({
  centerBox: {
    paddingVertical: 32,
    alignItems: 'center',
    gap: 10,
  },
  muted: {
    color: '#6B7280',
    fontSize: 13.5,
  },
  faqCard: {
    backgroundColor: '#FFFFFF',
    borderWidth: 1,
    borderColor: '#FFF7ED',
    borderRadius: 15,
    padding: 15,
  },
  faqCardOpen: {
    borderColor: '#F97316',
    backgroundColor: '#FFFDFE',
  },
  questionRow: {
    flexDirection: 'row',
    alignItems: 'center',
    justifyContent: 'space-between',
    gap: 10,
  },
  questionText: {
    flex: 1,
    fontSize: 14.5,
    fontWeight: '800',
    color: '#1E293B',
  },
  chevron: {
    fontSize: 20,
    fontWeight: '800',
    color: '#0F2544',
    paddingHorizontal: 4,
  },
  answerText: {
    marginTop: 10,
    paddingTop: 10,
    borderTopWidth: 1,
    borderTopColor: '#F5E6EE',
    fontSize: 13.5,
    lineHeight: 20,
    color: '#475569',
  },
  retryBtn: {
    backgroundColor: '#F97316',
    borderRadius: 10,
    paddingVertical: 10,
    alignItems: 'center',
  },
  retryBtnText: {
    color: '#FFFFFF',
    fontWeight: '800',
  },
  contactBtn: {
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

import React, { useEffect, useState } from 'react';
import {
  ActivityIndicator,
  Alert,
  KeyboardAvoidingView,
  Platform,
  Pressable,
  ScrollView,
  StatusBar,
  StyleSheet,
  Text,
  TextInput,
  View,
} from 'react-native';
import { SafeAreaView } from 'react-native-safe-area-context';
import { useRouter } from 'expo-router';
import { useResponsiveLayout } from '@/hooks/use-responsive-layout';

import {
  parseApiError,
  resetAccountPassword,
  sendForgotPasswordOtp,
  verifyForgotPasswordOtp,
} from '@/services/api';

type ResetStep = 'email' | 'otp' | 'password';

export default function ForgotPasswordScreen() {
  const router = useRouter();
  const layout = useResponsiveLayout();

  const [step, setStep] = useState<ResetStep>('email');
  const [email, setEmail] = useState('');
  const [otp, setOtp] = useState('');
  const [resetToken, setResetToken] = useState('');
  const [newPassword, setNewPassword] = useState('');
  const [confirmPassword, setConfirmPassword] = useState('');

  const [busy, setBusy] = useState(false);
  const [error, setError] = useState('');
  const [info, setInfo] = useState('');
  const [cooldown, setCooldown] = useState(0);

  useEffect(() => {
    if (cooldown <= 0) return;
    const timer = setInterval(() => {
      setCooldown((prev) => (prev > 1 ? prev - 1 : 0));
    }, 1000);
    return () => clearInterval(timer);
  }, [cooldown]);

  const handleSendOtp = async () => {
    if (busy || cooldown > 0) return;
    const trimmedEmail = email.trim().toLowerCase();
    if (!/^[^\s@]+@[^\s@]+\.[^\s@]+$/.test(trimmedEmail)) {
      setError('Please enter a valid email address.');
      return;
    }

    try {
      setBusy(true);
      setError('');
      setInfo('');
      const res = await sendForgotPasswordOtp(trimmedEmail);
      if (!res.success) {
        setError(res.error || res.message || 'Could not send verification code.');
        return;
      }
      setEmail(res.email || trimmedEmail);
      setCooldown(res.cooldown ?? 60);
      setStep('otp');
      setInfo(
        res.message ||
          'Verification code sent! Please check your email inbox.'
      );
    } catch (err) {
      const parsed = parseApiError(err, 'Failed to send verification code.');
      setError(parsed.message);
    } finally {
      setBusy(false);
    }
  };

  const handleVerifyOtp = async () => {
    if (busy) return;
    const cleanedOtp = otp.replace(/\D/g, '');
    if (cleanedOtp.length !== 6) {
      setError('Please enter the 6-digit verification code.');
      return;
    }

    try {
      setBusy(true);
      setError('');
      setInfo('');
      const res = await verifyForgotPasswordOtp(email.trim(), cleanedOtp);
      if (!res.success || !res.reset_token) {
        setError(res.error || res.message || 'Invalid verification code.');
        return;
      }
      setResetToken(res.reset_token);
      setStep('password');
      setInfo('Code verified. Set a strong new password below.');
    } catch (err) {
      const parsed = parseApiError(err, 'OTP verification failed.');
      setError(parsed.message);
    } finally {
      setBusy(false);
    }
  };

  const handleResetPassword = async () => {
    if (busy) return;
    if (newPassword.length < 12) {
      setError('Password must be at least 12 characters long.');
      return;
    }
    if (newPassword !== confirmPassword) {
      setError('Passwords do not match.');
      return;
    }

    try {
      setBusy(true);
      setError('');
      const res = await resetAccountPassword(
        resetToken,
        newPassword,
        confirmPassword
      );
      if (!res.success) {
        setError(res.error || res.message || 'Could not update password.');
        return;
      }
      Alert.alert(
        'Password Updated',
        res.message || 'Your TipsyCart account password has been updated.',
        [
          {
            text: 'Go to Login',
            onPress: () => router.replace('/login'),
          },
        ]
      );
    } catch (err) {
      const parsed = parseApiError(
        err,
        'Could not reset password. Use 12+ characters with uppercase, lowercase, number, and symbol.'
      );
      setError(parsed.message);
    } finally {
      setBusy(false);
    }
  };

  return (
    <SafeAreaView style={styles.container} edges={['top', 'bottom', 'left', 'right']}>
      <StatusBar barStyle="dark-content" />
      <KeyboardAvoidingView
        style={styles.flex}
        behavior={Platform.OS === 'ios' ? 'padding' : 'height'}
      >
        <ScrollView
          contentContainerStyle={[
            styles.scrollContent,
            layout.isSmallPhone && { padding: 14 },
          ]}
          keyboardShouldPersistTaps="handled"
          showsVerticalScrollIndicator={false}
        >
          <View style={[styles.formOuter, { maxWidth: layout.authMaxWidth }]}>
            <Pressable
              style={styles.backBtn}
              onPress={() => router.back()}
              hitSlop={8}
            >
              <Text style={styles.backText}>‹ Back</Text>
            </Pressable>

            <View style={styles.brandBlock}>
              <Text style={styles.brand}>Tipsy Cart</Text>
              <Text style={styles.tagline}>ACCOUNT SECURITY</Text>
            </View>

            <View style={styles.card}>
            <Text style={styles.title}>Reset Password</Text>
            <Text style={styles.subtitle}>
              {step === 'email'
                ? 'Enter your registered email address to receive a 6-digit verification code.'
                : step === 'otp'
                ? `Enter the 6-digit code sent to ${email}.`
                : 'Create a strong new password (12+ chars with uppercase, lowercase, number & symbol).'}
            </Text>

            {error ? (
              <View style={styles.errorBanner}>
                <Text style={styles.errorText}>{error}</Text>
              </View>
            ) : null}

            {info ? (
              <View style={styles.infoBanner}>
                <Text style={styles.infoText}>{info}</Text>
              </View>
            ) : null}

            {step === 'email' ? (
              <>
                <Text style={styles.label}>Email Address</Text>
                <TextInput
                  style={styles.input}
                  value={email}
                  onChangeText={setEmail}
                  placeholder="you@example.com"
                  keyboardType="email-address"
                  autoCapitalize="none"
                  autoCorrect={false}
                  editable={!busy}
                />

                <Pressable
                  style={[styles.primaryBtn, busy && styles.disabledBtn]}
                  disabled={busy}
                  onPress={() => void handleSendOtp()}
                >
                  {busy ? (
                    <ActivityIndicator size="small" color="#FFFFFF" />
                  ) : (
                    <Text style={styles.primaryBtnText}>Send Verification Code</Text>
                  )}
                </Pressable>
              </>
            ) : null}

            {step === 'otp' ? (
              <>
                <Text style={styles.label}>6-Digit Verification Code</Text>
                <TextInput
                  style={styles.input}
                  value={otp}
                  onChangeText={(v) => setOtp(v.replace(/\D/g, '').slice(0, 6))}
                  placeholder="123456"
                  keyboardType="number-pad"
                  maxLength={6}
                  editable={!busy}
                />

                <Pressable
                  style={[styles.primaryBtn, busy && styles.disabledBtn]}
                  disabled={busy}
                  onPress={() => void handleVerifyOtp()}
                >
                  {busy ? (
                    <ActivityIndicator size="small" color="#FFFFFF" />
                  ) : (
                    <Text style={styles.primaryBtnText}>Verify Code</Text>
                  )}
                </Pressable>

                <View style={styles.helperActions}>
                  <Pressable
                    disabled={busy || cooldown > 0}
                    onPress={() => void handleSendOtp()}
                  >
                    <Text
                      style={[
                        styles.linkText,
                        (busy || cooldown > 0) && styles.disabledLink,
                      ]}
                    >
                      {cooldown > 0 ? `Resend in ${cooldown}s` : 'Resend Code'}
                    </Text>
                  </Pressable>
                  <Pressable
                    disabled={busy}
                    onPress={() => {
                      setStep('email');
                      setOtp('');
                      setError('');
                    }}
                  >
                    <Text style={styles.linkText}>Change Email</Text>
                  </Pressable>
                </View>
              </>
            ) : null}

            {step === 'password' ? (
              <>
                <Text style={styles.label}>New Password</Text>
                <TextInput
                  style={styles.input}
                  value={newPassword}
                  onChangeText={setNewPassword}
                  placeholder="At least 12 characters"
                  secureTextEntry
                  autoCapitalize="none"
                  editable={!busy}
                />

                <Text style={styles.label}>Confirm New Password</Text>
                <TextInput
                  style={styles.input}
                  value={confirmPassword}
                  onChangeText={setConfirmPassword}
                  placeholder="Re-enter new password"
                  secureTextEntry
                  autoCapitalize="none"
                  editable={!busy}
                />

                <Pressable
                  style={[styles.primaryBtn, busy && styles.disabledBtn]}
                  disabled={busy}
                  onPress={() => void handleResetPassword()}
                >
                  {busy ? (
                    <ActivityIndicator size="small" color="#FFFFFF" />
                  ) : (
                    <Text style={styles.primaryBtnText}>Update Password</Text>
                  )}
                </Pressable>
              </>
            ) : null}
            </View>
          </View>
        </ScrollView>
      </KeyboardAvoidingView>
    </SafeAreaView>
  );
}

const styles = StyleSheet.create({
  flex: { flex: 1 },
  container: { flex: 1, backgroundColor: '#F8FAFC' },
  scrollContent: {
    flexGrow: 1,
    padding: 20,
    justifyContent: 'center',
  },
  formOuter: {
    width: '100%',
    alignSelf: 'center',
  },
  backBtn: { alignSelf: 'flex-start', marginBottom: 10 },
  backText: { color: '#F97316', fontSize: 16, fontWeight: '800' },
  brandBlock: { alignItems: 'center', marginBottom: 22 },
  brand: { fontSize: 30, fontWeight: '900', color: '#F97316' },
  tagline: {
    fontSize: 11,
    fontWeight: '700',
    letterSpacing: 1.5,
    color: '#0F2544',
    marginTop: 4,
  },
  card: {
    backgroundColor: '#FFFFFF',
    borderWidth: 1,
    borderColor: '#E2E8F0',
    borderRadius: 20,
    padding: 20,
    gap: 10,
  },
  title: { fontSize: 21, fontWeight: '900', color: '#2B1F30' },
  subtitle: { fontSize: 13.5, color: '#64748B', lineHeight: 19 },
  errorBanner: {
    backgroundColor: '#FEF2F2',
    borderWidth: 1,
    borderColor: '#FECACA',
    borderRadius: 10,
    padding: 11,
  },
  errorText: { color: '#991B1B', fontSize: 13, fontWeight: '700' },
  infoBanner: {
    backgroundColor: '#ECFDF5',
    borderWidth: 1,
    borderColor: '#A7F3D0',
    borderRadius: 10,
    padding: 11,
  },
  infoText: { color: '#065F46', fontSize: 13, fontWeight: '700' },
  label: { fontSize: 13, fontWeight: '700', color: '#374151', marginTop: 4 },
  input: {
    backgroundColor: '#F8FAFC',
    borderWidth: 1,
    borderColor: '#E5E7EB',
    borderRadius: 12,
    paddingHorizontal: 14,
    paddingVertical: 12,
    fontSize: 15,
    color: '#111827',
  },
  primaryBtn: {
    marginTop: 8,
    backgroundColor: '#F97316',
    borderRadius: 13,
    paddingVertical: 14,
    alignItems: 'center',
  },
  disabledBtn: { opacity: 0.6 },
  primaryBtnText: { color: '#FFFFFF', fontSize: 15, fontWeight: '800' },
  helperActions: {
    flexDirection: 'row',
    justifyContent: 'space-between',
    marginTop: 6,
  },
  linkText: { color: '#F97316', fontSize: 13, fontWeight: '800' },
  disabledLink: { opacity: 0.45 },
});

import React from 'react';
import {
  ActivityIndicator,
  KeyboardAvoidingView,
  Platform,
  Pressable,
  SafeAreaView,
  ScrollView,
  StyleSheet,
  Text,
  TextInput,
  View,
} from 'react-native';
import { useRouter } from 'expo-router';
import { useEmailOtpAuth } from '@/hooks/use-email-otp-auth';

export default function LoginScreen() {
  const router = useRouter();
  const {
    step,
    email,
    setEmail,
    otp,
    setOtp,
    sendingOtp,
    verifyingOtp,
    busy,
    cooldownSeconds,
    errorMessage,
    infoMessage,
    handleSendOtp,
    handleVerifyOtp,
    handleChangeEmail,
  } = useEmailOtpAuth();

  return (
    <SafeAreaView style={styles.container}>
      <KeyboardAvoidingView
        style={styles.keyboard}
        behavior={Platform.OS === 'ios' ? 'padding' : undefined}
      >
        <ScrollView
          contentContainerStyle={styles.scroll}
          keyboardShouldPersistTaps="handled"
        >
          <View style={styles.card}>
            <Text style={styles.brand}>Tipsy Cart</Text>
            <Text style={styles.tagline}>Care • Comfort • Confidence</Text>

            <Text style={styles.heading}>Welcome Back!</Text>
            <Text style={styles.subtitle}>
              {step === 'email'
                ? 'Login with your email verification code'
                : 'Enter the 6-digit code sent to your email'}
            </Text>

            {!!errorMessage && (
              <View style={styles.errorBox}>
                <Text style={styles.errorText}>{errorMessage}</Text>
              </View>
            )}

            {step === 'email' ? (
              <>
                <Text style={styles.label}>Email Address</Text>
                <TextInput
                  style={styles.input}
                  placeholder="Enter your email"
                  placeholderTextColor="#999"
                  value={email}
                  onChangeText={setEmail}
                  keyboardType="email-address"
                  autoCapitalize="none"
                  autoCorrect={false}
                  autoComplete="email"
                  editable={!busy}
                />

                <Pressable
                  style={[styles.button, busy && styles.disabledButton]}
                  onPress={handleSendOtp}
                  disabled={busy}
                >
                  {sendingOtp ? (
                    <ActivityIndicator color="#FFFFFF" />
                  ) : (
                    <Text style={styles.buttonText}>Send OTP</Text>
                  )}
                </Pressable>
              </>
            ) : (
              <>
                <View style={styles.emailBanner}>
                  <View style={styles.emailBannerTextWrap}>
                    <Text style={styles.emailBannerLabel}>Verification code sent to</Text>
                    <Text style={styles.emailBannerValue}>{email}</Text>
                  </View>
                  <Pressable onPress={handleChangeEmail} disabled={busy}>
                    <Text style={styles.changeLink}>Change</Text>
                  </Pressable>
                </View>

                {!!infoMessage && (
                  <Text style={styles.infoText}>{infoMessage}</Text>
                )}

                <Text style={styles.label}>6-Digit OTP</Text>
                <TextInput
                  style={[styles.input, styles.otpInput]}
                  placeholder="------"
                  placeholderTextColor="#B99AA9"
                  value={otp}
                  onChangeText={(value) =>
                    setOtp(value.replace(/\D/g, '').slice(0, 6))
                  }
                  keyboardType="number-pad"
                  maxLength={6}
                  autoComplete="one-time-code"
                  editable={!busy}
                />

                <Pressable
                  style={[styles.button, busy && styles.disabledButton]}
                  onPress={handleVerifyOtp}
                  disabled={busy}
                >
                  {verifyingOtp ? (
                    <ActivityIndicator color="#FFFFFF" />
                  ) : (
                    <Text style={styles.buttonText}>Verify & Login</Text>
                  )}
                </Pressable>

                <Pressable
                  style={[
                    styles.resendButton,
                    (busy || cooldownSeconds > 0) && styles.disabledButton,
                  ]}
                  onPress={handleSendOtp}
                  disabled={busy || cooldownSeconds > 0}
                >
                  {sendingOtp ? (
                    <ActivityIndicator color="#D63384" />
                  ) : (
                    <Text style={styles.resendText}>
                      {cooldownSeconds > 0
                        ? `Resend OTP in ${cooldownSeconds}s`
                        : 'Resend OTP'}
                    </Text>
                  )}
                </Pressable>
              </>
            )}

            <Pressable
              onPress={() => router.push('/forgot-password')}
              disabled={busy}
              style={{ alignSelf: 'center', marginTop: 12 }}
            >
              <Text style={styles.link}>Forgot or Reset Password?</Text>
            </Pressable>

            <View style={styles.footerRow}>
              <Text style={styles.footerText}>Don&apos;t have an account?</Text>
              <Pressable
                onPress={() => router.push('/register')}
                disabled={busy}
              >
                <Text style={styles.link}> Register</Text>
              </Pressable>
            </View>

            <Pressable
              onPress={() => router.replace('/profile')}
              style={styles.backButton}
              disabled={busy}
            >
              <Text style={styles.backText}>Back to Account</Text>
            </Pressable>
          </View>
        </ScrollView>
      </KeyboardAvoidingView>
    </SafeAreaView>
  );
}

const styles = StyleSheet.create({
  container: {
    flex: 1,
    backgroundColor: '#FFF7FA',
  },
  keyboard: {
    flex: 1,
  },
  scroll: {
    flexGrow: 1,
    justifyContent: 'center',
    padding: 22,
  },
  card: {
    backgroundColor: '#FFFFFF',
    borderRadius: 22,
    padding: 24,
    elevation: 4,
    shadowColor: '#000',
    shadowOpacity: 0.08,
    shadowRadius: 12,
  },
  brand: {
    fontSize: 30,
    fontWeight: '900',
    color: '#D63384',
    textAlign: 'center',
  },
  tagline: {
    color: '#888',
    textAlign: 'center',
    marginTop: 5,
    marginBottom: 28,
  },
  heading: {
    fontSize: 25,
    fontWeight: '800',
    color: '#29202A',
  },
  subtitle: {
    color: '#888',
    marginTop: 5,
    marginBottom: 20,
  },
  errorBox: {
    backgroundColor: '#FDEAEA',
    borderWidth: 1,
    borderColor: '#F5C2C7',
    borderRadius: 12,
    padding: 12,
    marginBottom: 14,
  },
  errorText: {
    color: '#B02A37',
    fontSize: 13,
    fontWeight: '600',
  },
  label: {
    fontWeight: '700',
    color: '#29202A',
    marginBottom: 8,
    marginTop: 12,
  },
  input: {
    backgroundColor: '#FFF7FA',
    borderWidth: 1,
    borderColor: '#F0D5E2',
    borderRadius: 12,
    padding: 15,
    fontSize: 15,
    color: '#29202A',
  },
  otpInput: {
    fontSize: 22,
    fontWeight: '800',
    letterSpacing: 8,
    textAlign: 'center',
  },
  emailBanner: {
    backgroundColor: '#FFF7FA',
    borderWidth: 1,
    borderColor: '#F0D5E2',
    borderRadius: 12,
    padding: 13,
    flexDirection: 'row',
    alignItems: 'center',
    justifyContent: 'space-between',
    marginBottom: 10,
    gap: 10,
  },
  emailBannerTextWrap: {
    flex: 1,
  },
  emailBannerLabel: {
    fontSize: 11,
    color: '#888',
    fontWeight: '600',
  },
  emailBannerValue: {
    fontSize: 14,
    color: '#29202A',
    fontWeight: '700',
    marginTop: 2,
  },
  changeLink: {
    color: '#D63384',
    fontWeight: '800',
    fontSize: 13,
  },
  infoText: {
    color: '#6B4E5C',
    fontSize: 12,
    marginBottom: 6,
    lineHeight: 18,
  },
  button: {
    backgroundColor: '#D63384',
    padding: 16,
    borderRadius: 12,
    alignItems: 'center',
    marginTop: 22,
  },
  disabledButton: {
    opacity: 0.65,
  },
  buttonText: {
    color: '#FFFFFF',
    fontSize: 16,
    fontWeight: '800',
  },
  resendButton: {
    backgroundColor: '#FCE0ED',
    padding: 13,
    borderRadius: 12,
    alignItems: 'center',
    marginTop: 12,
  },
  resendText: {
    color: '#B51F68',
    fontSize: 14,
    fontWeight: '800',
  },
  footerRow: {
    flexDirection: 'row',
    justifyContent: 'center',
    marginTop: 22,
  },
  footerText: {
    color: '#777',
  },
  link: {
    color: '#D63384',
    fontWeight: '800',
  },
  backButton: {
    alignItems: 'center',
    marginTop: 22,
  },
  backText: {
    color: '#777',
    fontWeight: '600',
  },
});

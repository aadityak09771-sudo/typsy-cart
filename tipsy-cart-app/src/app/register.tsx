import React from 'react';
import {
  ActivityIndicator,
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
import { useEmailOtpAuth } from '@/hooks/use-email-otp-auth';
import { useResponsiveLayout } from '@/hooks/use-responsive-layout';

export default function RegisterScreen() {
  const router = useRouter();
  const layout = useResponsiveLayout();
  const {
    step,
    email,
    setEmail,
    username,
    setUsername,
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
  } = useEmailOtpAuth({ requireUsername: true });

  return (
    <SafeAreaView style={styles.container} edges={['top', 'bottom', 'left', 'right']}>
      <StatusBar barStyle="dark-content" />
      <KeyboardAvoidingView
        style={styles.keyboard}
        behavior={Platform.OS === 'ios' ? 'padding' : 'height'}
      >
        <ScrollView
          contentContainerStyle={[
            styles.scroll,
            layout.isSmallPhone && { padding: 14 },
          ]}
          keyboardShouldPersistTaps="handled"
          showsVerticalScrollIndicator={false}
        >
          <View style={[styles.card, { maxWidth: layout.authMaxWidth }]}>
            <Text style={styles.brand}>Tipsy Cart</Text>
            <Text style={styles.tagline}>Care • Comfort • Confidence</Text>

            <Text style={styles.heading}>Create Account</Text>
            <Text style={styles.subtitle}>
              {step === 'email'
                ? 'Join Tipsy Cart with a 6-digit Email OTP'
                : 'Enter the verification code sent to your email'}
            </Text>

            {!!errorMessage && (
              <View style={styles.errorBox}>
                <Text style={styles.errorText}>{errorMessage}</Text>
              </View>
            )}

            {step === 'email' ? (
              <>
                <Text style={styles.label}>Full Name / Username</Text>
                <TextInput
                  style={styles.input}
                  placeholder="Enter your name"
                  placeholderTextColor="#999"
                  value={username}
                  onChangeText={setUsername}
                  autoCapitalize="words"
                  autoCorrect={false}
                  maxLength={40}
                  editable={!busy}
                />

                <Text style={styles.label}>Email Address</Text>
                <TextInput
                  style={styles.input}
                  placeholder="Enter email"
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
                    <Text style={styles.emailBannerLabel}>{username}</Text>
                    <Text style={styles.emailBannerValue}>{email}</Text>
                  </View>
                  <Pressable onPress={handleChangeEmail} disabled={busy}>
                    <Text style={styles.changeLink}>Edit</Text>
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
                    <Text style={styles.buttonText}>
                      Verify & Create Account
                    </Text>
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
                    <ActivityIndicator color="#F97316" />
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

            <View style={styles.footerRow}>
              <Text style={styles.footerText}>Already have an account?</Text>
              <Pressable
                onPress={() => router.push('/login')}
                disabled={busy}
              >
                <Text style={styles.link}> Login</Text>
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
    backgroundColor: '#F8FAFC',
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
    width: '100%',
    alignSelf: 'center',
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
    color: '#F97316',
    textAlign: 'center',
  },
  tagline: {
    color: '#888',
    textAlign: 'center',
    marginTop: 5,
    marginBottom: 25,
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
    marginTop: 13,
  },
  input: {
    backgroundColor: '#F8FAFC',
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
    backgroundColor: '#F8FAFC',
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
    fontSize: 12,
    color: '#888',
    fontWeight: '700',
  },
  emailBannerValue: {
    fontSize: 14,
    color: '#29202A',
    fontWeight: '700',
    marginTop: 2,
  },
  changeLink: {
    color: '#F97316',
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
    backgroundColor: '#F97316',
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
    color: '#F97316',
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

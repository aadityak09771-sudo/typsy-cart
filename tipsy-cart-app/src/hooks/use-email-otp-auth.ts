import { useEffect, useState } from 'react';
import { Alert } from 'react-native';
import { useRouter } from 'expo-router';

import {
  fetchCustomerProfile,
  parseApiError,
  sendEmailOtp,
  setApiAuthToken,
  verifyEmailOtp,
} from '@/services/api';
import { useStore } from '@/context/store-context';
import { setAuthToken, setStoredUser } from '@/services/auth-storage';
import { registerForPushNotifications } from '../../utils/push-notifications';

const EMAIL_REGEX = /^[^\s@]+@[^\s@]+\.[^\s@]+$/;
const USERNAME_REGEX = /^[a-zA-Z0-9_.\s-]{2,40}$/;

type UseEmailOtpAuthOptions = {
  requireUsername?: boolean;
  defaultHeadingSuccess?: string;
};

export function useEmailOtpAuth(options: UseEmailOtpAuthOptions = {}) {
  const { requireUsername = false } = options;
  const router = useRouter();
  const {
    refreshCart,
    refreshWishlist,
    refreshAddresses,
    refreshHomepage,
    refreshNotifications,
  } = useStore();

  const [step, setStep] = useState<'email' | 'otp'>('email');
  const [email, setEmail] = useState('');
  const [username, setUsername] = useState('');
  const [otp, setOtp] = useState('');
  const [sendingOtp, setSendingOtp] = useState(false);
  const [verifyingOtp, setVerifyingOtp] = useState(false);
  const [cooldownSeconds, setCooldownSeconds] = useState(0);
  const [errorMessage, setErrorMessage] = useState('');
  const [infoMessage, setInfoMessage] = useState('');

  useEffect(() => {
    if (cooldownSeconds <= 0) {
      return;
    }

    const timer = setInterval(() => {
      setCooldownSeconds((prev) => (prev > 1 ? prev - 1 : 0));
    }, 1000);

    return () => clearInterval(timer);
  }, [cooldownSeconds]);

  const busy = sendingOtp || verifyingOtp;

  const validateIdentityInputs = (): {
    cleanEmail: string;
    cleanUsername: string;
  } | null => {
    const cleanEmail = email.trim().toLowerCase();
    const cleanUsername = username.trim();

    if (requireUsername && !cleanUsername) {
      const msg = 'Apna name ya username enter karein.';
      setErrorMessage(msg);
      Alert.alert('Required', msg);
      return null;
    }

    if (cleanUsername && !USERNAME_REGEX.test(cleanUsername)) {
      const msg =
        'Name/Username 2-40 characters ka hona chahiye (letters, numbers, spaces, _, ., -).';
      setErrorMessage(msg);
      Alert.alert('Invalid Name', msg);
      return null;
    }

    if (!cleanEmail) {
      const msg = 'Email address enter karein.';
      setErrorMessage(msg);
      Alert.alert('Required', msg);
      return null;
    }

    if (!EMAIL_REGEX.test(cleanEmail)) {
      const msg = 'Valid email address enter karein.';
      setErrorMessage(msg);
      Alert.alert('Invalid Email', msg);
      return null;
    }

    return { cleanEmail, cleanUsername };
  };

  const handleSendOtp = async () => {
    if (busy) {
      return;
    }

    setErrorMessage('');
    const validated = validateIdentityInputs();
    if (!validated) {
      return;
    }

    if (step === 'otp' && cooldownSeconds > 0) {
      const msg = `Please wait ${cooldownSeconds} seconds before requesting a new code.`;
      setErrorMessage(msg);
      return;
    }

    try {
      setSendingOtp(true);
      const data = await sendEmailOtp({
        email: validated.cleanEmail,
        username: validated.cleanUsername || undefined,
      });

      if (!data.success) {
        const msg = data.error || data.message || 'OTP send nahi ho paya.';
        setErrorMessage(msg);
        if (typeof data.cooldown_remaining === 'number' && data.cooldown_remaining > 0) {
          setCooldownSeconds(data.cooldown_remaining);
        }
        Alert.alert('OTP Error', msg);
        return;
      }

      setEmail(validated.cleanEmail);
      setOtp('');
      setStep('otp');
      setCooldownSeconds(
        typeof data.cooldown === 'number' && data.cooldown > 0
          ? data.cooldown
          : 60
      );
      setInfoMessage(
        data.message || `6-digit verification code ${validated.cleanEmail} par bhej diya gaya hai.`
      );
    } catch (error) {
      const parsed = parseApiError(error, 'OTP send nahi ho paya.');
      setErrorMessage(parsed.message);
      if (parsed.cooldownRemaining && parsed.cooldownRemaining > 0) {
        setCooldownSeconds(parsed.cooldownRemaining);
        setStep('otp');
      }
      Alert.alert('OTP Error', parsed.message);
    } finally {
      setSendingOtp(false);
    }
  };

  const handleVerifyOtp = async () => {
    if (busy) {
      return;
    }

    setErrorMessage('');
    const validated = validateIdentityInputs();
    if (!validated) {
      return;
    }

    const cleanOtp = otp.replace(/\D/g, '').trim();
    if (!/^\d{6}$/.test(cleanOtp)) {
      const msg = '6-digit numeric OTP enter karein.';
      setErrorMessage(msg);
      Alert.alert('Invalid OTP', msg);
      return;
    }

    try {
      setVerifyingOtp(true);

      const data = await verifyEmailOtp({
        email: validated.cleanEmail,
        otp: cleanOtp,
        username: validated.cleanUsername || undefined,
      });

      if (!data.success || !data.token || !data.user) {
        const msg =
          data.error ||
          data.message ||
          'OTP verification fail ho gaya. Dobara try karein.';
        setErrorMessage(msg);
        Alert.alert('Verification Failed', msg);
        return;
      }

      // 1. Store DRF token securely and configure Axios Authorization header
      await setAuthToken(data.token);
      setApiAuthToken(data.token);

      // 2. Fetch the existing customer profile after login
      let resolvedUser = data.user;
      try {
        const profileData = await fetchCustomerProfile(data.token);
        if (profileData.success && profileData.user) {
          resolvedUser = profileData.user;
        }
      } catch {
        // Fallback to verified user object if profile refresh transiently fails
      }

      await setStoredUser(resolvedUser);

      // 3. Sync customer cart (merging guest items), wishlist, saved addresses, first-order offers, and push device
      await Promise.allSettled([
        refreshCart(data.token, { mergeGuest: true }),
        refreshWishlist(data.token),
        refreshAddresses(data.token),
        refreshNotifications(data.token),
        refreshHomepage(),
        registerForPushNotifications(data.token),
      ]);

      const title = data.is_new_user ? 'Account Created' : 'Welcome Back!';
      const body = data.is_new_user
        ? 'Your Tipsy Cart account is ready!'
        : 'Welcome to Tipsy Cart!';

      Alert.alert(title, body, [
        {
          text: 'Continue',
          onPress: () => router.replace('/profile'),
        },
      ]);
    } catch (error) {
      const parsed = parseApiError(
        error,
        'OTP verify nahi ho paya. Code check karke dobara try karein.'
      );
      const lower = parsed.message.toLowerCase();
      if (
        lower.includes('expired') ||
        lower.includes('maximum attempts') ||
        lower.includes('already been used') ||
        lower.includes('no active verification code')
      ) {
        setOtp('');
      }
      setErrorMessage(parsed.message);
      Alert.alert('Verification Failed', parsed.message);
    } finally {
      setVerifyingOtp(false);
    }
  };

  const handleChangeEmail = () => {
    if (busy) {
      return;
    }
    setStep('email');
    setOtp('');
    setErrorMessage('');
    setInfoMessage('');
  };

  return {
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
  };
}

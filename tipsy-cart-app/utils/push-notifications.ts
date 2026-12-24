
import { Platform } from 'react-native';
import * as Device from 'expo-device';
import * as Notifications from 'expo-notifications';
import Constants from 'expo-constants';
import { API_BASE_URL } from '@/services/api';

const PUSH_TOKEN_API = `${API_BASE_URL}/accounts/api/push-token/`;

export async function registerForPushNotifications(
  authToken: string
): Promise<boolean> {
  try {
    console.log('PUSH DEBUG: Function started');
    console.log('PUSH DEBUG: Auth token exists:', !!authToken);
    console.log('PUSH DEBUG: Physical device:', Device.isDevice);

    if (!authToken || !Device.isDevice) {
      console.log('PUSH DEBUG: Missing auth token or physical device');
      return false;
    }

    const isExpoGo =
      Constants.executionEnvironment === 'storeClient' ||
      Constants.appOwnership === 'expo';
    if (Platform.OS === 'android' && isExpoGo) {
      console.log('PUSH DEBUG: Skipping Android push channel setup in Expo Go.');
      return false;
    }

    // Android notification channel (native standalone / dev-client builds only)
    if (
      Platform.OS === 'android' &&
      typeof Notifications?.setNotificationChannelAsync === 'function'
    ) {
      try {
        const notifNamespace = Notifications as unknown as {
          AndroidImportance?: { MAX?: Notifications.AndroidImportance };
        };
        await Notifications.setNotificationChannelAsync('default', {
          name: 'TipsyCart Notifications',
          importance: notifNamespace.AndroidImportance?.MAX ?? 5,
          vibrationPattern: [0, 250, 250, 250],
          lightColor: '#F97316',
        });
      } catch (channelErr) {
        console.warn('PUSH DEBUG: Channel setup skipped:', channelErr);
      }
    }

    console.log('PUSH DEBUG: Checking notification permission');

    // Check notification permission
    let permission = await Notifications.getPermissionsAsync();

    if (!permission.granted) {
      permission = await Notifications.requestPermissionsAsync();
    }

    console.log('PUSH DEBUG: Permission granted:', permission.granted);

    if (!permission.granted) {
      console.log('PUSH DEBUG: Notification permission denied');
      return false;
    }

    // Get Expo project ID
    const projectId =
      Constants.expoConfig?.extra?.eas?.projectId ??
      Constants.easConfig?.projectId;

    console.log('PUSH DEBUG: Project ID:', projectId);

    if (!projectId) {
      console.warn('PUSH DEBUG: Expo project ID is missing');
      return false;
    }

    // Generate Expo Push Token
    console.log('PUSH DEBUG: Generating Expo Push Token');

    const pushTokenResponse =
      await Notifications.getExpoPushTokenAsync({
        projectId,
      });

    const expoPushToken = pushTokenResponse.data;

    console.log('PUSH DEBUG: Push token generated:', !!expoPushToken);

    if (!expoPushToken) {
      console.warn('PUSH DEBUG: Push token is empty');
      return false;
    }

    // Register token with Django backend
    console.log('PUSH DEBUG: Sending token to Django backend');

    const response = await fetch(PUSH_TOKEN_API, {
      method: 'POST',
      headers: {
        'Content-Type': 'application/json',
        Accept: 'application/json',
        Authorization: `Token ${authToken}`,
      },
      body: JSON.stringify({
        expo_push_token: expoPushToken,
        platform: Platform.OS,
      }),
    });

    console.log('PUSH DEBUG: Backend HTTP status:', response.status);

    const data = await response.json();

    console.log('PUSH DEBUG: Backend response:', data);

    if (!response.ok || !data.success) {
      console.warn(
        'PUSH DEBUG: Token registration failed:',
        data.message || response.status
      );
      return false;
    }

    console.log(
      'Tipsy Cart push notification registered successfully.'
    );

    return true;
  } catch (error) {
    console.warn('PUSH DEBUG: Notification setup error:', error);
    return false;
  }
}

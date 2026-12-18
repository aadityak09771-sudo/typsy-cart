import { isAxiosError } from 'axios';
import * as Location from 'expo-location';
import { apiClient, parseApiError } from './api';

export type AddressLabel = 'Home' | 'Work' | 'Other';

export type CustomerAddressRecord = {
  id: number;
  label: AddressLabel;
  full_name: string;
  phone: string;
  address_line: string;
  landmark: string;
  city: string;
  state: string;
  pincode: string;
  latitude: string | null;
  longitude: string | null;
  is_default: boolean;
  short_display: string;
  updated_at: string;
};

export type CustomerAddressPayload = {
  label: AddressLabel;
  full_name: string;
  phone: string;
  address_line: string;
  landmark?: string;
  city: string;
  state: string;
  pincode: string;
  latitude?: string | number | null;
  longitude?: string | number | null;
  is_default?: boolean;
};

export type SelectedDeliveryLocation = {
  address_id: number | null;
  label: string;
  full_name: string;
  phone: string;
  address_line: string;
  city: string;
  state: string;
  pincode: string;
  latitude: string;
  longitude: string;
  distance_km: number | null;
  display: string;
};

export type AddressListResponse = {
  success: boolean;
  addresses: CustomerAddressRecord[];
  error?: string;
};

export type AddressMutationResponse = {
  success: boolean;
  address?: CustomerAddressRecord;
  error?: string;
};

export type LocationSelectPayload =
  | { address_id: number }
  | {
      label?: string;
      full_name?: string;
      phone?: string;
      address_line?: string;
      city: string;
      state: string;
      pincode?: string;
      latitude: string | number;
      longitude: string | number;
    };

export type LocationSelectResponse = {
  success: boolean;
  serviceable?: boolean;
  distance_km?: number | null;
  location?: SelectedDeliveryLocation;
  error?: string;
};

export type ReverseGeocodeAddress = {
  display_name: string;
  address_line: string;
  locality: string;
  area?: string;
  city: string;
  state: string;
  pincode: string;
};

export type ReverseGeocodeResponse = {
  success: boolean;
  available: boolean;
  provider?: string;
  address?: ReverseGeocodeAddress;
  error?: string;
};

export type KanpurAreaPreset = {
  id: string;
  name: string;
  pincode: string;
  latitude: string;
  longitude: string;
};

export const KANPUR_AREA_PRESETS: KanpurAreaPreset[] = [
  {
    id: 'geeta-nagar',
    name: 'Geeta Nagar / Kakadeo',
    pincode: '208025',
    latitude: '26.483057',
    longitude: '80.288212',
  },
  {
    id: 'swaroop-nagar',
    name: 'Swaroop Nagar',
    pincode: '208002',
    latitude: '26.472500',
    longitude: '80.313000',
  },
  {
    id: 'arya-nagar',
    name: 'Arya Nagar',
    pincode: '208002',
    latitude: '26.478500',
    longitude: '80.317000',
  },
  {
    id: 'gumti-5',
    name: 'Gumti No. 5',
    pincode: '208012',
    latitude: '26.466000',
    longitude: '80.310000',
  },
  {
    id: 'civil-lines',
    name: 'Civil Lines',
    pincode: '208001',
    latitude: '26.469900',
    longitude: '80.349000',
  },
  {
    id: 'kalyanpur',
    name: 'Kalyanpur',
    pincode: '208017',
    latitude: '26.501500',
    longitude: '80.258000',
  },
  {
    id: 'govind-nagar',
    name: 'Govind Nagar',
    pincode: '208006',
    latitude: '26.453000',
    longitude: '80.308000',
  },
  {
    id: 'kidwai-nagar',
    name: 'Kidwai Nagar',
    pincode: '208011',
    latitude: '26.438500',
    longitude: '80.326000',
  },
];

function authHeaderConfig(tokenOverride?: string) {
  return tokenOverride
    ? {
        headers: {
          Authorization: `Token ${tokenOverride}`,
        },
      }
    : undefined;
}

export function normalizeAddressLabel(raw: unknown): AddressLabel {
  if (raw === 'Work' || raw === 'Other') {
    return raw;
  }
  return 'Home';
}

export async function fetchCustomerAddresses(
  tokenOverride?: string
): Promise<CustomerAddressRecord[]> {
  const response = await apiClient.get<AddressListResponse>(
    '/api/customer/addresses/',
    authHeaderConfig(tokenOverride)
  );
  if (!response.data?.success) {
    throw new Error(response.data?.error || 'Saved addresses load nahi ho paaye.');
  }
  return Array.isArray(response.data.addresses) ? response.data.addresses : [];
}

export async function createCustomerAddress(
  payload: CustomerAddressPayload,
  tokenOverride?: string
): Promise<CustomerAddressRecord> {
  const response = await apiClient.post<AddressMutationResponse>(
    '/api/customer/addresses/',
    payload,
    authHeaderConfig(tokenOverride)
  );
  if (!response.data?.success || !response.data.address) {
    throw new Error(response.data?.error || 'Address save nahi ho paaya.');
  }
  return response.data.address;
}

export async function updateCustomerAddress(
  addressId: number,
  payload: Partial<CustomerAddressPayload>,
  tokenOverride?: string
): Promise<CustomerAddressRecord> {
  const response = await apiClient.patch<AddressMutationResponse>(
    `/api/customer/addresses/${addressId}/`,
    payload,
    authHeaderConfig(tokenOverride)
  );
  if (!response.data?.success || !response.data.address) {
    throw new Error(response.data?.error || 'Address update nahi ho paaya.');
  }
  return response.data.address;
}

export async function deleteCustomerAddress(
  addressId: number,
  tokenOverride?: string
): Promise<void> {
  const response = await apiClient.delete<{ success: boolean; error?: string }>(
    `/api/customer/addresses/${addressId}/`,
    authHeaderConfig(tokenOverride)
  );
  if (!response.data?.success) {
    throw new Error(response.data?.error || 'Address delete nahi ho paaya.');
  }
}

export async function setDefaultCustomerAddress(
  addressId: number,
  tokenOverride?: string
): Promise<CustomerAddressRecord> {
  const response = await apiClient.post<AddressMutationResponse>(
    `/api/customer/addresses/${addressId}/set-default/`,
    {},
    authHeaderConfig(tokenOverride)
  );
  if (!response.data?.success || !response.data.address) {
    throw new Error(response.data?.error || 'Default address set nahi ho paaya.');
  }
  return response.data.address;
}

export async function selectDeliveryLocation(
  payload: LocationSelectPayload,
  tokenOverride?: string
): Promise<LocationSelectResponse> {
  try {
    const response = await apiClient.post<LocationSelectResponse>(
      '/api/location/select/',
      payload,
      authHeaderConfig(tokenOverride)
    );
    return response.data;
  } catch (error) {
    if (isAxiosError(error) && error.response?.data && typeof error.response.data === 'object') {
      const data = error.response.data as Partial<LocationSelectResponse>;
      if (typeof data.error === 'string' && data.error.trim()) {
        return {
          success: false,
          serviceable: data.serviceable ?? false,
          distance_km: typeof data.distance_km === 'number' ? data.distance_km : null,
          error: data.error.trim(),
        };
      }
    }
    const parsed = parseApiError(error, 'Delivery location verify nahi ho payi.');
    return {
      success: false,
      serviceable: false,
      distance_km: null,
      error: parsed.message,
    };
  }
}

export async function reverseGeocodeLocation(
  latitude: number | string,
  longitude: number | string
): Promise<ReverseGeocodeResponse> {
  const latStr = String(latitude).trim();
  const lngStr = String(longitude).trim();
  const response = await apiClient.get<ReverseGeocodeResponse>(
    `/api/location/reverse-geocode/?lat=${encodeURIComponent(latStr)}&lng=${encodeURIComponent(lngStr)}`,
    { timeout: 10000 }
  );
  return response.data;
}

export const STORE_COORDS = {
  latitude: 26.483057,
  longitude: 80.288212,
  name: 'TipsyCart Store (Geeta Nagar)',
  radiusKm: 10.0,
} as const;

export function calculateDistanceKmToStore(
  latitude?: string | number | null,
  longitude?: string | number | null
): number | null {
  if (!hasValidCoords(latitude, longitude)) {
    return null;
  }
  const lat = Number(latitude);
  const lng = Number(longitude);
  const toRad = (deg: number) => (deg * Math.PI) / 180;
  const dLat = toRad(lat - STORE_COORDS.latitude);
  const dLng = toRad(lng - STORE_COORDS.longitude);
  const a =
    Math.sin(dLat / 2) * Math.sin(dLat / 2) +
    Math.cos(toRad(STORE_COORDS.latitude)) *
      Math.cos(toRad(lat)) *
      Math.sin(dLng / 2) *
      Math.sin(dLng / 2);
  const distKm = 6371 * 2 * Math.atan2(Math.sqrt(a), Math.sqrt(1 - a));
  return Math.round(distKm * 100) / 100;
}

export function formatCoordFixed(value: unknown): string {
  if (value === null || value === undefined || value === '') {
    return '';
  }
  const num = Number(value);
  return Number.isFinite(num) ? num.toFixed(6) : '';
}

export function hasValidCoords(
  latitude?: string | number | null,
  longitude?: string | number | null
): boolean {
  if (
    latitude === null ||
    latitude === undefined ||
    latitude === '' ||
    longitude === null ||
    longitude === undefined ||
    longitude === ''
  ) {
    return false;
  }
  const lat = Number(latitude);
  const lng = Number(longitude);
  return (
    Number.isFinite(lat) &&
    Number.isFinite(lng) &&
    lat >= -90 &&
    lat <= 90 &&
    lng >= -180 &&
    lng <= 180
  );
}

type RuntimeGeolocation = {
  getCurrentPosition?: (
    success: (pos: { coords: { latitude: number; longitude: number; accuracy?: number | null } }) => void,
    error: (err: { code?: number; message?: string }) => void,
    options?: { enableHighAccuracy?: boolean; timeout?: number; maximumAge?: number }
  ) => void;
};

export async function tryGetCurrentCoordinates(): Promise<{
  latitude: string;
  longitude: string;
  accuracyMeters: number | null;
  isLowAccuracy: boolean;
}> {
  let explicitError: Error | null = null;

  try {
    const servicesEnabled = await Location.hasServicesEnabledAsync().catch(() => true);
    if (!servicesEnabled) {
      explicitError = new Error(
        'Device Location / GPS services are off. Turn on High-Accuracy Location in Android Settings or adjust the map pin below.'
      );
      throw explicitError;
    }

    const permission = await Location.requestForegroundPermissionsAsync();
    if (permission.status !== 'granted') {
      explicitError = new Error(
        permission.canAskAgain
          ? 'Location permission denied. Please allow Precise Location access or select your pin on the map.'
          : 'Location permission is disabled in App Settings. Enable Precise Location in Android Settings or choose your pin manually.'
      );
      throw explicitError;
    }

    const gpsPromise = Location.getCurrentPositionAsync({
      accuracy: Location.Accuracy.Highest,
      mayShowUserSettingsDialog: true,
    });

    const timeoutPromise = new Promise<never>((_, reject) =>
      setTimeout(
        () =>
          reject(
            new Error(
              'GPS lock timed out. Move near a window or open sky, or pin your location directly on the map below.'
            )
          ),
        18000
      )
    );

    const position = await Promise.race([gpsPromise, timeoutPromise]);

    const accuracyMeters =
      typeof position.coords.accuracy === 'number' &&
      Number.isFinite(position.coords.accuracy)
        ? Math.round(position.coords.accuracy)
        : null;

    return {
      latitude: position.coords.latitude.toFixed(6),
      longitude: position.coords.longitude.toFixed(6),
      accuracyMeters,
      isLowAccuracy: accuracyMeters !== null && accuracyMeters > 150,
    };
  } catch (expoErr) {
    if (explicitError) {
      throw explicitError;
    }

    const nav = (globalThis as { navigator?: { geolocation?: RuntimeGeolocation } }).navigator;
    const geo = nav?.geolocation;
    if (geo && typeof geo.getCurrentPosition === 'function') {
      return new Promise((resolve, reject) => {
        geo.getCurrentPosition!(
          (pos) => {
            const accuracyMeters =
              typeof pos.coords.accuracy === 'number' && Number.isFinite(pos.coords.accuracy)
                ? Math.round(pos.coords.accuracy)
                : null;
            resolve({
              latitude: pos.coords.latitude.toFixed(6),
              longitude: pos.coords.longitude.toFixed(6),
              accuracyMeters,
              isLowAccuracy: accuracyMeters !== null && accuracyMeters > 150,
            });
          },
          (err) => {
            if (err?.code === 1) {
              reject(new Error('Location permission denied. Allow location access or pin your location on the map.'));
              return;
            }
            if (err?.code === 2) {
              reject(new Error('Device location is unavailable right now. Use the map pin or select a Kanpur area.'));
              return;
            }
            if (err?.code === 3) {
              reject(new Error('GPS request timed out. Move to an open area or pin your location on the map.'));
              return;
            }
            reject(new Error(err?.message || 'Could not detect GPS location.'));
          },
          { enableHighAccuracy: true, timeout: 15000, maximumAge: 0 }
        );
      });
    }

    if (expoErr instanceof Error && expoErr.message) {
      throw expoErr;
    }
    throw new Error(
      'Unable to detect device GPS location. Adjust your pin on the map or choose a Kanpur area below.'
    );
  }
}

/**
 * On-device fallback reverse geocoder used ONLY when server reverse geocoding is unreachable.
 * Never fabricates a PIN code if the OS geocoder does not return one.
 */
export async function tryDeviceReverseGeocode(
  latitude: number | string,
  longitude: number | string
): Promise<ReverseGeocodeAddress | null> {
  try {
    const lat = Number(latitude);
    const lng = Number(longitude);
    if (!Number.isFinite(lat) || !Number.isFinite(lng)) {
      return null;
    }
    const results = await Location.reverseGeocodeAsync({ latitude: lat, longitude: lng });
    if (!results || results.length === 0) {
      return null;
    }
    const r = results[0];
    const streetParts = [r.streetNumber, r.street, r.name, r.district]
      .map((s) => (s ? String(s).trim() : ''))
      .filter((s, i, arr) => Boolean(s) && arr.indexOf(s) === i);
    const locality = (r.district || r.subregion || r.street || '').trim();
    const city = (r.city || r.subregion || '').trim();
    const state = (r.region || '').trim();
    const cleanPin = (r.postalCode || '').replace(/\D/g, '');
    const pincode = cleanPin.length === 6 ? cleanPin : '';
    const summaryParts = [locality, city, state]
      .filter((s, i, arr) => Boolean(s) && arr.indexOf(s) === i);
    const summary = summaryParts.join(', ') + (pincode ? ` - ${pincode}` : '');
    return {
      display_name: summary || streetParts.join(', '),
      address_line: streetParts.join(', ').slice(0, 220),
      locality,
      city,
      state,
      pincode,
    };
  } catch {
    return null;
  }
}

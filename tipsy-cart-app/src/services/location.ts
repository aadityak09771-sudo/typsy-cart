import { isAxiosError } from 'axios';
import * as Location from 'expo-location';
import { apiClient, parseApiError } from './api';

export type AddressLabel = 'House' | 'Office' | 'Home' | 'Work' | 'Other';

export type CustomerAddressRecord = {
  id: number;
  label: AddressLabel;
  address_type_display?: 'House' | 'Office' | 'Other' | string;
  full_name: string;
  phone: string;
  house_flat_number?: string;
  floor_number?: string;
  building_street?: string;
  area_locality?: string;
  delivery_instructions?: string;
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
  house_flat_number?: string;
  floor_number?: string;
  building_street?: string;
  area_locality?: string;
  delivery_instructions?: string;
  address_line: string;
  landmark?: string;
  city: string;
  state: string;
  pincode: string;
  latitude?: string | number | null;
  longitude?: string | number | null;
  is_default?: boolean;
};

export type DeliveryLocationSource = 'gps' | 'saved_address' | 'manual';

export type SelectedDeliveryLocation = {
  address_id: number | null;
  label: string;
  full_name: string;
  phone: string;
  house_flat_number?: string;
  floor_number?: string;
  building_street?: string;
  area_locality?: string;
  address_line: string;
  city: string;
  state: string;
  pincode: string;
  latitude: string;
  longitude: string;
  distance_km: number | null;
  display: string;
  source?: DeliveryLocationSource;
  delivery_instructions?: string;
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
      latitude?: string | number | null;
      longitude?: string | number | null;
    };

export function isManualKanpurLocation(
  city?: string | null,
  pincode?: string | null
): boolean {
  const cleanCity = String(city ?? '').trim().toLowerCase();
  const cleanPin = String(pincode ?? '').trim();
  return cleanCity.includes('kanpur') && /^208\d{3}$/.test(cleanPin);
}

export type LocationSelectResponse = {
  success: boolean;
  serviceable?: boolean;
  distance_km?: number | null;
  straight_line_distance_km?: number | null;
  estimated_road_distance_km?: number | null;
  distance_type?: string;
  delivery_radius_km?: number;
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

export type StoreDistanceInfo = {
  serviceable: boolean;
  error?: string;
  distance_km: number | null;
  straight_line_distance_km: number | null;
  estimated_road_distance_km: number | null;
  distance_type?: string;
  delivery_radius_km?: number;
};

export type ReverseGeocodeResponse = {
  success: boolean;
  available: boolean;
  provider?: string;
  address?: ReverseGeocodeAddress;
  store_distance?: StoreDistanceInfo;
  error?: string;
};

export type KanpurAreaPreset = {
  id: string;
  name: string;
  area?: string;
  pincode: string;
  latitude: string;
  longitude: string;
  keywords?: string;
  verified?: boolean;
};

export const KANPUR_AREA_PRESETS: KanpurAreaPreset[] = [
  {
    id: 'geeta-nagar',
    name: 'Geeta Nagar / Kakadeo',
    area: 'Geeta Nagar, Chhapeda Pulia',
    pincode: '208025',
    latitude: '26.483057',
    longitude: '80.288212',
    verified: true,
  },
  {
    id: 'kakadeo',
    name: 'Kakadeo',
    area: 'Kakadeo',
    pincode: '208025',
    latitude: '26.479200',
    longitude: '80.295200',
    verified: true,
  },
  {
    id: 'sharda-nagar',
    name: 'Sharda Nagar',
    area: 'Sharda Nagar',
    pincode: '208025',
    latitude: '26.488200',
    longitude: '80.284500',
    verified: true,
  },
  {
    id: 'swaroop-nagar',
    name: 'Swaroop Nagar',
    area: 'Swaroop Nagar',
    pincode: '208002',
    latitude: '26.472500',
    longitude: '80.313000',
    verified: true,
  },
  {
    id: 'arya-nagar',
    name: 'Arya Nagar',
    area: 'Arya Nagar',
    pincode: '208002',
    latitude: '26.478500',
    longitude: '80.317000',
    verified: true,
  },
  {
    id: 'gumti-5',
    name: 'Gumti No. 5',
    area: 'Gumti No. 5',
    pincode: '208012',
    latitude: '26.466000',
    longitude: '80.310000',
    verified: true,
  },
  {
    id: 'civil-lines',
    name: 'Civil Lines',
    area: 'Civil Lines',
    pincode: '208001',
    latitude: '26.469900',
    longitude: '80.349000',
    verified: true,
  },
  {
    id: 'kalyanpur',
    name: 'Kalyanpur',
    area: 'Kalyanpur',
    pincode: '208017',
    latitude: '26.501500',
    longitude: '80.258000',
    verified: true,
  },
  {
    id: 'rawatpur',
    name: 'Rawatpur',
    area: 'Rawatpur',
    pincode: '208019',
    latitude: '26.476500',
    longitude: '80.303500',
    verified: true,
  },
  {
    id: 'lajpat-nagar',
    name: 'Lajpat Nagar',
    area: 'Lajpat Nagar',
    pincode: '208005',
    latitude: '26.463800',
    longitude: '80.306500',
    verified: true,
  },
  {
    id: 'vijay-nagar',
    name: 'Vijay Nagar',
    area: 'Vijay Nagar',
    pincode: '208005',
    latitude: '26.466200',
    longitude: '80.289500',
    verified: true,
  },
  {
    id: 'tilak-nagar',
    name: 'Tilak Nagar',
    area: 'Tilak Nagar',
    pincode: '208002',
    latitude: '26.480500',
    longitude: '80.323800',
    verified: true,
  },
  {
    id: 'nawabganj',
    name: 'Nawabganj',
    area: 'Nawabganj',
    pincode: '208002',
    latitude: '26.494500',
    longitude: '80.310500',
    verified: true,
  },
  {
    id: 'govind-nagar',
    name: 'Govind Nagar',
    area: 'Govind Nagar',
    pincode: '208006',
    latitude: '26.453000',
    longitude: '80.308000',
    verified: true,
  },
  {
    id: 'kidwai-nagar',
    name: 'Kidwai Nagar',
    area: 'Kidwai Nagar',
    pincode: '208011',
    latitude: '26.438500',
    longitude: '80.326000',
    verified: true,
  },
  {
    id: 'barra',
    name: 'Barra',
    area: 'Barra',
    pincode: '208027',
    latitude: '26.425500',
    longitude: '80.288500',
    verified: true,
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
  const clean = String(raw || '').trim().toLowerCase();
  if (clean === 'office') return 'Office';
  if (clean === 'work') return 'Office';
  if (clean === 'other') return 'Other';
  if (clean === 'home' || clean === 'house') return 'House';
  return 'House';
}

export async function fetchCustomerAddresses(
  tokenOverride?: string
): Promise<CustomerAddressRecord[]> {
  const response = await apiClient.get<AddressListResponse>(
    '/api/customer/addresses/',
    authHeaderConfig(tokenOverride)
  );
  if (!response.data?.success) {
    throw new Error(response.data?.error || 'Could not load saved addresses.');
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
    throw new Error(response.data?.error || 'Could not save address.');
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
    throw new Error(response.data?.error || 'Could not update address.');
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
    throw new Error(response.data?.error || 'Could not delete address.');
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
    throw new Error(response.data?.error || 'Could not set default address.');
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
    const parsed = parseApiError(error, 'Could not verify delivery location.');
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
  name: 'TipsyCart Store (Geeta Nagar, Chhapeda Pulia)',
  pincode: '208025',
  radiusKm: 10.0,
};

let runtimePresetsCache: KanpurAreaPreset[] = KANPUR_AREA_PRESETS;

export function getKanpurAreaPresets(): KanpurAreaPreset[] {
  return runtimePresetsCache;
}

export function estimateRoadDistanceKm(straightKm: number | null): number | null {
  if (straightKm === null || !Number.isFinite(straightKm)) {
    return null;
  }
  return Math.round(straightKm * 1.3 * 100) / 100;
}

export async function fetchLocationConfig(): Promise<{
  store: { latitude: number; longitude: number; name: string; pincode: string; radiusKm: number };
  localities: KanpurAreaPreset[];
}> {
  try {
    const response = await apiClient.get<{
      success?: boolean;
      store?: { latitude?: number; longitude?: number; name?: string; pincode?: string };
      delivery_radius_km?: number;
      localities?: KanpurAreaPreset[];
    }>('/api/location/config/', { timeout: 8000 });
    const data = response.data;
    if (data?.store) {
      if (Number.isFinite(Number(data.store.latitude)) && Number.isFinite(Number(data.store.longitude))) {
        STORE_COORDS.latitude = Number(data.store.latitude);
        STORE_COORDS.longitude = Number(data.store.longitude);
      }
      if (data.store.name) {
        STORE_COORDS.name = data.store.name;
      }
      if (data.store.pincode) {
        STORE_COORDS.pincode = data.store.pincode;
      }
    }
    if (Number.isFinite(Number(data?.delivery_radius_km)) && Number(data.delivery_radius_km) > 0) {
      STORE_COORDS.radiusKm = Number(data.delivery_radius_km);
    }
    if (Array.isArray(data?.localities) && data.localities.length > 0) {
      runtimePresetsCache = data.localities;
    }
  } catch {
    // Keep offline fallback config synchronized with Django defaults.
  }
  return {
    store: { ...STORE_COORDS },
    localities: runtimePresetsCache,
  };
}

export async function checkDeliveryServiceability(params: {
  latitude?: string | number | null;
  longitude?: string | number | null;
  city?: string;
  pincode?: string;
}): Promise<StoreDistanceInfo | null> {
  try {
    const response = await apiClient.post<StoreDistanceInfo>(
      '/api/location/check/',
      params,
      {
        validateStatus: () => true,
        timeout: 8000,
      }
    );
    return response.data;
  } catch {
    return null;
  }
}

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

export type LocationGpsErrorCode =
  | 'GPS_DISABLED'
  | 'PERMISSION_DENIED'
  | 'PERMISSION_PERMANENTLY_DENIED'
  | 'TIMEOUT'
  | 'UNAVAILABLE';

export class LocationGpsError extends Error {
  code: LocationGpsErrorCode;

  constructor(code: LocationGpsErrorCode, message: string) {
    super(message);
    this.name = 'LocationGpsError';
    this.code = code;
  }
}

export async function getForegroundLocationPermissionStatus(): Promise<{
  granted: boolean;
  canAskAgain: boolean;
}> {
  try {
    const perm = await Location.getForegroundPermissionsAsync();
    return {
      granted: perm.status === 'granted',
      canAskAgain: perm.canAskAgain ?? true,
    };
  } catch {
    return { granted: false, canAskAgain: true };
  }
}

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
      explicitError = new LocationGpsError(
        'GPS_DISABLED',
        'Device Location / GPS services are off. Turn on Location in Android Settings or adjust the map pin below.'
      );
      throw explicitError;
    }

    const existingPerm = await Location.getForegroundPermissionsAsync();
    if (existingPerm.status !== 'granted') {
      if (!existingPerm.canAskAgain) {
        explicitError = new LocationGpsError(
          'PERMISSION_PERMANENTLY_DENIED',
          'Location permission is permanently denied. Enable Precise Location in App Settings or choose your pin manually.'
        );
        throw explicitError;
      }

      const permission = await Location.requestForegroundPermissionsAsync();
      if (permission.status !== 'granted') {
        explicitError = new LocationGpsError(
          permission.canAskAgain ? 'PERMISSION_DENIED' : 'PERMISSION_PERMANENTLY_DENIED',
          permission.canAskAgain
            ? 'Location permission denied. Please allow Location access or select your pin on the map.'
            : 'Location permission is disabled in App Settings. Enable Location in Android Settings or choose your pin manually.'
        );
        throw explicitError;
      }
    }

    const gpsPromise = Location.getCurrentPositionAsync({
      accuracy: Location.Accuracy.Highest,
      mayShowUserSettingsDialog: true,
    });

    const timeoutPromise = new Promise<never>((_, reject) =>
      setTimeout(
        () =>
          reject(
            new LocationGpsError(
              'TIMEOUT',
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
              reject(new Error('Location permission denied. Allow location access or enter your Kanpur address manually below.'));
              return;
            }
            if (err?.code === 2) {
              reject(new Error('Device location is unavailable right now. Select a Kanpur area or enter your Kanpur address manually.'));
              return;
            }
            if (err?.code === 3) {
              reject(new Error('GPS request timed out. Retry outdoors or enter your Kanpur address manually below.'));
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
      'Unable to detect device GPS location. Choose a Kanpur area or enter your Kanpur address manually below.'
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

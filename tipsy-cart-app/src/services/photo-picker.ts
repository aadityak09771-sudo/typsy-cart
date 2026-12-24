import { Platform } from 'react-native';
import { apiClient, API_BASE_URL } from './api';

export type PickedPhotoAsset = {
  uri: string;
  name: string;
  type: string;
  size?: number;
  webFile?: File;
};

export type StagedPhotoResult = {
  token: string;
  previewUrl: string;
  expiresAt: string;
};

const MAX_PHOTO_BYTES = 3 * 1024 * 1024;
const ALLOWED_MIME_TYPES = new Set(['image/jpeg', 'image/jpg', 'image/png', 'image/webp']);

function inferFileMeta(uri: string, explicitMime?: string | null, explicitName?: string | null) {
  const cleanName = explicitName?.trim() || uri.split('/').pop()?.split('?')[0] || `door_photo_${Date.now()}.jpg`;
  const lower = cleanName.toLowerCase();
  let mime = explicitMime?.trim().toLowerCase() || '';
  if (!mime || !ALLOWED_MIME_TYPES.has(mime)) {
    if (lower.endsWith('.png')) mime = 'image/png';
    else if (lower.endsWith('.webp')) mime = 'image/webp';
    else mime = 'image/jpeg';
  }
  return { name: cleanName, type: mime };
}

function pickPhotoOnWeb(): Promise<PickedPhotoAsset | null> {
  return new Promise((resolve, reject) => {
    if (typeof document === 'undefined') {
      resolve(null);
      return;
    }
    const input = document.createElement('input');
    input.type = 'file';
    input.accept = 'image/jpeg,image/png,image/webp';
    input.onchange = () => {
      const file = input.files?.[0];
      if (!file) {
        resolve(null);
        return;
      }
      if (file.size > MAX_PHOTO_BYTES) {
        reject(new Error('Door photo must be 3 MB or smaller.'));
        return;
      }
      if (file.type && !ALLOWED_MIME_TYPES.has(file.type.toLowerCase())) {
        reject(new Error('Please select a JPG, PNG, or WebP photo.'));
        return;
      }
      const previewUri = URL.createObjectURL(file);
      resolve({
        uri: previewUri,
        name: file.name || `door_photo_${Date.now()}.jpg`,
        type: file.type || 'image/jpeg',
        size: file.size,
        webFile: file,
      });
    };
    input.click();
  });
}

export async function pickDoorPhoto(): Promise<PickedPhotoAsset | null> {
  if (Platform.OS === 'web') {
    return pickPhotoOnWeb();
  }

  let pickerModule: {
    requestMediaLibraryPermissionsAsync?: () => Promise<{ granted: boolean }>;
    launchImageLibraryAsync?: (opts: Record<string, unknown>) => Promise<{
      canceled: boolean;
      assets?: { uri: string; mimeType?: string; fileName?: string; fileSize?: number }[];
    }>;
  } | null = null;

  try {
    // Dynamically resolved so builds without native module installed still typecheck cleanly.
    // eslint-disable-next-line @typescript-eslint/no-require-imports
    pickerModule = require('expo-image-picker');
  } catch {
    pickerModule = null;
  }

  if (!pickerModule?.launchImageLibraryAsync) {
    throw new Error(
      'Door photo picker requires an app build with image picker enabled, or upload from tipsycart.in checkout.'
    );
  }

  if (pickerModule.requestMediaLibraryPermissionsAsync) {
    const perm = await pickerModule.requestMediaLibraryPermissionsAsync();
    if (!perm.granted) {
      throw new Error('Gallery permission was denied. You can continue checkout without a photo.');
    }
  }

  const result = await pickerModule.launchImageLibraryAsync({
    mediaTypes: ['images'],
    allowsEditing: true,
    quality: 0.78,
  });

  if (result.canceled || !result.assets?.[0]) {
    return null;
  }

  const asset = result.assets[0];
  if (asset.fileSize && asset.fileSize > MAX_PHOTO_BYTES) {
    throw new Error('Door photo must be 3 MB or smaller.');
  }

  const meta = inferFileMeta(asset.uri, asset.mimeType, asset.fileName);
  return {
    uri: asset.uri,
    name: meta.name,
    type: meta.type,
    size: asset.fileSize,
  };
}

export async function uploadStagedDoorPhoto(
  asset: PickedPhotoAsset,
  options: { replaceToken?: string; authToken?: string } = {}
): Promise<StagedPhotoResult> {
  const formData = new FormData();
  if (asset.webFile) {
    formData.append('photo', asset.webFile, asset.name);
  } else {
    formData.append('photo', {
      uri: asset.uri,
      name: asset.name,
      type: asset.type,
    } as unknown as Blob);
  }
  if (options.replaceToken) {
    formData.append('replace_token', options.replaceToken);
  }

  const headers: Record<string, string> = {
    'Content-Type': 'multipart/form-data',
  };
  if (options.authToken) {
    headers.Authorization = `Token ${options.authToken}`;
  }

  const res = await apiClient.post<{
    success: boolean;
    token?: string;
    preview_url?: string;
    preview_path?: string;
    expires_at?: string;
    error?: string;
  }>('/orders/api/building-photo/stage/', formData, { headers });

  if (!res.data?.success || !res.data.token) {
    throw new Error(res.data?.error || 'Could not upload door photo.');
  }

  const rawPreview = res.data.preview_path || res.data.preview_url || '';
  const previewUrl = rawPreview.startsWith('http')
    ? rawPreview
    : `${API_BASE_URL}${rawPreview}`;

  return {
    token: res.data.token,
    previewUrl,
    expiresAt: res.data.expires_at || '',
  };
}

export async function removeStagedDoorPhoto(
  token: string,
  authToken?: string
): Promise<void> {
  if (!token) return;
  await apiClient.post(
    `/orders/api/building-photo/stage/${encodeURIComponent(token)}/delete/`,
    {},
    authToken
      ? { headers: { Authorization: `Token ${authToken}` } }
      : undefined
  );
}

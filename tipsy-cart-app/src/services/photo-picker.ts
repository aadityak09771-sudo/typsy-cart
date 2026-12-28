import * as ImagePicker from 'expo-image-picker';
import { Platform } from 'react-native';

import { apiClient, API_BASE_URL } from './api';

export type DoorPhotoSource = 'gallery' | 'camera';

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
  serverPreviewUrl: string;
  expiresAt: string;
};

const MAX_PHOTO_BYTES = 3 * 1024 * 1024;
const ALLOWED_MIME_TYPES = new Set([
  'image/jpeg',
  'image/jpg',
  'image/png',
  'image/webp',
]);

function inferFileMeta(
  uri: string,
  explicitMime?: string | null,
  explicitName?: string | null
) {
  let mime = explicitMime?.trim().toLowerCase() || '';
  if (mime === 'image/jpg') {
    mime = 'image/jpeg';
  }

  const rawTail =
    explicitName?.trim() ||
    uri.split('/').pop()?.split('?')[0] ||
    `door_photo_${Date.now()}.jpg`;
  const cleanBase = rawTail.replace(/[^A-Za-z0-9._-]/g, '_') || `door_photo_${Date.now()}`;
  const lower = cleanBase.toLowerCase();

  if (!mime || !ALLOWED_MIME_TYPES.has(mime)) {
    if (lower.endsWith('.png')) mime = 'image/png';
    else if (lower.endsWith('.webp')) mime = 'image/webp';
    else mime = 'image/jpeg';
  }

  const hasValidExt =
    lower.endsWith('.jpg') ||
    lower.endsWith('.jpeg') ||
    lower.endsWith('.png') ||
    lower.endsWith('.webp');
  const ext =
    mime === 'image/png' ? 'png' : mime === 'image/webp' ? 'webp' : 'jpg';
  const name = hasValidExt ? cleanBase : `${cleanBase}.${ext}`;

  return { name, type: mime };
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
      const meta = inferFileMeta(file.name, file.type, file.name);
      resolve({
        uri: previewUri,
        name: meta.name,
        type: meta.type,
        size: file.size,
        webFile: file,
      });
    };
    input.click();
  });
}

async function resolveAssetByteSize(asset: ImagePicker.ImagePickerAsset): Promise<number | undefined> {
  if (typeof asset.fileSize === 'number' && Number.isFinite(asset.fileSize)) {
    return asset.fileSize;
  }
  try {
    const resp = await fetch(asset.uri);
    const blob = await resp.blob();
    return Number.isFinite(blob.size) ? blob.size : undefined;
  } catch {
    return undefined;
  }
}

export async function pickDoorPhoto(
  source: DoorPhotoSource = 'gallery'
): Promise<PickedPhotoAsset | null> {
  if (Platform.OS === 'web') {
    return pickPhotoOnWeb();
  }

  if (source === 'camera') {
    const perm = await ImagePicker.requestCameraPermissionsAsync();
    if (!perm.granted) {
      throw new Error(
        perm.canAskAgain === false
          ? 'Camera permission is disabled in Android Settings. Enable Camera access or pick a photo from Gallery.'
          : 'Camera permission was denied. You can choose Gallery or continue checkout without a photo.'
      );
    }
  } else {
    const perm = await ImagePicker.requestMediaLibraryPermissionsAsync();
    if (!perm.granted) {
      throw new Error(
        perm.canAskAgain === false
          ? 'Photos/Media permission is disabled in Android Settings. Enable access or use Camera.'
          : 'Gallery permission was denied. You can use Camera or continue checkout without a photo.'
      );
    }
  }

  const options: ImagePicker.ImagePickerOptions = {
    mediaTypes: ['images'],
    allowsEditing: true,
    quality: 0.72,
    exif: false,
  };

  const result =
    source === 'camera'
      ? await ImagePicker.launchCameraAsync(options)
      : await ImagePicker.launchImageLibraryAsync(options);

  if (result.canceled || !result.assets?.[0]) {
    return null;
  }

  const asset = result.assets[0];
  const byteSize = await resolveAssetByteSize(asset);
  if (byteSize && byteSize > MAX_PHOTO_BYTES) {
    throw new Error('Door photo must be 3 MB or smaller.');
  }

  const meta = inferFileMeta(asset.uri, asset.mimeType, asset.fileName);
  return {
    uri: asset.uri,
    name: meta.name,
    type: meta.type,
    size: byteSize,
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

  // Use fetch WITHOUT manually overriding Content-Type so Android OkHttp / browser
  // sets the exact `multipart/form-data; boundary=...` header natively.
  const headers: Record<string, string> = {
    Accept: 'application/json',
  };
  if (options.authToken) {
    headers.Authorization = `Token ${options.authToken}`;
  }

  const response = await fetch(`${API_BASE_URL}/orders/api/building-photo/stage/`, {
    method: 'POST',
    headers,
    body: formData,
  });

  const text = await response.text();
  let data: {
    success?: boolean;
    token?: string;
    preview_url?: string;
    preview_path?: string;
    expires_at?: string;
    error?: string;
  } | null = null;
  try {
    data = text ? JSON.parse(text) : null;
  } catch {
    throw new Error(`Could not upload door photo (Server ${response.status}).`);
  }

  if (!response.ok || !data?.success || !data.token) {
    throw new Error(data?.error || `Could not upload door photo (Server ${response.status}).`);
  }

  const rawPreview = data.preview_path || data.preview_url || '';
  const serverPreviewUrl = rawPreview.startsWith('http')
    ? rawPreview
    : `${API_BASE_URL}${rawPreview}`;

  // On native, prefer the local picked file URI for immediate thumbnail preview
  // because the private server preview URL requires Token/Session auth headers.
  return {
    token: data.token,
    previewUrl: Platform.OS === 'web' ? serverPreviewUrl : asset.uri,
    serverPreviewUrl,
    expiresAt: data.expires_at || '',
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

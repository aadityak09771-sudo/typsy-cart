import React, { useState } from 'react';
import {
  ActivityIndicator,
  Pressable,
  ScrollView,
  StyleSheet,
  Text,
  TextInput,
  View,
} from 'react-native';

import {
  formatCoordFixed,
  hasValidCoords,
  KANPUR_AREA_PRESETS,
  KanpurAreaPreset,
  reverseGeocodeLocation,
  tryGetCurrentCoordinates,
} from '@/services/location';
import { parseApiError } from '@/services/api';

export type ResolvedLocationFields = {
  address_line?: string;
  city?: string;
  state?: string;
  pincode?: string;
  display_name?: string;
  areaLabel?: string;
};

type LocationPinControlsProps = {
  latitude: string;
  longitude: string;
  onChangeCoords: (lat: string, lng: string) => void;
  onResolvedAddress: (fields: ResolvedLocationFields) => void;
  disabled?: boolean;
};

export function LocationPinControls({
  latitude,
  longitude,
  onChangeCoords,
  onResolvedAddress,
  disabled = false,
}: LocationPinControlsProps) {
  const [gpsLoading, setGpsLoading] = useState(false);
  const [geoLoading, setGeoLoading] = useState(false);
  const [activePresetId, setActivePresetId] = useState<string | null>(null);
  const [statusMessage, setStatusMessage] = useState('');
  const [statusTone, setStatusTone] = useState<'info' | 'active' | 'error'>('info');
  const [detectedAddress, setDetectedAddress] = useState('');

  const busy = disabled || gpsLoading || geoLoading;
  const pinned = hasValidCoords(latitude, longitude);

  async function runReverseGeocode(
    lat: string,
    lng: string,
    presetFallback?: KanpurAreaPreset
  ) {
    try {
      setGeoLoading(true);
      const res = await reverseGeocodeLocation(lat, lng);
      const addr = res.address;

      if (res.success && res.available && addr) {
        const readableParts = [
          addr.locality,
          addr.area,
          addr.city,
          addr.state,
        ].filter(Boolean);
        const dedupParts = readableParts.filter(
          (p, i) => readableParts.indexOf(p) === i
        );
        let readable = dedupParts.join(', ');
        const pin = addr.pincode || presetFallback?.pincode || '';
        if (pin && readable) {
          readable += ` - ${pin}`;
        }
        const finalText = readable || addr.display_name || addr.address_line || '';
        setDetectedAddress(finalText);
        setStatusTone('active');
        setStatusMessage(
          presetFallback
            ? `Pinned ${presetFallback.name}. Review address details below.`
            : 'Location address detected via reverse geocoding.'
        );
        onResolvedAddress({
          address_line: addr.address_line || presetFallback?.name || '',
          city: addr.city || 'Kanpur',
          state: addr.state || 'Uttar Pradesh',
          pincode: pin,
          display_name: finalText,
          areaLabel: presetFallback?.name,
        });
        return;
      }

      if (presetFallback) {
        setDetectedAddress(`${presetFallback.name}, Kanpur - ${presetFallback.pincode}`);
        setStatusTone('active');
        setStatusMessage(
          `Pinned ${presetFallback.name} coordinates (${lat}, ${lng}).`
        );
        onResolvedAddress({
          address_line: presetFallback.name,
          city: 'Kanpur',
          state: 'Uttar Pradesh',
          pincode: presetFallback.pincode,
          areaLabel: presetFallback.name,
        });
      } else {
        setDetectedAddress('');
        setStatusTone('info');
        setStatusMessage(
          'Coordinates pinned — address details unavailable, please fill in manually.'
        );
      }
    } catch (error) {
      if (presetFallback) {
        setDetectedAddress(`${presetFallback.name}, Kanpur - ${presetFallback.pincode}`);
        setStatusTone('active');
        setStatusMessage(
          `Pinned ${presetFallback.name} (${lat}, ${lng}). Server reverse geocode skipped.`
        );
        onResolvedAddress({
          address_line: presetFallback.name,
          city: 'Kanpur',
          state: 'Uttar Pradesh',
          pincode: presetFallback.pincode,
          areaLabel: presetFallback.name,
        });
      } else {
        const parsed = parseApiError(
          error,
          'Reverse geocoding unavailable — coordinates pinned.'
        );
        setStatusTone('error');
        setStatusMessage(parsed.message);
      }
    } finally {
      setGeoLoading(false);
    }
  }

  async function handleGpsPress() {
    if (busy) {
      return;
    }
    setActivePresetId(null);
    setGpsLoading(true);
    setStatusTone('info');
    setStatusMessage('Fetching current location...');
    try {
      const coords = await tryGetCurrentCoordinates();
      onChangeCoords(coords.latitude, coords.longitude);
      const acc =
        coords.accuracyMeters !== null ? ` (±${coords.accuracyMeters} m)` : '';
      setStatusTone('active');
      setStatusMessage(`GPS detected${acc}. Looking up address...`);
      await runReverseGeocode(coords.latitude, coords.longitude);
    } catch (error) {
      setStatusTone('error');
      setStatusMessage(
        error instanceof Error
          ? error.message
          : 'GPS unavailable. Please choose a Kanpur area below.'
      );
    } finally {
      setGpsLoading(false);
    }
  }

  function handlePresetPress(preset: KanpurAreaPreset) {
    if (busy) {
      return;
    }
    setActivePresetId(preset.id);
    onChangeCoords(preset.latitude, preset.longitude);
    void runReverseGeocode(preset.latitude, preset.longitude, preset);
  }

  function handleLookupFromInputs() {
    if (busy) {
      return;
    }
    if (!hasValidCoords(latitude, longitude)) {
      setStatusTone('error');
      setStatusMessage('Enter valid latitude (-90..90) and longitude (-180..180).');
      return;
    }
    setActivePresetId(null);
    const latFixed = formatCoordFixed(latitude);
    const lngFixed = formatCoordFixed(longitude);
    onChangeCoords(latFixed, lngFixed);
    void runReverseGeocode(latFixed, lngFixed);
  }

  return (
    <View style={styles.container}>
      <Pressable
        style={[styles.gpsButton, busy && styles.disabled]}
        disabled={busy}
        onPress={() => void handleGpsPress()}
      >
        {gpsLoading ? (
          <ActivityIndicator size="small" color="#FFFFFF" />
        ) : (
          <Text style={styles.gpsButtonText}>🎯 Use Current Location (GPS)</Text>
        )}
      </Pressable>

      <Text style={styles.sectionMiniLabel}>
        Quick Pin Kanpur Delivery Zones (10 km check):
      </Text>
      <ScrollView
        horizontal
        showsHorizontalScrollIndicator={false}
        contentContainerStyle={styles.presetRow}
      >
        {KANPUR_AREA_PRESETS.map((preset) => {
          const isSelected = activePresetId === preset.id;
          return (
            <Pressable
              key={preset.id}
              disabled={busy}
              onPress={() => handlePresetPress(preset)}
              style={[styles.presetChip, isSelected && styles.presetChipActive]}
            >
              <Text
                style={[
                  styles.presetChipText,
                  isSelected && styles.presetChipTextActive,
                ]}
              >
                📍 {preset.name}
              </Text>
            </Pressable>
          );
        })}
      </ScrollView>

      <View style={styles.coordRow}>
        <View style={styles.coordCol}>
          <Text style={styles.coordLabel}>Latitude *</Text>
          <TextInput
            style={styles.coordInput}
            value={latitude}
            onChangeText={(val) => {
              setActivePresetId(null);
              onChangeCoords(val, longitude);
            }}
            placeholder="26.483057"
            placeholderTextColor="#A58A98"
            keyboardType="numbers-and-punctuation"
            editable={!busy}
          />
        </View>
        <View style={styles.coordCol}>
          <Text style={styles.coordLabel}>Longitude *</Text>
          <TextInput
            style={styles.coordInput}
            value={longitude}
            onChangeText={(val) => {
              setActivePresetId(null);
              onChangeCoords(latitude, val);
            }}
            placeholder="80.288212"
            placeholderTextColor="#A58A98"
            keyboardType="numbers-and-punctuation"
            editable={!busy}
          />
        </View>
      </View>

      <View style={styles.lookupRow}>
        <Text style={styles.pinBadgeText}>
          {pinned ? `📍 Pin attached (${formatCoordFixed(latitude)}, ${formatCoordFixed(longitude)})` : '⚠️ Pin coordinates required for Kanpur 10 km check'}
        </Text>
        <Pressable
          style={[styles.lookupBtn, busy && styles.disabled]}
          disabled={busy}
          onPress={handleLookupFromInputs}
        >
          {geoLoading ? (
            <ActivityIndicator size="small" color="#C21868" />
          ) : (
            <Text style={styles.lookupBtnText}>Lookup Address</Text>
          )}
        </Pressable>
      </View>

      {!!statusMessage && (
        <Text
          style={[
            styles.statusText,
            statusTone === 'error' && styles.statusError,
            statusTone === 'active' && styles.statusActive,
          ]}
        >
          {statusMessage}
        </Text>
      )}

      {!!detectedAddress && (
        <View style={styles.detectedBox}>
          <Text style={styles.detectedLabel}>Detected Address:</Text>
          <Text style={styles.detectedValue}>{detectedAddress}</Text>
        </View>
      )}
    </View>
  );
}

const styles = StyleSheet.create({
  container: {
    backgroundColor: '#FFF0F6',
    borderWidth: 1,
    borderColor: '#F3D1E2',
    borderRadius: 14,
    padding: 12,
    marginTop: 10,
  },
  gpsButton: {
    backgroundColor: '#C21868',
    borderRadius: 11,
    paddingVertical: 11,
    paddingHorizontal: 14,
    alignItems: 'center',
  },
  gpsButtonText: {
    color: '#FFFFFF',
    fontSize: 13,
    fontWeight: '800',
  },
  disabled: {
    opacity: 0.6,
  },
  sectionMiniLabel: {
    fontSize: 11.5,
    fontWeight: '800',
    color: '#6B485C',
    marginTop: 10,
    marginBottom: 6,
  },
  presetRow: {
    gap: 7,
    paddingBottom: 4,
  },
  presetChip: {
    backgroundColor: '#FFFFFF',
    borderWidth: 1,
    borderColor: '#E8C9D8',
    borderRadius: 999,
    paddingHorizontal: 11,
    paddingVertical: 6,
  },
  presetChipActive: {
    backgroundColor: '#FCE4EF',
    borderColor: '#C21868',
  },
  presetChipText: {
    fontSize: 11.5,
    fontWeight: '700',
    color: '#513347',
  },
  presetChipTextActive: {
    color: '#A51655',
    fontWeight: '800',
  },
  coordRow: {
    flexDirection: 'row',
    gap: 10,
    marginTop: 8,
  },
  coordCol: {
    flex: 1,
  },
  coordLabel: {
    fontSize: 11,
    fontWeight: '800',
    color: '#6B485C',
    marginBottom: 4,
  },
  coordInput: {
    backgroundColor: '#FFFFFF',
    borderWidth: 1,
    borderColor: '#E9D4E0',
    borderRadius: 10,
    paddingHorizontal: 10,
    paddingVertical: 8,
    fontSize: 12.5,
    color: '#351B2A',
  },
  lookupRow: {
    flexDirection: 'row',
    alignItems: 'center',
    justifyContent: 'space-between',
    gap: 8,
    marginTop: 8,
  },
  pinBadgeText: {
    flex: 1,
    fontSize: 11,
    fontWeight: '700',
    color: '#6B485C',
  },
  lookupBtn: {
    backgroundColor: '#FFFFFF',
    borderWidth: 1,
    borderColor: '#E3B8CE',
    borderRadius: 9,
    paddingHorizontal: 10,
    paddingVertical: 6,
  },
  lookupBtnText: {
    fontSize: 11.5,
    fontWeight: '800',
    color: '#C21868',
  },
  statusText: {
    marginTop: 7,
    fontSize: 11.5,
    color: '#513347',
    fontWeight: '600',
  },
  statusError: {
    color: '#B91C1C',
  },
  statusActive: {
    color: '#0F766E',
  },
  detectedBox: {
    marginTop: 8,
    backgroundColor: '#ECFDF5',
    borderWidth: 1,
    borderColor: '#A7F3D0',
    borderRadius: 10,
    padding: 9,
  },
  detectedLabel: {
    fontSize: 10.5,
    fontWeight: '800',
    color: '#065F46',
    textTransform: 'uppercase',
  },
  detectedValue: {
    fontSize: 12,
    color: '#064E3B',
    marginTop: 2,
    fontWeight: '600',
  },
});

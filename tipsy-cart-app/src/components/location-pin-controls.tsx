import React, { useEffect, useRef, useState } from 'react';
import {
  ActivityIndicator,
  Linking,
  Pressable,
  ScrollView,
  StyleSheet,
  Text,
  TextInput,
  View,
} from 'react-native';

import { parseApiError } from '@/services/api';
import {
  calculateDistanceKmToStore,
  estimateRoadDistanceKm,
  fetchLocationConfig,
  formatCoordFixed,
  getKanpurAreaPresets,
  hasValidCoords,
  KanpurAreaPreset,
  LocationGpsError,
  reverseGeocodeLocation,
  STORE_COORDS,
  tryDeviceReverseGeocode,
  tryGetCurrentCoordinates,
} from '@/services/location';

export type ResolvedLocationFields = {
  address_line?: string;
  locality?: string;
  city?: string;
  state?: string;
  pincode?: string;
  display_name?: string;
  areaLabel?: string;
  overwriteEmptyFields?: boolean;
  fromPreset?: boolean;
  explicitLookup?: boolean;
  pincodeMissing?: boolean;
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
  const [statusTone, setStatusTone] = useState<'info' | 'warn' | 'active' | 'error'>('info');
  const [permissionPermanentlyDenied, setPermissionPermanentlyDenied] = useState(false);
  const [detectedAddress, setDetectedAddress] = useState('');
  const [presets, setPresets] = useState<KanpurAreaPreset[]>(() => getKanpurAreaPresets());
  const [serverDistanceKm, setServerDistanceKm] = useState<number | null>(null);
  const [serverRoadKm, setServerRoadKm] = useState<number | null>(null);
  const [areaQuery, setAreaQuery] = useState('');
  const reverseGeocodeSeqRef = useRef(0);

  useEffect(() => {
    let mounted = true;
    void fetchLocationConfig().then((cfg) => {
      if (mounted && cfg.localities.length > 0) {
        setPresets(cfg.localities);
      }
    });
    return () => {
      mounted = false;
    };
  }, []);

  const busy = disabled || gpsLoading || geoLoading;
  const pinned = hasValidCoords(latitude, longitude);
  const localDistKm = pinned ? calculateDistanceKmToStore(latitude, longitude) : null;
  const distanceKm = serverDistanceKm !== null ? serverDistanceKm : localDistKm;
  const estRoadKm =
    serverRoadKm !== null ? serverRoadKm : estimateRoadDistanceKm(distanceKm);
  const outsideRadius =
    distanceKm !== null && distanceKm > STORE_COORDS.radiusKm;

  async function runReverseGeocode(
    lat: string,
    lng: string,
    presetFallback?: KanpurAreaPreset
  ) {
    const reqId = ++reverseGeocodeSeqRef.current;
    try {
      setGeoLoading(true);
      let resolved: ResolvedLocationFields | null = null;
      let serverDisplay = '';

      try {
        const res = await reverseGeocodeLocation(lat, lng);
        if (reqId !== reverseGeocodeSeqRef.current) {
          return;
        }
        if (typeof res.store_distance?.straight_line_distance_km === 'number') {
          setServerDistanceKm(res.store_distance.straight_line_distance_km);
          setServerRoadKm(res.store_distance.estimated_road_distance_km ?? null);
        }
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
          const verifiedPin = addr.pincode || '';
          if (verifiedPin && readable) {
            readable += ` - ${verifiedPin}`;
          }
          serverDisplay = readable || addr.display_name || addr.address_line || '';
          resolved = {
            address_line: addr.address_line || '',
            locality: addr.locality || '',
            city: addr.city || 'Kanpur',
            state: addr.state || 'Uttar Pradesh',
            pincode: verifiedPin,
            display_name: serverDisplay,
            areaLabel: presetFallback?.name || addr.locality || '',
            overwriteEmptyFields: Boolean(presetFallback),
          };
        }
      } catch {
        resolved = null;
      }

      if (!resolved && !presetFallback) {
        const deviceAddr = await tryDeviceReverseGeocode(lat, lng);
        if (reqId !== reverseGeocodeSeqRef.current) {
          return;
        }
        if (deviceAddr && (deviceAddr.city || deviceAddr.address_line || deviceAddr.pincode)) {
          serverDisplay = deviceAddr.display_name || deviceAddr.address_line;
          resolved = {
            address_line: deviceAddr.address_line,
            locality: deviceAddr.locality,
            city: deviceAddr.city || 'Kanpur',
            state: deviceAddr.state || 'Uttar Pradesh',
            pincode: deviceAddr.pincode,
            display_name: serverDisplay,
            overwriteEmptyFields: false,
          };
        }
      }

      if (reqId !== reverseGeocodeSeqRef.current) {
        return;
      }

      if (resolved) {
        // For verified Kanpur Quick-Pin presets, never let noisy ward-border Nominatim postcodes
        // override the verified preset PIN or discard the selected locality identity.
        const useVerifiedPresetPin =
          Boolean(presetFallback?.pincode) && presetFallback?.verified !== false;
        const pinToUse = useVerifiedPresetPin
          ? presetFallback!.pincode
          : resolved.pincode || presetFallback?.pincode || '';
        const presetLabel = (presetFallback?.area || presetFallback?.name || '').trim();
        const resolvedLine = (resolved.address_line || '').trim();
        const combinedLine =
          presetFallback && presetLabel
            ? resolvedLine &&
              !resolvedLine.toLowerCase().includes(presetFallback.name.toLowerCase()) &&
              !resolvedLine.toLowerCase().includes(presetLabel.toLowerCase())
              ? `${presetLabel}, ${resolvedLine}`.slice(0, 220)
              : resolvedLine || presetLabel
            : resolvedLine;
        const finalResolved: ResolvedLocationFields = {
          ...resolved,
          address_line: combinedLine,
          locality: presetFallback?.name || resolved.locality || '',
          areaLabel: presetFallback?.area || presetFallback?.name || resolved.areaLabel || '',
          pincode: pinToUse,
          display_name:
            presetFallback && presetFallback.name
              ? `${presetFallback.name}, Kanpur${pinToUse ? ` - ${pinToUse}` : ''}`
              : resolved.display_name,
          overwriteEmptyFields: Boolean(presetFallback),
          fromPreset: Boolean(presetFallback),
          explicitLookup: true,
          pincodeMissing: !pinToUse,
        };
        const dist = calculateDistanceKmToStore(lat, lng);
        const distNote =
          dist !== null ? ` (${dist} km straight-line from Geeta Nagar store)` : '';
        setDetectedAddress(finalResolved.display_name || finalResolved.address_line || '');
        if (dist !== null && dist > STORE_COORDS.radiusKm) {
          setStatusTone('warn');
          setStatusMessage(
            `Detected location is ${dist} km away (outside ${STORE_COORDS.radiusKm} km Kanpur delivery limit).`
          );
        } else {
          setStatusTone('active');
          setStatusMessage(
            presetFallback
              ? `Selected ${presetFallback.name}${pinToUse ? ` • PIN ${pinToUse}` : ''}${distNote}. Review & confirm below.`
              : pinToUse
                ? `Location address & PIN ${pinToUse} detected${distNote}.`
                : `Address detected${distNote}. PIN not returned by map lookup — please enter your 6-digit Kanpur PIN below.`
          );
        }
        onResolvedAddress(finalResolved);
        return;
      }

      if (presetFallback) {
        const fallbackDisplay = `${presetFallback.name}, Kanpur - ${presetFallback.pincode}`;
        setDetectedAddress(fallbackDisplay);
        setStatusTone('active');
        setStatusMessage(
          `Selected ${presetFallback.name} • PIN ${presetFallback.pincode} (${lat}, ${lng}).`
        );
        onResolvedAddress({
          address_line: presetFallback.area || presetFallback.name,
          locality: presetFallback.name,
          city: 'Kanpur',
          state: 'Uttar Pradesh',
          pincode: presetFallback.pincode,
          display_name: fallbackDisplay,
          areaLabel: presetFallback.name,
          overwriteEmptyFields: true,
          fromPreset: true,
          explicitLookup: true,
          pincodeMissing: !presetFallback.pincode,
        });
      } else {
        setDetectedAddress('');
        setStatusTone('info');
        setStatusMessage(
          'GPS coordinates captured — address lookup unavailable, please enter address & 6-digit PIN manually below.'
        );
        onResolvedAddress({
          address_line: '',
          pincode: '',
          overwriteEmptyFields: false,
          fromPreset: false,
          explicitLookup: true,
          pincodeMissing: true,
        });
      }
    } catch (error) {
      if (reqId !== reverseGeocodeSeqRef.current) {
        return;
      }
      const parsed = parseApiError(
        error,
        'Reverse geocoding unavailable — coordinates pinned.'
      );
      setStatusTone('error');
      setStatusMessage(parsed.message);
    } finally {
      if (reqId === reverseGeocodeSeqRef.current) {
        setGeoLoading(false);
      }
    }
  }

  async function handleGpsPress() {
    if (busy) {
      return;
    }
    setServerDistanceKm(null);
    setServerRoadKm(null);
    setActivePresetId(null);
    setPermissionPermanentlyDenied(false);
    setGpsLoading(true);
    setStatusTone('info');
    setStatusMessage('Requesting device GPS...');
    try {
      const coords = await tryGetCurrentCoordinates();
      onChangeCoords(coords.latitude, coords.longitude);
      const acc =
        coords.accuracyMeters !== null ? ` (±${coords.accuracyMeters} m)` : '';
      if (coords.isLowAccuracy) {
        setStatusTone('warn');
        setStatusMessage(
          `Approximate GPS accuracy${acc}. Checking address — retry outdoors or verify your Kanpur address & PIN manually below.`
        );
      } else {
        setStatusTone('active');
        setStatusMessage(`Precise GPS locked${acc}. Looking up street & PIN...`);
      }
      await runReverseGeocode(coords.latitude, coords.longitude);
    } catch (error) {
      setStatusTone('error');
      if (
        error instanceof LocationGpsError &&
        error.code === 'PERMISSION_PERMANENTLY_DENIED'
      ) {
        setPermissionPermanentlyDenied(true);
      }
      setStatusMessage(
        error instanceof Error
          ? error.message
          : 'GPS unavailable. Please select a Kanpur area or enter your Kanpur address manually below.'
      );
    } finally {
      setGpsLoading(false);
    }
  }

  function handlePresetPress(preset: KanpurAreaPreset) {
    if (busy) {
      return;
    }
    setServerDistanceKm(null);
    setServerRoadKm(null);
    setActivePresetId(preset.id);
    onChangeCoords(preset.latitude, preset.longitude);
    const immediateDisplay = `${preset.name}, Kanpur${preset.pincode ? ` - ${preset.pincode}` : ''}`;
    setDetectedAddress(immediateDisplay);
    setStatusTone('active');
    setStatusMessage(
      `Selected ${preset.name}${preset.pincode ? ` • PIN ${preset.pincode}` : ''}. Verifying street & store distance...`
    );
    onResolvedAddress({
      address_line: preset.area || preset.name,
      locality: preset.name,
      city: 'Kanpur',
      state: 'Uttar Pradesh',
      pincode: preset.pincode,
      display_name: immediateDisplay,
      areaLabel: preset.name,
      overwriteEmptyFields: true,
      fromPreset: true,
      explicitLookup: true,
      pincodeMissing: !preset.pincode,
    });
    void runReverseGeocode(preset.latitude, preset.longitude, preset);
  }

  const normalizedAreaQuery = areaQuery.trim().toLowerCase();
  const filteredPresets = normalizedAreaQuery
    ? presets.filter((preset) => {
        const haystack = [
          preset.name,
          preset.area || '',
          preset.pincode,
          preset.keywords || '',
        ]
          .join(' ')
          .toLowerCase();
        return haystack.includes(normalizedAreaQuery);
      })
    : presets;

  function handleLookupFromInputs() {
    if (busy) {
      return;
    }
    if (!hasValidCoords(latitude, longitude)) {
      setStatusTone('error');
      setStatusMessage('Enter valid latitude (-90..90) and longitude (-180..180).');
      return;
    }
    setServerDistanceKm(null);
    setServerRoadKm(null);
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
          <Text style={styles.gpsButtonText}>🎯 Use Current Location (High-Accuracy GPS)</Text>
        )}
      </Pressable>

      {distanceKm !== null ? (
        <View
          style={[
            styles.distanceBadgeBar,
            outsideRadius && styles.distanceBadgeBarOut,
          ]}
        >
          <Text
            style={[
              styles.distanceBadgeText,
              outsideRadius && styles.distanceBadgeTextOut,
            ]}
          >
            {outsideRadius
              ? `⚠️ ${distanceKm} km straight-line${estRoadKm !== null ? ` (~${estRoadKm} km est. road)` : ''} from Geeta Nagar Store (Max ${STORE_COORDS.radiusKm} km)`
              : `✓ ${distanceKm} km straight-line${estRoadKm !== null ? ` (~${estRoadKm} km est. road)` : ''} from Geeta Nagar Store • Serviceable`}
          </Text>
        </View>
      ) : null}

      <Text style={styles.sectionMiniLabel}>
        Quick Pin Kanpur Areas (10 km radius):
      </Text>
      <TextInput
        style={styles.presetSearchInput}
        value={areaQuery}
        onChangeText={setAreaQuery}
        placeholder="Filter Kanpur area or PIN (e.g. Swaroop, 208025)"
        placeholderTextColor="#94A3B8"
        autoCorrect={false}
        editable={!disabled}
      />
      {filteredPresets.length > 0 ? (
        <ScrollView
          horizontal
          showsHorizontalScrollIndicator={false}
          keyboardShouldPersistTaps="handled"
          contentContainerStyle={styles.presetRow}
        >
          {filteredPresets.map((preset) => {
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
                  {preset.pincode ? ` (${preset.pincode})` : ''}
                </Text>
              </Pressable>
            );
          })}
        </ScrollView>
      ) : (
        <Text style={styles.noPresetText}>
          No matching area preset — enter your address &amp; 6-digit Kanpur PIN manually below.
        </Text>
      )}

      <View style={styles.coordRow}>
        <View style={styles.coordCol}>
          <Text style={styles.coordLabel}>Latitude *</Text>
          <TextInput
            style={styles.coordInput}
            value={latitude}
            onChangeText={(val) => {
              setServerDistanceKm(null);
    setServerRoadKm(null);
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
              setServerDistanceKm(null);
    setServerRoadKm(null);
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
          {pinned
            ? `📍 GPS: ${formatCoordFixed(latitude)}, ${formatCoordFixed(longitude)}`
            : 'ℹ️ Optional GPS coords (or use 208xxx Kanpur PIN manually)'}
        </Text>
        <Pressable
          style={[styles.lookupBtn, busy && styles.disabled]}
          disabled={busy}
          onPress={handleLookupFromInputs}
        >
          {geoLoading ? (
            <ActivityIndicator size="small" color="#0F2544" />
          ) : (
            <Text style={styles.lookupBtnText}>Lookup Address</Text>
          )}
        </Pressable>
      </View>

      {!!statusMessage && (
        <View style={styles.statusWrap}>
          <Text
            style={[
              styles.statusText,
              statusTone === 'error' && styles.statusError,
              statusTone === 'warn' && styles.statusWarn,
              statusTone === 'active' && styles.statusActive,
            ]}
          >
            {statusMessage}
          </Text>
          {permissionPermanentlyDenied ? (
            <Pressable
              style={styles.settingsBtn}
              onPress={() => void Linking.openSettings()}
            >
              <Text style={styles.settingsBtnText}>Open App Settings</Text>
            </Pressable>
          ) : null}
        </View>
      )}

      {!!detectedAddress && (
        <View style={styles.detectedBox}>
          <Text style={styles.detectedLabel}>Detected Area / Street:</Text>
          <Text style={styles.detectedValue}>{detectedAddress}</Text>
        </View>
      )}
    </View>
  );
}

const styles = StyleSheet.create({
  container: {
    backgroundColor: '#FFF7ED',
    borderWidth: 1,
    borderColor: '#F3D1E2',
    borderRadius: 14,
    padding: 12,
    marginTop: 10,
  },
  gpsButton: {
    backgroundColor: '#0F2544',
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
  distanceBadgeBar: {
    marginTop: 8,
    borderRadius: 10,
    backgroundColor: '#ECFDF5',
    borderWidth: 1,
    borderColor: '#A7F3D0',
    paddingHorizontal: 10,
    paddingVertical: 7,
  },
  distanceBadgeBarOut: {
    backgroundColor: '#FEF2F2',
    borderColor: '#FECACA',
  },
  distanceBadgeText: {
    fontSize: 11,
    fontWeight: '800',
    color: '#065F46',
    textAlign: 'center',
  },
  distanceBadgeTextOut: {
    color: '#991B1B',
  },
  sectionMiniLabel: {
    fontSize: 11.5,
    fontWeight: '800',
    color: '#6B485C',
    marginTop: 10,
    marginBottom: 6,
  },
  presetSearchInput: {
    backgroundColor: '#FFFFFF',
    borderWidth: 1,
    borderColor: '#E2E8F0',
    borderRadius: 10,
    paddingHorizontal: 10,
    paddingVertical: 7,
    fontSize: 12.5,
    color: '#0F2544',
    marginBottom: 8,
  },
  noPresetText: {
    fontSize: 11.5,
    color: '#64748B',
    fontWeight: '600',
    marginBottom: 4,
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
    borderColor: '#0F2544',
  },
  presetChipText: {
    fontSize: 11.5,
    fontWeight: '700',
    color: '#1E293B',
  },
  presetChipTextActive: {
    color: '#0F2544',
    fontWeight: '800',
  },
  coordRow: {
    flexDirection: 'row',
    flexWrap: 'wrap',
    gap: 10,
    marginTop: 8,
  },
  coordCol: {
    flex: 1,
    minWidth: 115,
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
    borderColor: '#E2E8F0',
    borderRadius: 10,
    paddingHorizontal: 10,
    paddingVertical: 8,
    fontSize: 12.5,
    color: '#0F2544',
  },
  lookupRow: {
    flexDirection: 'row',
    flexWrap: 'wrap',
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
    color: '#0F2544',
  },
  statusWrap: {
    marginTop: 7,
    gap: 6,
  },
  statusText: {
    fontSize: 11.5,
    color: '#1E293B',
    fontWeight: '600',
  },
  settingsBtn: {
    alignSelf: 'flex-start',
    backgroundColor: '#0F2544',
    paddingHorizontal: 12,
    paddingVertical: 6,
    borderRadius: 8,
  },
  settingsBtnText: {
    color: '#FFFFFF',
    fontSize: 11.5,
    fontWeight: '800',
  },
  statusError: {
    color: '#B91C1C',
  },
  statusWarn: {
    color: '#B45309',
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

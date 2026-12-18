import React, { useMemo, useRef, useState } from 'react';
import {
  ActivityIndicator,
  Image,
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
  formatCoordFixed,
  hasValidCoords,
  KANPUR_AREA_PRESETS,
  KanpurAreaPreset,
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
};

type LocationPinControlsProps = {
  latitude: string;
  longitude: string;
  onChangeCoords: (lat: string, lng: string) => void;
  onResolvedAddress: (fields: ResolvedLocationFields) => void;
  disabled?: boolean;
};

const TILE_SIZE = 256;
const MAP_HEIGHT = 200;

function latLngToWorld(lat: number, lng: number, zoom: number) {
  const n = Math.pow(2, zoom);
  const clampedLat = Math.max(-85, Math.min(85, lat));
  const latRad = (clampedLat * Math.PI) / 180;
  const x = ((lng + 180) / 360) * n * TILE_SIZE;
  const y =
    ((1 - Math.log(Math.tan(latRad) + 1 / Math.cos(latRad)) / Math.PI) / 2) *
    n *
    TILE_SIZE;
  return { x, y };
}

function worldToLatLng(x: number, y: number, zoom: number) {
  const n = Math.pow(2, zoom);
  const lng = (x / (n * TILE_SIZE)) * 360 - 180;
  const expArg = Math.PI - (2 * Math.PI * y) / (n * TILE_SIZE);
  const lat = (180 / Math.PI) * Math.atan(0.5 * (Math.exp(expArg) - Math.exp(-expArg)));
  return {
    lat: Math.max(-85, Math.min(85, lat)),
    lng: Math.max(-180, Math.min(180, lng)),
  };
}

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
  const [detectedAddress, setDetectedAddress] = useState('');
  const [mapZoom, setMapZoom] = useState(15);
  const [mapWidth, setMapWidth] = useState(300);
  const [dragDelta, setDragDelta] = useState({ dx: 0, dy: 0 });
  const [dragOrigin, setDragOrigin] = useState<{ x: number; y: number } | null>(null);
  const mapRevGeoTimerRef = useRef<ReturnType<typeof setTimeout> | null>(null);

  const busy = disabled || gpsLoading || geoLoading;
  const pinned = hasValidCoords(latitude, longitude);
  const centerLat = pinned ? Number(latitude) : STORE_COORDS.latitude;
  const centerLng = pinned ? Number(longitude) : STORE_COORDS.longitude;
  const distanceKm = pinned ? calculateDistanceKmToStore(latitude, longitude) : null;
  const outsideRadius =
    distanceKm !== null && distanceKm > STORE_COORDS.radiusKm;

  async function runReverseGeocode(
    lat: string,
    lng: string,
    presetFallback?: KanpurAreaPreset
  ) {
    try {
      setGeoLoading(true);
      let resolved: ResolvedLocationFields | null = null;
      let serverDisplay = '';

      try {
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
            overwriteEmptyFields: true,
          };
        }
      } catch {
        resolved = null;
      }

      if (!resolved && !presetFallback) {
        const deviceAddr = await tryDeviceReverseGeocode(lat, lng);
        if (deviceAddr && (deviceAddr.city || deviceAddr.address_line || deviceAddr.pincode)) {
          serverDisplay = deviceAddr.display_name || deviceAddr.address_line;
          resolved = {
            address_line: deviceAddr.address_line,
            locality: deviceAddr.locality,
            city: deviceAddr.city || 'Kanpur',
            state: deviceAddr.state || 'Uttar Pradesh',
            pincode: deviceAddr.pincode,
            display_name: serverDisplay,
            overwriteEmptyFields: true,
          };
        }
      }

      if (resolved) {
        const pinToUse = resolved.pincode || presetFallback?.pincode || '';
        const finalResolved: ResolvedLocationFields = {
          ...resolved,
          address_line: resolved.address_line || presetFallback?.name || '',
          pincode: pinToUse,
          overwriteEmptyFields: true,
        };
        const dist = calculateDistanceKmToStore(lat, lng);
        const distNote =
          dist !== null ? ` (${dist} km from Geeta Nagar store)` : '';
        setDetectedAddress(finalResolved.display_name || finalResolved.address_line || '');
        if (dist !== null && dist > STORE_COORDS.radiusKm) {
          setStatusTone('warn');
          setStatusMessage(
            `Pinned location is ${dist} km away (outside ${STORE_COORDS.radiusKm} km Kanpur delivery limit).`
          );
        } else {
          setStatusTone('active');
          setStatusMessage(
            presetFallback
              ? `Pinned ${presetFallback.name}${distNote}. Review & edit PIN or address below.`
              : pinToUse
                ? `Location address & PIN ${pinToUse} detected${distNote}.`
                : `Address detected${distNote}. Please verify or enter your 6-digit PIN code below.`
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
          `Pinned ${presetFallback.name} (${lat}, ${lng}).`
        );
        onResolvedAddress({
          address_line: presetFallback.name,
          locality: presetFallback.name,
          city: 'Kanpur',
          state: 'Uttar Pradesh',
          pincode: presetFallback.pincode,
          display_name: fallbackDisplay,
          areaLabel: presetFallback.name,
          overwriteEmptyFields: true,
        });
      } else {
        setDetectedAddress('');
        setStatusTone('info');
        setStatusMessage(
          'Coordinates pinned — address lookup unavailable, please enter address & 6-digit PIN manually below.'
        );
        onResolvedAddress({
          address_line: '',
          pincode: '',
          overwriteEmptyFields: true,
        });
      }
    } catch (error) {
      const parsed = parseApiError(
        error,
        'Reverse geocoding unavailable — coordinates pinned.'
      );
      setStatusTone('error');
      setStatusMessage(parsed.message);
    } finally {
      setGeoLoading(false);
    }
  }

  function commitMapPin(newLat: number, newLng: number) {
    const latFixed = newLat.toFixed(6);
    const lngFixed = newLng.toFixed(6);
    setActivePresetId(null);
    onChangeCoords(latFixed, lngFixed);
    if (mapRevGeoTimerRef.current) {
      clearTimeout(mapRevGeoTimerRef.current);
    }
    mapRevGeoTimerRef.current = setTimeout(() => {
      void runReverseGeocode(latFixed, lngFixed);
    }, 300);
  }

  function handleMapTouchStart(pageX: number, pageY: number) {
    if (busy) {
      return;
    }
    setDragOrigin({ x: pageX, y: pageY });
    setDragDelta({ dx: 0, dy: 0 });
  }

  function handleMapTouchMove(pageX: number, pageY: number) {
    if (busy || !dragOrigin) {
      return;
    }
    setDragDelta({ dx: pageX - dragOrigin.x, dy: pageY - dragOrigin.y });
  }

  function handleMapTouchEnd(pageX: number, pageY: number, locationX: number, locationY: number) {
    const dx = dragOrigin ? pageX - dragOrigin.x : 0;
    const dy = dragOrigin ? pageY - dragOrigin.y : 0;
    setDragOrigin(null);
    setDragDelta({ dx: 0, dy: 0 });
    if (busy) {
      return;
    }
    const worldCenter = latLngToWorld(centerLat, centerLng, mapZoom);

    if (Math.abs(dx) < 5 && Math.abs(dy) < 5) {
      const tapX = locationX - mapWidth / 2;
      const tapY = locationY - MAP_HEIGHT / 2;
      const nextPos = worldToLatLng(worldCenter.x + tapX, worldCenter.y + tapY, mapZoom);
      commitMapPin(nextPos.lat, nextPos.lng);
      return;
    }

    const nextCenter = worldToLatLng(worldCenter.x - dx, worldCenter.y - dy, mapZoom);
    commitMapPin(nextCenter.lat, nextCenter.lng);
  }

  const mapTiles = useMemo(() => {
    const worldCenter = latLngToWorld(centerLat, centerLng, mapZoom);
    const centerTileX = Math.floor(worldCenter.x / TILE_SIZE);
    const centerTileY = Math.floor(worldCenter.y / TILE_SIZE);
    const subX = worldCenter.x - centerTileX * TILE_SIZE;
    const subY = worldCenter.y - centerTileY * TILE_SIZE;
    const maxTile = Math.pow(2, mapZoom) - 1;

    const tiles: { key: string; uri: string; left: number; top: number }[] = [];
    for (let dyTile = -1; dyTile <= 1; dyTile++) {
      for (let dxTile = -1; dxTile <= 1; dxTile++) {
        const tx = centerTileX + dxTile;
        const ty = centerTileY + dyTile;
        if (ty < 0 || ty > maxTile) continue;
        const wrappedX = ((tx % (maxTile + 1)) + (maxTile + 1)) % (maxTile + 1);
        const left = mapWidth / 2 - subX + dxTile * TILE_SIZE + dragDelta.dx;
        const top = MAP_HEIGHT / 2 - subY + dyTile * TILE_SIZE + dragDelta.dy;
        tiles.push({
          key: `${mapZoom}-${wrappedX}-${ty}`,
          uri: `https://tile.openstreetmap.org/${mapZoom}/${wrappedX}/${ty}.png`,
          left,
          top,
        });
      }
    }

    const storeWorld = latLngToWorld(
      STORE_COORDS.latitude,
      STORE_COORDS.longitude,
      mapZoom
    );
    const storeLeft = mapWidth / 2 + (storeWorld.x - worldCenter.x) + dragDelta.dx;
    const storeTop = MAP_HEIGHT / 2 + (storeWorld.y - worldCenter.y) + dragDelta.dy;

    return { tiles, storeLeft, storeTop };
  }, [centerLat, centerLng, mapZoom, mapWidth, dragDelta.dx, dragDelta.dy]);

  async function handleGpsPress() {
    if (busy) {
      return;
    }
    setActivePresetId(null);
    setGpsLoading(true);
    setStatusTone('info');
    setStatusMessage('Requesting high-accuracy device GPS...');
    try {
      const coords = await tryGetCurrentCoordinates();
      onChangeCoords(coords.latitude, coords.longitude);
      const acc =
        coords.accuracyMeters !== null ? ` (±${coords.accuracyMeters} m)` : '';
      if (coords.isLowAccuracy) {
        setStatusTone('warn');
        setStatusMessage(
          `Low GPS accuracy${acc}. Checking address — please verify pin on the map.`
        );
      } else {
        setStatusTone('active');
        setStatusMessage(`Fresh GPS locked${acc}. Looking up street & PIN...`);
      }
      await runReverseGeocode(coords.latitude, coords.longitude);
    } catch (error) {
      setStatusTone('error');
      setStatusMessage(
        error instanceof Error
          ? error.message
          : 'GPS unavailable. Please tap the map or select a Kanpur area below.'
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
          <Text style={styles.gpsButtonText}>🎯 Use Current Location (High-Accuracy GPS)</Text>
        )}
      </Pressable>

      {/* Interactive OSM Map Pin Picker */}
      <View style={styles.mapFrame}>
        <View
          style={styles.mapViewport}
          onLayout={(e) => setMapWidth(e.nativeEvent.layout.width)}
          onStartShouldSetResponder={() => !busy}
          onMoveShouldSetResponder={() => !busy}
          onResponderTerminationRequest={() => false}
          onResponderGrant={(e) =>
            handleMapTouchStart(e.nativeEvent.pageX, e.nativeEvent.pageY)
          }
          onResponderMove={(e) =>
            handleMapTouchMove(e.nativeEvent.pageX, e.nativeEvent.pageY)
          }
          onResponderRelease={(e) =>
            handleMapTouchEnd(
              e.nativeEvent.pageX,
              e.nativeEvent.pageY,
              e.nativeEvent.locationX,
              e.nativeEvent.locationY
            )
          }
          onResponderTerminate={() => {
            setDragOrigin(null);
            setDragDelta({ dx: 0, dy: 0 });
          }}
        >
          {mapTiles.tiles.map((t) => (
            <Image
              key={t.key}
              source={{ uri: t.uri }}
              style={[
                styles.mapTile,
                { left: t.left, top: t.top, width: TILE_SIZE, height: TILE_SIZE },
              ]}
              resizeMode="cover"
            />
          ))}

          {/* Geeta Nagar Store Marker */}
          <View
            pointerEvents="none"
            style={[
              styles.storePinWrap,
              { left: mapTiles.storeLeft - 14, top: mapTiles.storeTop - 14 },
            ]}
          >
            <Text style={styles.storePinEmoji}>🏪</Text>
          </View>

          {/* Center Customer Pin */}
          <View pointerEvents="none" style={styles.centerPinOverlay}>
            <View style={styles.centerPinBubble}>
              <Text style={styles.centerPinEmoji}>📍</Text>
            </View>
            <View style={styles.centerPinShadow} />
          </View>
        </View>

        {/* Map Controls */}
        <View style={styles.mapControlsCol}>
          <Pressable
            style={styles.mapCtrlBtn}
            onPress={() => setMapZoom((z) => Math.min(17, z + 1))}
            accessibilityLabel="Zoom in map"
          >
            <Text style={styles.mapCtrlText}>+</Text>
          </Pressable>
          <Pressable
            style={styles.mapCtrlBtn}
            onPress={() => setMapZoom((z) => Math.max(12, z - 1))}
            accessibilityLabel="Zoom out map"
          >
            <Text style={styles.mapCtrlText}>−</Text>
          </Pressable>
          <Pressable
            style={styles.mapCtrlBtn}
            onPress={() =>
              commitMapPin(STORE_COORDS.latitude, STORE_COORDS.longitude)
            }
            accessibilityLabel="Recenter to Geeta Nagar store"
          >
            <Text style={styles.mapCtrlStoreText}>🏪</Text>
          </Pressable>
        </View>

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
            {distanceKm !== null
              ? outsideRadius
                ? `⚠️ ${distanceKm} km from Geeta Nagar Store (Max ${STORE_COORDS.radiusKm} km)`
                : `✓ ${distanceKm} km from Geeta Nagar Store • Serviceable`
              : 'Tap or drag map to drop your exact delivery pin'}
          </Text>
        </View>
      </View>

      <Text style={styles.sectionMiniLabel}>
        Quick Pin Kanpur Areas (10 km radius):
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
          {pinned
            ? `📍 Pin: ${formatCoordFixed(latitude)}, ${formatCoordFixed(longitude)}`
            : '⚠️ Pin coordinates required for 10 km Kanpur check'}
        </Text>
        <Pressable
          style={[styles.lookupBtn, busy && styles.disabled]}
          disabled={busy}
          onPress={handleLookupFromInputs}
        >
          {geoLoading ? (
            <ActivityIndicator size="small" color="#BE185D" />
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
            statusTone === 'warn' && styles.statusWarn,
            statusTone === 'active' && styles.statusActive,
          ]}
        >
          {statusMessage}
        </Text>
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
    backgroundColor: '#FFF0F6',
    borderWidth: 1,
    borderColor: '#F3D1E2',
    borderRadius: 14,
    padding: 12,
    marginTop: 10,
  },
  gpsButton: {
    backgroundColor: '#BE185D',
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
  mapFrame: {
    marginTop: 10,
    borderRadius: 12,
    overflow: 'hidden',
    borderWidth: 1,
    borderColor: '#E9D4E0',
    backgroundColor: '#E2E8F0',
    position: 'relative',
  },
  mapViewport: {
    width: '100%',
    height: MAP_HEIGHT,
    overflow: 'hidden',
    backgroundColor: '#F1F5F9',
    position: 'relative',
  },
  mapTile: {
    position: 'absolute',
  },
  storePinWrap: {
    position: 'absolute',
    width: 28,
    height: 28,
    borderRadius: 14,
    backgroundColor: '#FEF3C7',
    borderWidth: 2,
    borderColor: '#1E3A8A',
    alignItems: 'center',
    justifyContent: 'center',
  },
  storePinEmoji: {
    fontSize: 14,
  },
  centerPinOverlay: {
    position: 'absolute',
    top: '50%',
    left: '50%',
    marginLeft: -16,
    marginTop: -30,
    alignItems: 'center',
  },
  centerPinBubble: {
    width: 32,
    height: 32,
    alignItems: 'center',
    justifyContent: 'center',
  },
  centerPinEmoji: {
    fontSize: 28,
  },
  centerPinShadow: {
    width: 10,
    height: 4,
    borderRadius: 5,
    backgroundColor: 'rgba(15, 23, 42, 0.35)',
    marginTop: -4,
  },
  mapControlsCol: {
    position: 'absolute',
    top: 8,
    right: 8,
    gap: 6,
  },
  mapCtrlBtn: {
    width: 32,
    height: 32,
    borderRadius: 8,
    backgroundColor: '#FFFFFFEE',
    borderWidth: 1,
    borderColor: '#CBD5E1',
    alignItems: 'center',
    justifyContent: 'center',
  },
  mapCtrlText: {
    fontSize: 17,
    fontWeight: '900',
    color: '#0F172A',
    lineHeight: 20,
  },
  mapCtrlStoreText: {
    fontSize: 14,
  },
  distanceBadgeBar: {
    backgroundColor: '#ECFDF5',
    borderTopWidth: 1,
    borderTopColor: '#A7F3D0',
    paddingHorizontal: 10,
    paddingVertical: 6,
  },
  distanceBadgeBarOut: {
    backgroundColor: '#FEF2F2',
    borderTopColor: '#FECACA',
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
    borderColor: '#BE185D',
  },
  presetChipText: {
    fontSize: 11.5,
    fontWeight: '700',
    color: '#513347',
  },
  presetChipTextActive: {
    color: '#9D174D',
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
    color: '#BE185D',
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

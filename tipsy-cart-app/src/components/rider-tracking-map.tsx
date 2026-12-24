import { Ionicons, MaterialCommunityIcons } from '@expo/vector-icons';
import React from 'react';
import { StyleSheet, Text, View } from 'react-native';

type CoordPoint = {
  latitude: number;
  longitude: number;
};

type RiderTrackingMapProps = {
  driverLocation: CoordPoint & { age_seconds?: number };
  destination: CoordPoint & { city?: string; pincode?: string };
  isStale: boolean;
  driverName?: string;
};

export function RiderTrackingMap({
  driverLocation,
  destination,
  isStale,
  driverName,
}: RiderTrackingMapProps) {
  const minLat = Math.min(driverLocation.latitude, destination.latitude);
  const maxLat = Math.max(driverLocation.latitude, destination.latitude);
  const minLng = Math.min(driverLocation.longitude, destination.longitude);
  const maxLng = Math.max(driverLocation.longitude, destination.longitude);

  const latSpan = Math.max(0.004, (maxLat - minLat) * 1.45);
  const lngSpan = Math.max(0.004, (maxLng - minLng) * 1.45);
  const midLat = (minLat + maxLat) / 2;
  const midLng = (minLng + maxLng) / 2;

  const toPct = (pt: CoordPoint) => {
    const xPct = 50 + ((pt.longitude - midLng) / lngSpan) * 76;
    const yPct = 50 - ((pt.latitude - midLat) / latSpan) * 72;
    return {
      left: Math.max(12, Math.min(88, xPct)),
      top: Math.max(16, Math.min(84, yPct)),
    };
  };

  const riderPos = toPct(driverLocation);
  const destPos = toPct(destination);

  const ageText =
    typeof driverLocation.age_seconds === 'number'
      ? driverLocation.age_seconds < 5
        ? 'Just now'
        : `${driverLocation.age_seconds}s ago`
      : 'Live';

  return (
    <View style={styles.container}>
      <View style={styles.mapSurface}>
        <View style={styles.gridH1} />
        <View style={styles.gridH2} />
        <View style={styles.gridV1} />
        <View style={styles.gridV2} />

        {/* Destination Marker */}
        <View
          style={[
            styles.markerWrap,
            { left: `${destPos.left}%`, top: `${destPos.top}%` },
          ]}
        >
          <View style={styles.destPin}>
            <Ionicons name="home" size={14} color="#FFFFFF" />
          </View>
          <View style={styles.markerTag}>
            <Text style={styles.markerTagText}>You</Text>
          </View>
        </View>

        {/* Rider Marker */}
        <View
          style={[
            styles.markerWrap,
            { left: `${riderPos.left}%`, top: `${riderPos.top}%` },
          ]}
        >
          <View style={[styles.riderPin, isStale && styles.riderPinStale]}>
            <MaterialCommunityIcons name="motorbike" size={15} color="#FFFFFF" />
          </View>
          <View style={[styles.markerTag, styles.riderTag]}>
            <Text style={styles.riderTagText} numberOfLines={1}>
              {driverName ? driverName.split(' ')[0] : 'Rider'}
            </Text>
          </View>
        </View>

        <View style={styles.statusOverlay}>
          <View style={[styles.dot, isStale ? styles.dotStale : styles.dotLive]} />
          <Text style={styles.statusOverlayText}>
            {isStale ? `Signal delayed • ${ageText}` : `Live Rider GPS • ${ageText}`}
          </Text>
        </View>
      </View>

      <View style={styles.coordsFooter}>
        <Text style={styles.coordItem}>
          🛵 Rider: {driverLocation.latitude.toFixed(5)},{' '}
          {driverLocation.longitude.toFixed(5)}
        </Text>
        <Text style={styles.coordItem}>
          🏠 Drop: {destination.latitude.toFixed(5)},{' '}
          {destination.longitude.toFixed(5)}
        </Text>
      </View>
    </View>
  );
}

const styles = StyleSheet.create({
  container: {
    borderRadius: 14,
    overflow: 'hidden',
    borderWidth: 1,
    borderColor: '#CBD5E1',
    backgroundColor: '#F8FAFC',
    marginTop: 8,
  },
  mapSurface: {
    height: 170,
    backgroundColor: '#E0F2FE',
    position: 'relative',
    overflow: 'hidden',
  },
  gridH1: {
    position: 'absolute',
    top: '33%',
    left: 0,
    right: 0,
    height: 1,
    backgroundColor: 'rgba(15, 37, 68, 0.08)',
  },
  gridH2: {
    position: 'absolute',
    top: '66%',
    left: 0,
    right: 0,
    height: 1,
    backgroundColor: 'rgba(15, 37, 68, 0.08)',
  },
  gridV1: {
    position: 'absolute',
    left: '33%',
    top: 0,
    bottom: 0,
    width: 1,
    backgroundColor: 'rgba(15, 37, 68, 0.08)',
  },
  gridV2: {
    position: 'absolute',
    left: '66%',
    top: 0,
    bottom: 0,
    width: 1,
    backgroundColor: 'rgba(15, 37, 68, 0.08)',
  },
  markerWrap: {
    position: 'absolute',
    alignItems: 'center',
    transform: [{ translateX: -18 }, { translateY: -18 }],
  },
  destPin: {
    width: 30,
    height: 30,
    borderRadius: 15,
    backgroundColor: '#0F2544',
    borderWidth: 2,
    borderColor: '#FFFFFF',
    alignItems: 'center',
    justifyContent: 'center',
    elevation: 4,
  },
  riderPin: {
    width: 32,
    height: 32,
    borderRadius: 16,
    backgroundColor: '#F97316',
    borderWidth: 2,
    borderColor: '#FFFFFF',
    alignItems: 'center',
    justifyContent: 'center',
    elevation: 5,
  },
  riderPinStale: {
    backgroundColor: '#D97706',
  },
  markerTag: {
    marginTop: 3,
    backgroundColor: '#0F2544',
    paddingHorizontal: 6,
    paddingVertical: 1.5,
    borderRadius: 6,
  },
  markerTagText: {
    color: '#FFFFFF',
    fontSize: 9.5,
    fontWeight: '800',
  },
  riderTag: {
    backgroundColor: '#EA580C',
  },
  riderTagText: {
    color: '#FFFFFF',
    fontSize: 9.5,
    fontWeight: '800',
  },
  statusOverlay: {
    position: 'absolute',
    top: 8,
    left: 8,
    flexDirection: 'row',
    alignItems: 'center',
    gap: 5,
    backgroundColor: 'rgba(255, 255, 255, 0.94)',
    paddingHorizontal: 8,
    paddingVertical: 4,
    borderRadius: 999,
  },
  dot: {
    width: 7,
    height: 7,
    borderRadius: 3.5,
  },
  dotLive: {
    backgroundColor: '#16A34A',
  },
  dotStale: {
    backgroundColor: '#D97706',
  },
  statusOverlayText: {
    fontSize: 10.5,
    fontWeight: '800',
    color: '#0F2544',
  },
  coordsFooter: {
    paddingHorizontal: 10,
    paddingVertical: 7,
    backgroundColor: '#FFFFFF',
    borderTopWidth: 1,
    borderTopColor: '#E2E8F0',
    gap: 2,
  },
  coordItem: {
    fontSize: 11,
    color: '#475569',
    fontWeight: '600',
  },
});

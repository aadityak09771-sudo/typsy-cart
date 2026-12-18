import React, { useEffect, useState } from 'react';
import {
  ActivityIndicator,
  KeyboardAvoidingView,
  Modal,
  Platform,
  Pressable,
  SafeAreaView,
  ScrollView,
  StyleSheet,
  Text,
  TextInput,
  View,
} from 'react-native';

import { useStore } from '@/context/store-context';
import {
  calculateDistanceKmToStore,
  CustomerAddressRecord,
  hasValidCoords,
  SelectedDeliveryLocation,
  STORE_COORDS,
} from '@/services/location';
import {
  LocationPinControls,
  ResolvedLocationFields,
} from './location-pin-controls';

type LocationPickerModalProps = {
  visible: boolean;
  onClose: () => void;
  onManageAddresses?: () => void;
  onLocationSelected?: (location: SelectedDeliveryLocation) => void;
};

type LocationConfirmDraft = {
  label: string;
  city: string;
  state: string;
  pincode: string;
  address_line: string;
  latitude: string;
  longitude: string;
  displaySummary: string;
};

export function LocationPickerModal({
  visible,
  onClose,
  onManageAddresses,
  onLocationSelected,
}: LocationPickerModalProps) {
  const {
    addresses,
    addressesAuthRequired,
    selectedLocation,
    locationSelecting,
    selectLocationByAddress,
    selectLocationManual,
  } = useStore();

  const [city, setCity] = useState('Kanpur');
  const [stateName, setStateName] = useState('Uttar Pradesh');
  const [pincode, setPincode] = useState('');
  const [addressLine, setAddressLine] = useState('');
  const [landmark, setLandmark] = useState('');
  const [latitude, setLatitude] = useState('');
  const [longitude, setLongitude] = useState('');
  const [restrictionError, setRestrictionError] = useState('');
  const [confirmDraft, setConfirmDraft] = useState<LocationConfirmDraft | null>(null);

  useEffect(() => {
    if (!visible) {
      return;
    }
    const syncTimer = setTimeout(() => {
      setRestrictionError('');
      setConfirmDraft(null);
      setLandmark('');
      if (selectedLocation) {
        setCity(selectedLocation.city || 'Kanpur');
        setStateName(selectedLocation.state || 'Uttar Pradesh');
        setPincode(selectedLocation.pincode || '');
        setAddressLine(selectedLocation.address_line || '');
        setLatitude(selectedLocation.latitude || '');
        setLongitude(selectedLocation.longitude || '');
      } else {
        setCity('Kanpur');
        setStateName('Uttar Pradesh');
        setPincode('');
        setAddressLine('');
        setLatitude('');
        setLongitude('');
      }
    }, 0);
    return () => clearTimeout(syncTimer);
  }, [visible, selectedLocation]);

  function handleResolvedAddress(fields: ResolvedLocationFields) {
    if (fields.city) {
      setCity(fields.city);
    }
    if (fields.state) {
      setStateName(fields.state);
    }
    if (fields.overwriteEmptyFields) {
      setPincode(fields.pincode ?? '');
      setAddressLine(fields.address_line ?? '');
    } else {
      if (fields.pincode) {
        setPincode(fields.pincode);
      }
      if (fields.address_line) {
        setAddressLine(fields.address_line);
      }
    }
  }

  async function handleSelectSaved(addr: CustomerAddressRecord) {
    setRestrictionError('');
    const res = await selectLocationByAddress(addr);
    if (!res.success || !res.location) {
      const distText =
        typeof res.distance_km === 'number' ? ` (${res.distance_km} km away)` : '';
      setRestrictionError(
        `${res.error || 'Delivery unavailable for this address.'}${distText}`
      );
      return;
    }
    onLocationSelected?.(res.location);
    onClose();
  }

  function handleReviewManual() {
    setRestrictionError('');
    const cleanCity = city.trim() || 'Kanpur';
    const cleanState = stateName.trim() || 'Uttar Pradesh';
    const cleanPin = pincode.trim();
    const cleanAddr = addressLine.trim();
    const cleanLandmark = landmark.trim();

    if (cleanPin && !/^\d{6}$/.test(cleanPin)) {
      setRestrictionError('Please enter a valid 6-digit PIN code.');
      return;
    }

    if (!hasValidCoords(latitude, longitude)) {
      setRestrictionError(
        'Please tap Use Current Location, drop a pin on the map, or choose a Kanpur area to verify 10 km delivery eligibility.'
      );
      return;
    }

    const distKm = calculateDistanceKmToStore(latitude, longitude);
    if (distKm !== null && distKm > STORE_COORDS.radiusKm) {
      setRestrictionError(
        `Sorry! Pinned location is ${distKm} km from Geeta Nagar store (max ${STORE_COORDS.radiusKm} km). Adjust your pin inside Kanpur.`
      );
      return;
    }

    const nearText = cleanLandmark
      ? /^near\s+/i.test(cleanLandmark)
        ? cleanLandmark
        : `Near ${cleanLandmark}`
      : '';
    const combinedAddressLine = nearText
      ? `${cleanAddr}${cleanAddr ? ', ' : ''}${nearText}`
      : cleanAddr;

    const displaySummary = [
      combinedAddressLine,
      cleanCity,
      cleanState,
      cleanPin ? `PIN ${cleanPin}` : '',
    ]
      .filter(Boolean)
      .join(', ');

    setConfirmDraft({
      label: 'Selected Location',
      city: cleanCity,
      state: cleanState,
      pincode: cleanPin,
      address_line: combinedAddressLine,
      latitude: latitude.trim(),
      longitude: longitude.trim(),
      displaySummary: displaySummary || `${cleanCity}, ${cleanState}`,
    });
  }

  async function handleConfirmDraft() {
    if (!confirmDraft) {
      return;
    }
    setRestrictionError('');
    const finalCity = confirmDraft.city.trim() || 'Kanpur';
    const finalPin = confirmDraft.pincode.trim();
    const finalAddr = confirmDraft.address_line.trim();

    if (!/^\d{6}$/.test(finalPin)) {
      setRestrictionError('Please enter a valid 6-digit PIN code before saving.');
      return;
    }
    if (!finalAddr) {
      setRestrictionError('Please enter your house/street/area address.');
      return;
    }

    const res = await selectLocationManual({
      label: confirmDraft.label,
      city: finalCity,
      state: confirmDraft.state,
      pincode: finalPin,
      address_line: finalAddr,
      latitude: confirmDraft.latitude,
      longitude: confirmDraft.longitude,
    });

    if (!res.success || !res.location) {
      const distText =
        typeof res.distance_km === 'number' ? ` (${res.distance_km} km from store)` : '';
      setRestrictionError(
        `${res.error || 'Sorry! TipsyCart currently delivers only in selected areas of Kanpur.'}${distText}`
      );
      return;
    }

    setConfirmDraft(null);
    onLocationSelected?.(res.location);
    onClose();
  }

  return (
    <Modal
      visible={visible}
      animationType="slide"
      presentationStyle="pageSheet"
      onRequestClose={onClose}
    >
      <SafeAreaView style={styles.safeArea}>
        <KeyboardAvoidingView
          style={styles.flex}
          behavior={Platform.OS === 'ios' ? 'padding' : undefined}
        >
          <View style={styles.header}>
            <Text style={styles.headerTitle}>Choose Delivery Location</Text>
            <Pressable onPress={onClose} disabled={locationSelecting}>
              <Text style={styles.closeBtn}>✕</Text>
            </Pressable>
          </View>

          <ScrollView
            contentContainerStyle={styles.content}
            keyboardShouldPersistTaps="handled"
          >
            <Text style={styles.subtitle}>
              Serving Kanpur, Uttar Pradesh within 10 km of our store. Tap Use
              Current Location below, choose a saved address, or pin your Kanpur
              area to check delivery availability.
            </Text>

            {confirmDraft ? (
              <View style={styles.confirmDraftCard}>
                <Text style={styles.confirmDraftKicker}>
                  CONFIRM &amp; EDIT DELIVERY DETAILS
                </Text>
                <Text style={styles.confirmDraftCoords}>
                  📍 Pin: {confirmDraft.latitude}, {confirmDraft.longitude}
                  {calculateDistanceKmToStore(confirmDraft.latitude, confirmDraft.longitude) !== null
                    ? ` • ${calculateDistanceKmToStore(confirmDraft.latitude, confirmDraft.longitude)} km from Geeta Nagar Store`
                    : ''}
                </Text>

                <View style={styles.row}>
                  <View style={styles.halfCol}>
                    <Text style={styles.confirmFieldLabel}>City *</Text>
                    <TextInput
                      style={styles.confirmFieldInput}
                      value={confirmDraft.city}
                      onChangeText={(val) =>
                        setConfirmDraft((prev) =>
                          prev ? { ...prev, city: val } : prev
                        )
                      }
                      placeholder="Kanpur"
                      editable={!locationSelecting}
                    />
                  </View>
                  <View style={styles.halfCol}>
                    <Text style={styles.confirmFieldLabel}>PIN Code *</Text>
                    <TextInput
                      style={styles.confirmFieldInput}
                      value={confirmDraft.pincode}
                      onChangeText={(val) =>
                        setConfirmDraft((prev) =>
                          prev
                            ? { ...prev, pincode: val.replace(/\D/g, '').slice(0, 6) }
                            : prev
                        )
                      }
                      placeholder="6-digit PIN"
                      keyboardType="number-pad"
                      maxLength={6}
                      editable={!locationSelecting}
                    />
                  </View>
                </View>

                <Text style={styles.confirmFieldLabel}>
                  House No. / Street / Locality *
                </Text>
                <TextInput
                  style={styles.confirmFieldInput}
                  value={confirmDraft.address_line}
                  onChangeText={(val) =>
                    setConfirmDraft((prev) =>
                      prev ? { ...prev, address_line: val } : prev
                    )
                  }
                  placeholder="House no, building, street, locality"
                  editable={!locationSelecting}
                />

                <View style={styles.confirmDraftActions}>
                  <Pressable
                    style={styles.confirmEditBtn}
                    disabled={locationSelecting}
                    onPress={() => {
                      setCity(confirmDraft.city);
                      setPincode(confirmDraft.pincode);
                      setAddressLine(confirmDraft.address_line);
                      setConfirmDraft(null);
                    }}
                  >
                    <Text style={styles.confirmEditBtnText}>✎ Edit Pin</Text>
                  </Pressable>
                  <Pressable
                    style={[
                      styles.confirmSaveBtn,
                      locationSelecting && styles.disabled,
                    ]}
                    disabled={locationSelecting}
                    onPress={() => void handleConfirmDraft()}
                  >
                    {locationSelecting ? (
                      <ActivityIndicator color="#FFFFFF" size="small" />
                    ) : (
                      <Text style={styles.confirmSaveBtnText}>
                        ✓ Confirm & Save
                      </Text>
                    )}
                  </Pressable>
                </View>
              </View>
            ) : null}

            {!!restrictionError && (
              <View style={styles.restrictionBox}>
                <Text style={styles.restrictionText}>{restrictionError}</Text>
              </View>
            )}

            {!addressesAuthRequired && addresses.length > 0 ? (
              <View style={styles.savedSection}>
                <View style={styles.savedHeader}>
                  <Text style={styles.sectionHeading}>Saved Account Addresses</Text>
                  {onManageAddresses ? (
                    <Pressable
                      onPress={() => {
                        onClose();
                        onManageAddresses();
                      }}
                    >
                      <Text style={styles.manageLink}>Manage ›</Text>
                    </Pressable>
                  ) : null}
                </View>

                {addresses.map((addr) => {
                  const isActive = selectedLocation?.address_id === addr.id;
                  return (
                    <Pressable
                      key={addr.id}
                      disabled={locationSelecting}
                      onPress={() => void handleSelectSaved(addr)}
                      style={[
                        styles.savedCard,
                        isActive && styles.savedCardActive,
                      ]}
                    >
                      <View style={styles.savedInfo}>
                        <View style={styles.savedBadgeRow}>
                          <Text style={styles.labelPill}>{addr.label}</Text>
                          {addr.is_default ? (
                            <Text style={styles.defaultPill}>DEFAULT</Text>
                          ) : null}
                          {isActive ? (
                            <Text style={styles.selectedPill}>ACTIVE</Text>
                          ) : null}
                        </View>
                        <Text style={styles.savedName}>{addr.full_name}</Text>
                        <Text style={styles.savedText} numberOfLines={2}>
                          {addr.address_line}
                          {addr.landmark ? `, ${addr.landmark}` : ''}
                        </Text>
                        <Text style={styles.savedText}>
                          {addr.city}, {addr.state} - {addr.pincode}
                        </Text>
                      </View>
                      <Text style={styles.useText}>
                        {locationSelecting ? '...' : 'Use'}
                      </Text>
                    </Pressable>
                  );
                })}
              </View>
            ) : null}

            <Text style={styles.sectionHeading}>Pin Area & Verify Availability</Text>

            <LocationPinControls
              latitude={latitude}
              longitude={longitude}
              onChangeCoords={(lat, lng) => {
                setConfirmDraft(null);
                setLatitude(lat);
                setLongitude(lng);
              }}
              onResolvedAddress={(fields) => {
                setConfirmDraft(null);
                handleResolvedAddress(fields);
              }}
              disabled={locationSelecting}
            />

            <View style={styles.row}>
              <View style={styles.halfCol}>
                <Text style={styles.fieldLabel}>City *</Text>
                <TextInput
                  style={styles.input}
                  value={city}
                  onChangeText={setCity}
                  placeholder="Kanpur"
                  editable={!locationSelecting}
                />
              </View>
              <View style={styles.halfCol}>
                <Text style={styles.fieldLabel}>PIN Code</Text>
                <TextInput
                  style={styles.input}
                  value={pincode}
                  onChangeText={(v) => setPincode(v.replace(/\D/g, '').slice(0, 6))}
                  placeholder="6-digit PIN"
                  keyboardType="number-pad"
                  maxLength={6}
                  editable={!locationSelecting}
                />
              </View>
            </View>

            <Text style={styles.fieldLabel}>House No. / Street / Area</Text>
            <TextInput
              style={styles.input}
              value={addressLine}
              onChangeText={setAddressLine}
              placeholder="House no, building, street, locality"
              editable={!locationSelecting}
            />

            <Text style={styles.fieldLabel}>Nearby Landmark (Optional)</Text>
            <TextInput
              style={styles.input}
              value={landmark}
              onChangeText={setLandmark}
              placeholder="Near temple, park, school, main road"
              editable={!locationSelecting}
            />

            {!confirmDraft ? (
              <Pressable
                style={[styles.confirmBtn, locationSelecting && styles.disabled]}
                disabled={locationSelecting}
                onPress={handleReviewManual}
              >
                {locationSelecting ? (
                  <ActivityIndicator color="#FFFFFF" />
                ) : (
                  <Text style={styles.confirmBtnText}>
                    Review & Verify Location
                  </Text>
                )}
              </Pressable>
            ) : null}

            <Pressable
              style={styles.skipBtn}
              disabled={locationSelecting}
              onPress={onClose}
            >
              <Text style={styles.skipBtnText}>Skip for now</Text>
            </Pressable>
          </ScrollView>
        </KeyboardAvoidingView>
      </SafeAreaView>
    </Modal>
  );
}

const styles = StyleSheet.create({
  flex: { flex: 1 },
  safeArea: { flex: 1, backgroundColor: '#FFFAFD' },
  confirmDraftCard: {
    marginTop: 14,
    backgroundColor: '#FFF0F6',
    borderWidth: 1.5,
    borderColor: '#FBCFE8',
    borderRadius: 16,
    padding: 14,
    gap: 6,
  },
  confirmDraftKicker: {
    fontSize: 10,
    fontWeight: '900',
    letterSpacing: 0.7,
    color: '#BE185D',
  },
  confirmDraftSummary: {
    fontSize: 14,
    fontWeight: '800',
    color: '#1E293B',
    lineHeight: 20,
  },
  confirmDraftCoords: {
    fontSize: 11.5,
    fontWeight: '700',
    color: '#0F766E',
  },
  confirmFieldLabel: {
    color: '#513347',
    fontSize: 11.5,
    fontWeight: '800',
    marginTop: 6,
    marginBottom: 4,
  },
  confirmFieldInput: {
    backgroundColor: '#FFFFFF',
    borderWidth: 1,
    borderColor: '#E9D4E0',
    borderRadius: 10,
    paddingHorizontal: 11,
    paddingVertical: 9,
    color: '#1E293B',
    fontSize: 13,
    fontWeight: '600',
  },
  confirmDraftActions: {
    flexDirection: 'row',
    gap: 10,
    marginTop: 8,
  },
  confirmEditBtn: {
    flex: 1,
    backgroundColor: '#FFFFFF',
    borderWidth: 1,
    borderColor: '#FBCFE8',
    borderRadius: 12,
    paddingVertical: 12,
    alignItems: 'center',
  },
  confirmEditBtnText: {
    color: '#9D174D',
    fontSize: 13.5,
    fontWeight: '800',
  },
  confirmSaveBtn: {
    flex: 1.4,
    backgroundColor: '#BE185D',
    borderRadius: 12,
    paddingVertical: 12,
    alignItems: 'center',
  },
  confirmSaveBtnText: {
    color: '#FFFFFF',
    fontSize: 13.5,
    fontWeight: '900',
  },
  header: {
    flexDirection: 'row',
    alignItems: 'center',
    justifyContent: 'space-between',
    paddingHorizontal: 20,
    paddingVertical: 15,
    borderBottomWidth: 1,
    borderBottomColor: '#F1DFE8',
    backgroundColor: '#FFFFFF',
  },
  headerTitle: {
    fontSize: 18,
    fontWeight: '900',
    color: '#351B2A',
  },
  closeBtn: {
    fontSize: 20,
    color: '#806676',
    fontWeight: '700',
    paddingHorizontal: 6,
  },
  content: {
    padding: 18,
    paddingBottom: 38,
  },
  subtitle: {
    fontSize: 12.5,
    color: '#806676',
    lineHeight: 18,
  },
  restrictionBox: {
    marginTop: 12,
    backgroundColor: '#FEF2F2',
    borderWidth: 1,
    borderColor: '#FECACA',
    borderRadius: 12,
    padding: 12,
  },
  restrictionText: {
    color: '#991B1B',
    fontSize: 12.5,
    fontWeight: '700',
    lineHeight: 18,
  },
  savedSection: {
    marginTop: 14,
    marginBottom: 8,
  },
  savedHeader: {
    flexDirection: 'row',
    alignItems: 'center',
    justifyContent: 'space-between',
    marginBottom: 8,
  },
  sectionHeading: {
    fontSize: 14,
    fontWeight: '900',
    color: '#351B2A',
    marginTop: 12,
    marginBottom: 6,
  },
  manageLink: {
    color: '#C21868',
    fontSize: 12.5,
    fontWeight: '800',
  },
  savedCard: {
    flexDirection: 'row',
    alignItems: 'center',
    backgroundColor: '#FFFFFF',
    borderWidth: 1,
    borderColor: '#EEDCE5',
    borderRadius: 14,
    padding: 12,
    marginBottom: 8,
    gap: 10,
  },
  savedCardActive: {
    backgroundColor: '#FFF0F6',
    borderColor: '#D63384',
    borderWidth: 1.5,
  },
  savedInfo: {
    flex: 1,
  },
  savedBadgeRow: {
    flexDirection: 'row',
    alignItems: 'center',
    gap: 6,
    marginBottom: 4,
  },
  labelPill: {
    backgroundColor: '#F3E8FF',
    color: '#6B21A8',
    fontSize: 10,
    fontWeight: '800',
    paddingHorizontal: 7,
    paddingVertical: 2,
    borderRadius: 6,
  },
  defaultPill: {
    backgroundColor: '#FCE4EF',
    color: '#B71F68',
    fontSize: 9.5,
    fontWeight: '900',
    paddingHorizontal: 7,
    paddingVertical: 2,
    borderRadius: 6,
  },
  selectedPill: {
    backgroundColor: '#DCFCE7',
    color: '#166534',
    fontSize: 9.5,
    fontWeight: '900',
    paddingHorizontal: 7,
    paddingVertical: 2,
    borderRadius: 6,
  },
  savedName: {
    fontSize: 13.5,
    fontWeight: '800',
    color: '#351B2A',
  },
  savedText: {
    fontSize: 12,
    color: '#7A6170',
    marginTop: 2,
  },
  useText: {
    color: '#BE185D',
    fontWeight: '900',
    fontSize: 13,
  },
  row: {
    flexDirection: 'row',
    gap: 10,
  },
  halfCol: {
    flex: 1,
  },
  fieldLabel: {
    color: '#513347',
    fontSize: 12.5,
    fontWeight: '800',
    marginTop: 12,
    marginBottom: 6,
  },
  input: {
    backgroundColor: '#FFFFFF',
    borderWidth: 1,
    borderColor: '#E9D4E0',
    borderRadius: 12,
    paddingHorizontal: 13,
    paddingVertical: 11,
    color: '#351B2A',
    fontSize: 13.5,
  },
  confirmBtn: {
    backgroundColor: '#BE185D',
    borderRadius: 14,
    paddingVertical: 15,
    alignItems: 'center',
    marginTop: 18,
  },
  confirmBtnText: {
    color: '#FFFFFF',
    fontWeight: '900',
    fontSize: 14.5,
  },
  skipBtn: {
    alignItems: 'center',
    paddingVertical: 12,
    marginTop: 6,
  },
  skipBtnText: {
    color: '#64748B',
    fontSize: 13,
    fontWeight: '700',
  },
  disabled: {
    opacity: 0.65,
  },
});

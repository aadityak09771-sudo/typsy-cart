import React, { useEffect, useRef, useState } from 'react';
import {
  ActivityIndicator,
  KeyboardAvoidingView,
  Modal,
  Platform,
  Pressable,
  ScrollView,
  StyleSheet,
  Text,
  TextInput,
  useWindowDimensions,
  View,
} from 'react-native';
import { useSafeAreaInsets } from 'react-native-safe-area-context';

import { AppScrollViewRef, useKeyboardState } from '@/hooks/use-keyboard-state';
import { useResponsiveLayout } from '@/hooks/use-responsive-layout';
import { useStore } from '@/context/store-context';
import {
  calculateDistanceKmToStore,
  CustomerAddressRecord,
  fetchLocationConfig,
  hasValidCoords,
  isManualKanpurLocation,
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
    pendingDetectedLocation,
    clearPendingDetectedLocation,
    locationSelecting,
    selectLocationByAddress,
    selectLocationManual,
  } = useStore();

  const [city, setCity] = useState('Kanpur');
  const [stateName, setStateName] = useState('Uttar Pradesh');
  const [pincode, setPincode] = useState('');
  const [addressLine, setAddressLine] = useState('');
  const [landmark, setLandmark] = useState('');
  const [deliveryInstructions, setDeliveryInstructions] = useState('');
  const [latitude, setLatitude] = useState('');
  const [longitude, setLongitude] = useState('');
  const [restrictionError, setRestrictionError] = useState('');
  const [confirmDraft, setConfirmDraft] = useState<LocationConfirmDraft | null>(null);
  const [activeSavedId, setActiveSavedId] = useState<number | null>(null);
  const scrollViewRef = useRef<AppScrollViewRef | null>(null);
  const insets = useSafeAreaInsets();
  const layout = useResponsiveLayout();
  const { height: windowHeight } = useWindowDimensions();
  const { keyboardHeight, registerFieldY, scrollToField } = useKeyboardState(visible);
  const userEditedRef = useRef({
    city: false,
    state: false,
    pincode: false,
    address_line: false,
  });

  useEffect(() => {
    if (!visible) {
      return;
    }
    userEditedRef.current = {
      city: false,
      state: false,
      pincode: false,
      address_line: false,
    };
    void fetchLocationConfig();
    const syncTimer = setTimeout(() => {
      setRestrictionError('');
      setConfirmDraft(null);
      setLandmark('');
      setDeliveryInstructions(selectedLocation?.delivery_instructions || '');
      if (pendingDetectedLocation) {
        setCity(pendingDetectedLocation.city || 'Kanpur');
        setStateName(pendingDetectedLocation.state || 'Uttar Pradesh');
        setPincode(pendingDetectedLocation.pincode || '');
        setAddressLine(pendingDetectedLocation.address_line || '');
        setLatitude(pendingDetectedLocation.latitude || '');
        setLongitude(pendingDetectedLocation.longitude || '');
        if (pendingDetectedLocation.notice) {
          setRestrictionError(pendingDetectedLocation.notice);
        }
        if (
          !pendingDetectedLocation.isOutsideRadius &&
          pendingDetectedLocation.latitude &&
          pendingDetectedLocation.longitude &&
          pendingDetectedLocation.address_line &&
          /^\d{6}$/.test(pendingDetectedLocation.pincode)
        ) {
          setConfirmDraft({
            label: pendingDetectedLocation.address_line,
            city: pendingDetectedLocation.city || 'Kanpur',
            state: pendingDetectedLocation.state || 'Uttar Pradesh',
            pincode: pendingDetectedLocation.pincode,
            address_line: pendingDetectedLocation.address_line,
            latitude: pendingDetectedLocation.latitude,
            longitude: pendingDetectedLocation.longitude,
            displaySummary: `${pendingDetectedLocation.address_line}, ${pendingDetectedLocation.city || 'Kanpur'} - ${pendingDetectedLocation.pincode}`,
          });
        }
      } else if (selectedLocation) {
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
  }, [visible, selectedLocation, pendingDetectedLocation]);

  function handleResolvedAddress(fields: ResolvedLocationFields) {
    if (fields.fromPreset || fields.explicitLookup) {
      userEditedRef.current = {
        city: false,
        state: false,
        pincode: false,
        address_line: false,
      };
    }
    const edited = userEditedRef.current;
    if (!edited.city && fields.city) {
      setCity(fields.city);
    }
    if (!edited.state && fields.state) {
      setStateName(fields.state);
    }
    if (!edited.pincode || fields.fromPreset || fields.explicitLookup) {
      if (fields.pincode) {
        setPincode(fields.pincode);
      } else if (fields.pincodeMissing && !fields.fromPreset) {
        setPincode('');
      }
    }
    if (
      (!edited.address_line || fields.fromPreset || fields.explicitLookup) &&
      fields.address_line
    ) {
      setAddressLine(fields.address_line);
    }
  }

  function scrollToTopSmooth() {
    requestAnimationFrame(() => {
      scrollViewRef.current?.scrollTo({ y: 0, animated: true });
    });
  }

  async function handleSelectSaved(addr: CustomerAddressRecord) {
    setRestrictionError('');
    setActiveSavedId(addr.id);
    try {
      const res = await selectLocationByAddress(addr);
      if (!res.success || !res.location) {
        const distText =
          typeof res.distance_km === 'number' ? ` (${res.distance_km} km away)` : '';
        setRestrictionError(
          `${res.error || 'Delivery unavailable for this address.'}${distText}`
        );
        scrollToTopSmooth();
        return;
      }
      onLocationSelected?.(res.location);
      onClose();
    } finally {
      setActiveSavedId(null);
    }
  }

  function handleReviewManual() {
    setRestrictionError('');
    const cleanCity = city.trim() || 'Kanpur';
    const cleanState = stateName.trim() || 'Uttar Pradesh';
    const cleanPin = pincode.trim();
    const cleanAddr = addressLine.trim();
    const cleanLandmark = landmark.trim();
    const cleanInstructions = deliveryInstructions.trim();

    if (cleanPin && !/^\d{6}$/.test(cleanPin)) {
      setRestrictionError('Please enter a valid 6-digit PIN code.');
      scrollToTopSmooth();
      return;
    }

    const coordsPresent = hasValidCoords(latitude, longitude);
    if (!coordsPresent) {
      if (!/^\d{6}$/.test(cleanPin)) {
        setRestrictionError('Please enter a valid 6-digit Kanpur PIN code (208xxx), or tap Use Current Location.');
        scrollToTopSmooth();
        return;
      }
      if (!isManualKanpurLocation(cleanCity, cleanPin)) {
        setRestrictionError(
          'Sorry! TipsyCart currently delivers only in selected areas of Kanpur (PIN starting with 208).'
        );
        scrollToTopSmooth();
        return;
      }
      if (!cleanAddr) {
        setRestrictionError('Please enter your house, street, and locality for delivery.');
        scrollToTopSmooth();
        return;
      }
    } else if (cleanPin && !isManualKanpurLocation(cleanCity, cleanPin)) {
      setRestrictionError(
        'Selected PIN code must be a serviceable Kanpur PIN (208xxx) matching your delivery area.'
      );
      scrollToTopSmooth();
      return;
    }

    const distKm = coordsPresent ? calculateDistanceKmToStore(latitude, longitude) : null;
    if (distKm !== null && distKm > STORE_COORDS.radiusKm) {
      setRestrictionError(
        `Sorry! Selected location is ${distKm} km from Geeta Nagar store (max ${STORE_COORDS.radiusKm} km). Choose a Kanpur area within 10 km.`
      );
      scrollToTopSmooth();
      return;
    }

    const nearText = cleanLandmark
      ? /^near\s+/i.test(cleanLandmark)
        ? cleanLandmark
        : `Near ${cleanLandmark}`
      : '';
    const instrText = cleanInstructions ? `(${cleanInstructions})` : '';
    const lowerAddr = cleanAddr.toLowerCase();
    const extraParts: string[] = [];
    if (nearText && !lowerAddr.includes(nearText.toLowerCase())) {
      extraParts.push(nearText);
    }
    if (instrText && !lowerAddr.includes(instrText.toLowerCase())) {
      extraParts.push(instrText);
    }
    const combinedAddressLine = [cleanAddr, ...extraParts]
      .filter(Boolean)
      .join(', ');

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
    scrollToTopSmooth();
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
      scrollToTopSmooth();
      return;
    }
    if (!isManualKanpurLocation(finalCity, finalPin) && !hasValidCoords(confirmDraft.latitude, confirmDraft.longitude)) {
      setRestrictionError(
        'Sorry! TipsyCart currently delivers only in selected areas of Kanpur (PIN starting with 208).'
      );
      scrollToTopSmooth();
      return;
    }
    if (!finalAddr) {
      setRestrictionError('Please enter your house/street/area address.');
      scrollToTopSmooth();
      return;
    }

    const res = await selectLocationManual({
      label: confirmDraft.label,
      city: finalCity,
      state: confirmDraft.state,
      pincode: finalPin,
      address_line: finalAddr,
      latitude: hasValidCoords(confirmDraft.latitude, confirmDraft.longitude)
        ? confirmDraft.latitude
        : null,
      longitude: hasValidCoords(confirmDraft.latitude, confirmDraft.longitude)
        ? confirmDraft.longitude
        : null,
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
    clearPendingDetectedLocation();
    onLocationSelected?.(res.location);
    onClose();
  }

  function handleDismissModal() {
    clearPendingDetectedLocation();
    onClose();
  }

  const availableSheetMaxHeight = Math.max(
    280,
    Math.min(
      windowHeight * 0.88,
      windowHeight - keyboardHeight - insets.top - insets.bottom - 16
    )
  );

  return (
    <Modal
      visible={visible}
      transparent
      animationType="fade"
      statusBarTranslucent
      onRequestClose={handleDismissModal}
    >
      <View
        style={[
          styles.backdrop,
          {
            paddingTop: Math.max(14, insets.top + 8),
            paddingBottom:
              keyboardHeight > 0
                ? keyboardHeight + 8
                : Math.max(14, insets.bottom + 8),
            justifyContent: keyboardHeight > 0 ? 'flex-end' : 'center',
          },
        ]}
      >
        <KeyboardAvoidingView
          style={[
            styles.sheetWrap,
            {
              maxWidth: layout.modalSheetMaxWidth,
              maxHeight: availableSheetMaxHeight,
            },
          ]}
          behavior={Platform.OS === 'ios' ? 'padding' : undefined}
        >
          <View style={styles.sheetCard}>
            <View style={styles.header}>
              <Text style={styles.headerTitle}>Choose Delivery Location</Text>
              <Pressable onPress={handleDismissModal} disabled={locationSelecting} hitSlop={8}>
                <Text style={styles.closeBtn}>✕</Text>
              </Pressable>
            </View>

            <ScrollView
              ref={scrollViewRef}
              contentContainerStyle={[
                styles.content,
                { paddingBottom: Math.max(32, keyboardHeight > 0 ? 28 : 38) },
              ]}
              keyboardShouldPersistTaps="handled"
              keyboardDismissMode="interactive"
              showsVerticalScrollIndicator
            >
            <Text style={styles.subtitle}>
              Serving Kanpur, Uttar Pradesh within 10 km of our store. Tap Use
              Current Location below, choose a saved address, or select a Kanpur
              area / enter your Kanpur address manually.
            </Text>

            {confirmDraft ? (
              <View style={styles.confirmDraftCard}>
                <Text style={styles.confirmDraftKicker}>
                  CONFIRM &amp; EDIT DELIVERY DETAILS
                </Text>
                <Text style={styles.confirmDraftCoords}>
                  {hasValidCoords(confirmDraft.latitude, confirmDraft.longitude)
                    ? `📍 GPS: ${confirmDraft.latitude}, ${confirmDraft.longitude}${
                        calculateDistanceKmToStore(confirmDraft.latitude, confirmDraft.longitude) !== null
                          ? ` • ${calculateDistanceKmToStore(confirmDraft.latitude, confirmDraft.longitude)} km from Geeta Nagar Store`
                          : ''
                      }`
                    : `📍 Manual Kanpur Delivery • PIN ${confirmDraft.pincode}`}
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
                    <Text style={styles.confirmEditBtnText}>✎ Edit Details</Text>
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
                        {activeSavedId === addr.id
                          ? 'Applying...'
                          : locationSelecting
                            ? '...'
                            : 'Use'}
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

            <View
              style={styles.row}
              onLayout={(e) => registerFieldY('cityPin', e.nativeEvent.layout.y)}
            >
              <View style={styles.halfCol}>
                <Text style={styles.fieldLabel}>City *</Text>
                <TextInput
                  style={styles.input}
                  value={city}
                  onFocus={() => scrollToField(scrollViewRef, 'cityPin', 18)}
                  onChangeText={(v) => {
                    userEditedRef.current.city = true;
                    setCity(v);
                  }}
                  placeholder="Kanpur"
                  editable={!locationSelecting}
                />
              </View>
              <View style={styles.halfCol}>
                <Text style={styles.fieldLabel}>PIN Code</Text>
                <TextInput
                  style={styles.input}
                  value={pincode}
                  onFocus={() => scrollToField(scrollViewRef, 'cityPin', 18)}
                  onChangeText={(v) => {
                    userEditedRef.current.pincode = true;
                    setPincode(v.replace(/\D/g, '').slice(0, 6));
                  }}
                  placeholder="6-digit PIN"
                  keyboardType="number-pad"
                  maxLength={6}
                  editable={!locationSelecting}
                />
              </View>
            </View>

            <View onLayout={(e) => registerFieldY('addressLine', e.nativeEvent.layout.y)}>
              <Text style={styles.fieldLabel}>House No. / Street / Area</Text>
              <TextInput
                style={styles.input}
                value={addressLine}
                onFocus={() => scrollToField(scrollViewRef, 'addressLine', 18)}
                onChangeText={(v) => {
                  userEditedRef.current.address_line = true;
                  setAddressLine(v);
                }}
                placeholder="House no, building, street, locality"
                editable={!locationSelecting}
              />
            </View>

            <View onLayout={(e) => registerFieldY('landmark', e.nativeEvent.layout.y)}>
              <Text style={styles.fieldLabel}>Nearby Landmark (Optional)</Text>
              <TextInput
                style={styles.input}
                value={landmark}
                onFocus={() => scrollToField(scrollViewRef, 'landmark', 18)}
                onChangeText={setLandmark}
                placeholder="Near temple, park, school, main road"
                editable={!locationSelecting}
              />
            </View>

            <View
              onLayout={(e) =>
                registerFieldY('deliveryInstructions', e.nativeEvent.layout.y)
              }
            >
              <Text style={styles.fieldLabel}>Delivery Instructions (Optional)</Text>
              <TextInput
                style={styles.input}
                value={deliveryInstructions}
                onFocus={() =>
                  scrollToField(scrollViewRef, 'deliveryInstructions', 18)
                }
                onChangeText={setDeliveryInstructions}
                placeholder="e.g. Ring bell, call at gate, leave with guard"
                editable={!locationSelecting}
              />
            </View>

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
              onPress={handleDismissModal}
            >
              <Text style={styles.skipBtnText}>Skip for now</Text>
            </Pressable>
            </ScrollView>
          </View>
        </KeyboardAvoidingView>
      </View>
    </Modal>
  );
}

const styles = StyleSheet.create({
  flex: { flex: 1 },
  backdrop: {
    flex: 1,
    backgroundColor: 'rgba(15, 23, 42, 0.52)',
    justifyContent: 'center',
    alignItems: 'center',
    paddingHorizontal: 14,
  },
  sheetWrap: {
    width: '100%',
    maxWidth: 440,
    maxHeight: '84%',
  },
  sheetCard: {
    backgroundColor: '#F8FAFC',
    borderRadius: 20,
    overflow: 'hidden',
    maxHeight: '100%',
    borderWidth: 1,
    borderColor: '#E2E8F0',
    shadowColor: '#0F2544',
    shadowOpacity: 0.2,
    shadowRadius: 16,
    shadowOffset: { width: 0, height: 8 },
    elevation: 8,
  },
  safeArea: { flex: 1, backgroundColor: '#F8FAFC' },
  confirmDraftCard: {
    marginTop: 14,
    backgroundColor: '#FFF7ED',
    borderWidth: 1.5,
    borderColor: '#FED7AA',
    borderRadius: 16,
    padding: 14,
    gap: 6,
  },
  confirmDraftKicker: {
    fontSize: 10,
    fontWeight: '900',
    letterSpacing: 0.7,
    color: '#0F2544',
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
    color: '#1E293B',
    fontSize: 11.5,
    fontWeight: '800',
    marginTop: 6,
    marginBottom: 4,
  },
  confirmFieldInput: {
    backgroundColor: '#FFFFFF',
    borderWidth: 1,
    borderColor: '#E2E8F0',
    borderRadius: 10,
    paddingHorizontal: 11,
    paddingVertical: 9,
    color: '#1E293B',
    fontSize: 13,
    fontWeight: '600',
  },
  confirmDraftActions: {
    flexDirection: 'row',
    flexWrap: 'wrap',
    gap: 10,
    marginTop: 8,
  },
  confirmEditBtn: {
    flex: 1,
    backgroundColor: '#FFFFFF',
    borderWidth: 1,
    borderColor: '#FED7AA',
    borderRadius: 12,
    paddingVertical: 12,
    alignItems: 'center',
  },
  confirmEditBtnText: {
    color: '#0F2544',
    fontSize: 13.5,
    fontWeight: '800',
  },
  confirmSaveBtn: {
    flex: 1.4,
    backgroundColor: '#0F2544',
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
    color: '#0F2544',
  },
  closeBtn: {
    fontSize: 20,
    color: '#64748B',
    fontWeight: '700',
    paddingHorizontal: 6,
  },
  content: {
    padding: 18,
    paddingBottom: 38,
  },
  subtitle: {
    fontSize: 12.5,
    color: '#64748B',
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
    color: '#0F2544',
    marginTop: 12,
    marginBottom: 6,
  },
  manageLink: {
    color: '#0F2544',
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
    backgroundColor: '#FFF7ED',
    borderColor: '#F97316',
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
    color: '#0F2544',
  },
  savedText: {
    fontSize: 12,
    color: '#7A6170',
    marginTop: 2,
  },
  useText: {
    color: '#0F2544',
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
    color: '#1E293B',
    fontSize: 12.5,
    fontWeight: '800',
    marginTop: 12,
    marginBottom: 6,
  },
  input: {
    backgroundColor: '#FFFFFF',
    borderWidth: 1,
    borderColor: '#E2E8F0',
    borderRadius: 12,
    paddingHorizontal: 13,
    paddingVertical: 11,
    color: '#0F2544',
    fontSize: 13.5,
  },
  confirmBtn: {
    backgroundColor: '#0F2544',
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

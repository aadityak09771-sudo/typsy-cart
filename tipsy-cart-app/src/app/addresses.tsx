import React, { useCallback, useRef, useState } from 'react';
import {
  ActivityIndicator,
  FlatList,
  KeyboardAvoidingView,
  Platform,
  Pressable,
  RefreshControl,
  ScrollView,
  StatusBar,
  StyleSheet,
  Text,
  TextInput,
  View,
} from 'react-native';
import { useSafeAreaInsets } from 'react-native-safe-area-context';
import { useFocusEffect, useRouter } from 'expo-router';

import {
  LocationPinControls,
  ResolvedLocationFields,
} from '@/components/location-pin-controls';
import { AppScrollViewRef, useKeyboardState } from '@/hooks/use-keyboard-state';
import { useResponsiveLayout } from '@/hooks/use-responsive-layout';
import { useStore } from '@/context/store-context';
import { parseApiError } from '@/services/api';
import {
  AddressLabel,
  CustomerAddressRecord,
  hasValidCoords,
  isManualKanpurLocation,
  normalizeAddressLabel,
} from '@/services/location';

type AddressFormState = {
  label: AddressLabel;
  full_name: string;
  phone: string;
  house_flat_number: string;
  floor_number: string;
  building_street: string;
  area_locality: string;
  address_line: string;
  landmark: string;
  delivery_instructions: string;
  city: string;
  state: string;
  pincode: string;
  latitude: string;
  longitude: string;
  is_default: boolean;
};

const EMPTY_FORM: AddressFormState = {
  label: 'House',
  full_name: '',
  phone: '',
  house_flat_number: '',
  floor_number: '',
  building_street: '',
  area_locality: '',
  address_line: '',
  landmark: '',
  delivery_instructions: '',
  city: 'Kanpur',
  state: 'Uttar Pradesh',
  pincode: '',
  latitude: '',
  longitude: '',
  is_default: false,
};

const LABEL_OPTIONS: AddressLabel[] = ['House', 'Office', 'Other'];
type TrackedAddressField = 'city' | 'state' | 'pincode' | 'address_line';

export default function AddressesScreen() {
  const router = useRouter();
  const {
    addresses,
    addressesLoading,
    addressesError,
    addressesAuthRequired,
    selectedLocation,
    locationSelecting,
    refreshAddresses,
    saveAddress,
    removeAddress,
    makeDefaultAddress,
    selectLocationByAddress,
    cartCount,
    openCart,
    showToast,
    showDialog,
  } = useStore();

  const [refreshing, setRefreshing] = useState(false);
  const [formVisible, setFormVisible] = useState(false);
  const [editingId, setEditingId] = useState<number | null>(null);
  const [saving, setSaving] = useState(false);
  const [busyAddressId, setBusyAddressId] = useState<number | null>(null);
  const [formError, setFormError] = useState('');
  const [form, setForm] = useState<AddressFormState>(EMPTY_FORM);
  const insets = useSafeAreaInsets();
  const layout = useResponsiveLayout();
  const formScrollRef = useRef<AppScrollViewRef | null>(null);
  const { keyboardHeight, registerFieldY, scrollToField } = useKeyboardState(formVisible);
  const addressSummaryCustomizedRef = useRef(false);
  const userEditedFieldsRef = useRef<Record<TrackedAddressField, boolean>>({
    city: false,
    state: false,
    pincode: false,
    address_line: false,
  });

  useFocusEffect(
    useCallback(() => {
      void refreshAddresses();
    }, [refreshAddresses])
  );

  async function handleRefresh() {
    setRefreshing(true);
    try {
      await refreshAddresses();
    } finally {
      setRefreshing(false);
    }
  }

  function updateField<K extends keyof AddressFormState>(
    field: K,
    value: AddressFormState[K]
  ) {
    const trackedKey: keyof AddressFormState = field;
    if (
      trackedKey === 'city' ||
      trackedKey === 'state' ||
      trackedKey === 'pincode' ||
      trackedKey === 'address_line'
    ) {
      userEditedFieldsRef.current[trackedKey] = true;
    }
    if (field === 'address_line') {
      addressSummaryCustomizedRef.current = String(value || '').trim().length > 0;
    }
    setForm((current) => ({ ...current, [field]: value }));
  }

  function openAddForm() {
    userEditedFieldsRef.current = {
      city: false,
      state: false,
      pincode: false,
      address_line: false,
    };
    addressSummaryCustomizedRef.current = false;
    setEditingId(null);
    setFormError('');
    setForm({
      ...EMPTY_FORM,
      city: selectedLocation?.city || 'Kanpur',
      state: selectedLocation?.state || 'Uttar Pradesh',
      pincode: selectedLocation?.pincode || '',
      house_flat_number: selectedLocation?.house_flat_number || '',
      floor_number: selectedLocation?.floor_number || '',
      building_street: selectedLocation?.building_street || '',
      area_locality: selectedLocation?.area_locality || '',
      delivery_instructions: selectedLocation?.delivery_instructions || '',
      address_line: selectedLocation?.address_line || '',
      latitude: selectedLocation?.latitude || '',
      longitude: selectedLocation?.longitude || '',
      is_default: addresses.length === 0,
    });
    setFormVisible(true);
  }

  function openEditForm(item: CustomerAddressRecord) {
    userEditedFieldsRef.current = {
      city: true,
      state: true,
      pincode: true,
      address_line: true,
    };
    addressSummaryCustomizedRef.current = Boolean(item.address_line?.trim());
    setEditingId(item.id);
    setFormError('');
    setForm({
      label: normalizeAddressLabel(item.address_type_display || item.label),
      full_name: item.full_name,
      phone: item.phone.replace(/\D/g, '').slice(0, 10),
      house_flat_number: item.house_flat_number || '',
      floor_number: item.floor_number || '',
      building_street: item.building_street || '',
      area_locality: item.area_locality || '',
      address_line: item.address_line,
      landmark: item.landmark || '',
      delivery_instructions: item.delivery_instructions || '',
      city: item.city,
      state: item.state,
      pincode: item.pincode,
      latitude: item.latitude ?? '',
      longitude: item.longitude ?? '',
      is_default: item.is_default,
    });
    setFormVisible(true);
  }

  function handleResolvedAddress(resolved: ResolvedLocationFields) {
    const syncFromLookup = Boolean(resolved.fromPreset || resolved.explicitLookup);
    if (syncFromLookup) {
      userEditedFieldsRef.current = {
        city: false,
        state: false,
        pincode: false,
        address_line: false,
      };
      addressSummaryCustomizedRef.current = false;
    }
    const edited = userEditedFieldsRef.current;
    const resolvedLocality = (resolved.locality || resolved.areaLabel || '').trim();
    setForm((current) => {
      const nextCity =
        !edited.city && resolved.city ? resolved.city : current.city;
      const nextState =
        !edited.state && resolved.state ? resolved.state : current.state;
      const nextPincode =
        !edited.pincode || syncFromLookup
          ? resolved.pincode
            ? resolved.pincode
            : resolved.pincodeMissing && !resolved.fromPreset
              ? ''
              : current.pincode
          : current.pincode;
      const nextAddr =
        (!edited.address_line || syncFromLookup) && resolved.address_line
          ? resolved.address_line
          : current.address_line;
      const nextArea =
        syncFromLookup && resolvedLocality
          ? resolvedLocality
          : current.area_locality || resolvedLocality;
      return {
        ...current,
        city: nextCity,
        state: nextState,
        pincode: nextPincode,
        address_line: nextAddr,
        area_locality: nextArea,
      };
    });
  }

  async function handleSave() {
    if (saving) {
      return;
    }
    setFormError('');

    const fullName = form.full_name.trim();
    const phone = form.phone.replace(/\D/g, '');
    const houseFlat = form.house_flat_number.trim();
    const floorNum = form.floor_number.trim();
    const buildingStreet = form.building_street.trim();
    const areaLocality = form.area_locality.trim();
    const landmark = form.landmark.trim();
    const deliveryInstructions = form.delivery_instructions.trim();
    const city = form.city.trim();
    const state = form.state.trim();
    const pincode = form.pincode.trim();

    const structuredParts = [
      houseFlat,
      floorNum ? (floorNum.toLowerCase().includes('floor') ? floorNum : `Floor ${floorNum}`) : '',
      buildingStreet,
      areaLocality,
    ].filter(Boolean);
    const addressLine = (
      addressSummaryCustomizedRef.current
        ? form.address_line.trim() || structuredParts.join(', ')
        : structuredParts.length > 0
          ? structuredParts.join(', ')
          : form.address_line.trim()
    ).slice(0, 255);

    if (!fullName || !phone || !addressLine || !city || !state || !pincode) {
      const msg = 'Please fill in all required address fields.';
      setFormError(msg);
      showDialog({ title: 'Missing Details', message: msg, tone: 'warning' });
      return;
    }

    if (fullName.length > 150 || addressLine.length > 255) {
      const msg = 'Name or address exceeds maximum allowed length.';
      setFormError(msg);
      showDialog({ title: 'Invalid Details', message: msg, tone: 'warning' });
      return;
    }

    if (!/^[6-9]\d{9}$/.test(phone)) {
      const msg = 'Please enter a valid 10-digit Indian mobile number.';
      setFormError(msg);
      showDialog({ title: 'Invalid Phone Number', message: msg, tone: 'warning' });
      return;
    }

    if (!/^\d{6}$/.test(pincode)) {
      const msg = 'Please enter a valid 6-digit PIN code.';
      setFormError(msg);
      showDialog({ title: 'Invalid PIN Code', message: msg, tone: 'warning' });
      return;
    }

    const coordsPresent = hasValidCoords(form.latitude, form.longitude);
    if (!coordsPresent && !isManualKanpurLocation(city, pincode)) {
      const msg =
        'Please use Current Location, select a Kanpur area, or enter a Kanpur address with a valid 208xxx PIN code.';
      setFormError(msg);
      showDialog({ title: 'Kanpur Delivery Verification', message: msg, tone: 'info' });
      return;
    }

    try {
      setSaving(true);
      await saveAddress(
        {
          label: form.label,
          full_name: fullName,
          phone,
          house_flat_number: houseFlat,
          floor_number: floorNum,
          building_street: buildingStreet,
          area_locality: areaLocality,
          delivery_instructions: deliveryInstructions,
          address_line: addressLine,
          landmark,
          city,
          state,
          pincode,
          latitude: coordsPresent ? form.latitude.trim() : null,
          longitude: coordsPresent ? form.longitude.trim() : null,
          is_default: form.is_default,
        },
        editingId
      );

      setFormVisible(false);
      setEditingId(null);
      setForm(EMPTY_FORM);
      showToast(
        editingId ? 'Address Updated' : 'Address Saved',
        'Synced with your TipsyCart account.',
        'success'
      );
    } catch (error) {
      const parsed = parseApiError(error, 'Could not save address.');
      setFormError(parsed.message);
      showDialog({ title: 'Address Validation', message: parsed.message, tone: 'error' });
    } finally {
      setSaving(false);
    }
  }

  async function handleSelectForDelivery(item: CustomerAddressRecord) {
    if (locationSelecting || busyAddressId !== null) {
      return;
    }
    setBusyAddressId(item.id);
    try {
      const res = await selectLocationByAddress(item);
      if (!res.success || !res.location) {
        const distText =
          typeof res.distance_km === 'number'
            ? ` (${res.distance_km} km from store)`
            : '';
        showDialog({
          title: 'Delivery Unavailable',
          message: `${res.error || 'TipsyCart currently delivers only within 10 km of Geeta Nagar, Kanpur.'}${distText}`,
          tone: 'warning',
        });
        return;
      }

      showToast(
        'Delivery Location Updated',
        `Delivering to ${res.location.display}${
          typeof res.distance_km === 'number' ? ` (${res.distance_km} km away)` : ''
        }.`,
        'success'
      );
    } finally {
      setBusyAddressId(null);
    }
  }

  async function handleMakeDefault(item: CustomerAddressRecord) {
    if (busyAddressId !== null) {
      return;
    }
    setBusyAddressId(item.id);
    try {
      await makeDefaultAddress(item.id);
      showToast('Default Address Updated', item.label, 'success');
    } catch (error) {
      const parsed = parseApiError(error, 'Could not set default address.');
      showToast('Error', parsed.message, 'error');
    } finally {
      setBusyAddressId(null);
    }
  }

  function handleDelete(item: CustomerAddressRecord) {
    showDialog({
      title: 'Delete Address?',
      message: 'Are you sure you want to remove this saved delivery address?',
      tone: 'warning',
      buttons: [
        { text: 'Cancel', style: 'cancel' },
        {
          text: 'Delete',
          style: 'destructive',
          onPress: () => {
            void (async () => {
              setBusyAddressId(item.id);
              try {
                await removeAddress(item.id);
                showToast('Address Deleted', 'Saved address removed.', 'info');
              } catch (error) {
                const parsed = parseApiError(error, 'Could not delete address.');
                showToast('Error', parsed.message, 'error');
              } finally {
                setBusyAddressId(null);
              }
            })();
          },
        },
      ],
    });
  }

  function renderAddress({ item }: { item: CustomerAddressRecord }) {
    const isSelectedForDelivery = selectedLocation?.address_id === item.id;
    const isPinned = hasValidCoords(item.latitude, item.longitude);
    const rowBusy = busyAddressId === item.id;

    return (
      <View
        style={[
          styles.addressCard,
          isSelectedForDelivery && styles.addressCardSelected,
        ]}
      >
        <View style={styles.cardTop}>
          <View style={styles.badgesWrap}>
            <Text style={styles.labelBadge}>{item.label}</Text>
            {item.is_default ? (
              <Text style={styles.defaultBadge}>DEFAULT</Text>
            ) : null}
            {isSelectedForDelivery ? (
              <Text style={styles.activeLocBadge}>ACTIVE DELIVERY</Text>
            ) : null}
          </View>
          <Text style={isPinned ? styles.pinnedTag : styles.unpinnedTag}>
            {isPinned ? '📍 Pinned' : '⚠️ No Pin'}
          </Text>
        </View>

        <Text style={styles.name}>{item.full_name}</Text>
        <Text style={styles.detail}>📞 {item.phone}</Text>
        <Text style={styles.detail}>
          {item.address_line}
          {item.landmark ? ` (${item.landmark})` : ''}
        </Text>
        <Text style={styles.detail}>
          {item.city}, {item.state} - {item.pincode}
        </Text>

        <View style={styles.actions}>
          <Pressable
            disabled={rowBusy || locationSelecting}
            onPress={() => void handleSelectForDelivery(item)}
            style={styles.deliverHereBtn}
          >
            <Text style={styles.deliverHereText}>
              {isSelectedForDelivery ? '✓ Delivering Here' : 'Deliver Here'}
            </Text>
          </Pressable>

          {!item.is_default ? (
            <Pressable
              disabled={rowBusy}
              onPress={() => void handleMakeDefault(item)}
            >
              <Text style={styles.actionText}>Make Default</Text>
            </Pressable>
          ) : null}

          <Pressable disabled={rowBusy} onPress={() => openEditForm(item)}>
            <Text style={styles.actionText}>Edit</Text>
          </Pressable>

          <Pressable disabled={rowBusy} onPress={() => handleDelete(item)}>
            <Text style={styles.deleteText}>Delete</Text>
          </Pressable>
        </View>
      </View>
    );
  }

  return (
    <View
      style={[
        styles.safeArea,
        { paddingTop: insets.top, paddingBottom: insets.bottom },
      ]}
    >
      <StatusBar barStyle="dark-content" />

      <View style={styles.header}>
        <View style={[styles.headerInner, { maxWidth: layout.readingMaxWidth }]}>
          <Pressable
            onPress={() => {
              if (formVisible && !saving) {
                setFormVisible(false);
                return;
              }
              router.back();
            }}
            hitSlop={8}
          >
            <Text style={styles.back}>‹</Text>
          </Pressable>
          <Text style={styles.title} numberOfLines={1}>Saved Addresses</Text>
          <Pressable style={styles.cartPillBtn} onPress={openCart} hitSlop={8}>
            <Text style={styles.cartPillText} maxFontSizeMultiplier={1.25}>
              🛒 {cartCount > 0 ? `(${cartCount})` : ''}
            </Text>
          </Pressable>
        </View>
      </View>

      {addressesAuthRequired ? (
        <View style={[styles.authPromptCard, { maxWidth: layout.authMaxWidth, width: '100%', alignSelf: 'center' }]}>
          <Text style={styles.emptyEmoji}>📍</Text>
          <Text style={styles.emptyTitle}>Login to Sync Saved Addresses</Text>
          <Text style={styles.emptyText}>
            Your saved delivery addresses sync automatically across the TipsyCart
            website and app. Sign in to manage your addresses.
          </Text>
          <Pressable
            style={styles.loginBtn}
            onPress={() => router.push('/login')}
          >
            <Text style={styles.loginBtnText}>Login with Email OTP</Text>
          </Pressable>
        </View>
      ) : !formVisible ? (
        <View style={[styles.listShell, { maxWidth: layout.readingMaxWidth }]}>
          <View style={styles.intro}>
            <Text style={styles.introTitle}>Your delivery locations</Text>
            <Text style={styles.introText}>
              Synced with your TipsyCart account. Every address is verified for
              10 km Kanpur delivery.
            </Text>
          </View>

          <Pressable style={styles.addButton} onPress={openAddForm}>
            <Text style={styles.addButtonText}>＋ Add New Address</Text>
          </Pressable>

          {addressesError ? (
            <View style={styles.errorBanner}>
              <Text style={styles.errorBannerText}>{addressesError}</Text>
              <Pressable onPress={() => void refreshAddresses()}>
                <Text style={styles.retryText}>Retry</Text>
              </Pressable>
            </View>
          ) : null}

          {addressesLoading && addresses.length === 0 ? (
            <View style={styles.loadingWrap}>
              <ActivityIndicator size="large" color="#F97316" />
              <Text style={styles.emptyText}>Loading saved addresses...</Text>
            </View>
          ) : (
            <FlatList
              data={addresses}
              keyExtractor={(item) => String(item.id)}
              renderItem={renderAddress}
              contentContainerStyle={styles.list}
              refreshControl={
                <RefreshControl
                  refreshing={refreshing}
                  onRefresh={() => void handleRefresh()}
                  colors={['#F97316']}
                  tintColor="#F97316"
                />
              }
              ListEmptyComponent={
                <View style={styles.empty}>
                  <Text style={styles.emptyEmoji}>📍</Text>
                  <Text style={styles.emptyTitle}>No saved addresses</Text>
                  <Text style={styles.emptyText}>
                    Add your first delivery address with Kanpur location pin.
                  </Text>
                </View>
              }
            />
          )}
        </View>
      ) : (
        <KeyboardAvoidingView
          style={{ flex: 1 }}
          behavior={Platform.OS === 'ios' ? 'padding' : 'height'}
        >
          <ScrollView
            ref={formScrollRef}
            contentContainerStyle={[
              styles.formContent,
              {
                paddingHorizontal: layout.horizontalPadding,
                maxWidth: layout.readingMaxWidth,
                width: '100%',
                alignSelf: 'center',
                paddingBottom: Math.max(48, insets.bottom + keyboardHeight + 28),
              },
            ]}
            keyboardShouldPersistTaps="handled"
            keyboardDismissMode="interactive"
            showsVerticalScrollIndicator
          >
            <Text style={styles.formTitle}>
              {editingId ? 'Edit Saved Address' : 'Add New Address'}
            </Text>

            {!!formError && (
              <View style={styles.formErrorBox}>
                <Text style={styles.formErrorText}>{formError}</Text>
              </View>
            )}

            <Text style={styles.label}>Address Label</Text>
            <View style={styles.labelRow}>
              {LABEL_OPTIONS.map((lbl) => {
                const active = form.label === lbl;
                return (
                  <Pressable
                    key={lbl}
                    disabled={saving}
                    onPress={() => updateField('label', lbl)}
                    style={[styles.labelChip, active && styles.labelChipActive]}
                  >
                    <Text
                      style={[
                        styles.labelChipText,
                        active && styles.labelChipTextActive,
                      ]}
                    >
                      {lbl}
                    </Text>
                  </Pressable>
                );
              })}
            </View>

            <LocationPinControls
              latitude={form.latitude}
              longitude={form.longitude}
              onChangeCoords={(lat, lng) => {
                setForm((prev) => ({
                  ...prev,
                  latitude: lat,
                  longitude: lng,
                }));
              }}
              onResolvedAddress={handleResolvedAddress}
              disabled={saving}
            />

            <Text style={styles.label}>Full Name *</Text>
            <TextInput
              style={styles.input}
              value={form.full_name}
              onChangeText={(value) => updateField('full_name', value)}
              placeholder="Receiver full name"
              maxLength={150}
              autoCapitalize="words"
              editable={!saving}
            />

            <Text style={styles.label}>Mobile Number *</Text>
            <TextInput
              style={styles.input}
              value={form.phone}
              onChangeText={(value) =>
                updateField('phone', value.replace(/\D/g, '').slice(0, 10))
              }
              placeholder="10-digit mobile number"
              keyboardType="phone-pad"
              maxLength={10}
              editable={!saving}
            />

            <View style={styles.row}>
              <View style={styles.halfCol}>
                <Text style={styles.label}>House / Flat No. *</Text>
                <TextInput
                  style={styles.input}
                  value={form.house_flat_number}
                  onChangeText={(value) => updateField('house_flat_number', value)}
                  placeholder="e.g. 117/426/14 O Block"
                  maxLength={120}
                  editable={!saving}
                />
              </View>
              <View style={styles.halfCol}>
                <Text style={styles.label}>Floor Number</Text>
                <TextInput
                  style={styles.input}
                  value={form.floor_number}
                  onChangeText={(value) => updateField('floor_number', value)}
                  placeholder="e.g. 1st Floor"
                  maxLength={60}
                  editable={!saving}
                />
              </View>
            </View>

            <View onLayout={(e) => registerFieldY('building_street', e.nativeEvent.layout.y)}>
              <Text style={styles.label}>Building / Street</Text>
              <TextInput
                style={styles.input}
                value={form.building_street}
                onFocus={() => scrollToField(formScrollRef, 'building_street', 18)}
                onChangeText={(value) => updateField('building_street', value)}
                placeholder="Apartment, street, or lane"
                maxLength={180}
                editable={!saving}
              />
            </View>

            <View onLayout={(e) => registerFieldY('area_locality', e.nativeEvent.layout.y)}>
              <Text style={styles.label}>Area / Locality *</Text>
              <TextInput
                style={styles.input}
                value={form.area_locality}
                onFocus={() => scrollToField(formScrollRef, 'area_locality', 18)}
                onChangeText={(value) => updateField('area_locality', value)}
                placeholder="e.g. Geeta Nagar, Kakadeo"
                maxLength={180}
                editable={!saving}
              />
            </View>

            <View onLayout={(e) => registerFieldY('address_line', e.nativeEvent.layout.y)}>
              <Text style={styles.label}>Address Summary *</Text>
              <TextInput
                style={[styles.input, styles.multiline]}
                value={form.address_line}
                onFocus={() => scrollToField(formScrollRef, 'address_line', 18)}
                onChangeText={(value) => updateField('address_line', value)}
                placeholder="Auto-composed from house/street/area or type custom summary"
                multiline
                maxLength={255}
                editable={!saving}
              />
            </View>

            <View
              onLayout={(e) =>
                registerFieldY('delivery_instructions', e.nativeEvent.layout.y)
              }
            >
              <Text style={styles.label}>Delivery Instructions (Optional)</Text>
              <TextInput
                style={styles.input}
                value={form.delivery_instructions}
                onFocus={() =>
                  scrollToField(formScrollRef, 'delivery_instructions', 18)
                }
                onChangeText={(value) => updateField('delivery_instructions', value)}
                placeholder="e.g. Leave at door, avoid ringing bell"
                maxLength={250}
                editable={!saving}
              />
            </View>

            <View onLayout={(e) => registerFieldY('landmark', e.nativeEvent.layout.y)}>
              <Text style={styles.label}>Nearby Landmark (Optional)</Text>
              <TextInput
                style={styles.input}
                value={form.landmark}
                onFocus={() => scrollToField(formScrollRef, 'landmark', 18)}
                onChangeText={(value) => updateField('landmark', value)}
                placeholder="Near temple, park, school, main road"
                maxLength={150}
                editable={!saving}
              />
            </View>

            <View
              style={styles.row}
              onLayout={(e) => registerFieldY('cityPin', e.nativeEvent.layout.y)}
            >
              <View style={styles.halfCol}>
                <Text style={styles.label}>City *</Text>
                <TextInput
                  style={styles.input}
                  value={form.city}
                  onFocus={() => scrollToField(formScrollRef, 'cityPin', 18)}
                  onChangeText={(value) => updateField('city', value)}
                  placeholder="Kanpur"
                  maxLength={100}
                  editable={!saving}
                />
              </View>
              <View style={styles.halfCol}>
                <Text style={styles.label}>PIN Code *</Text>
                <TextInput
                  style={styles.input}
                  value={form.pincode}
                  onFocus={() => scrollToField(formScrollRef, 'cityPin', 18)}
                  onChangeText={(value) =>
                    updateField('pincode', value.replace(/\D/g, '').slice(0, 6))
                  }
                  placeholder="6-digit PIN"
                  keyboardType="number-pad"
                  maxLength={6}
                  editable={!saving}
                />
              </View>
            </View>

            <View onLayout={(e) => registerFieldY('state', e.nativeEvent.layout.y)}>
              <Text style={styles.label}>State *</Text>
              <TextInput
                style={styles.input}
                value={form.state}
                onFocus={() => scrollToField(formScrollRef, 'state', 18)}
                onChangeText={(value) => updateField('state', value)}
                placeholder="Uttar Pradesh"
                maxLength={100}
                editable={!saving}
              />
            </View>

            <Pressable
              disabled={saving}
              onPress={() => updateField('is_default', !form.is_default)}
              style={styles.defaultToggleRow}
            >
              <Text style={styles.defaultToggleBox}>
                {form.is_default ? '☑' : '☐'}
              </Text>
              <Text style={styles.defaultToggleText}>
                Set as default delivery address
              </Text>
            </Pressable>

            <Pressable
              style={[styles.addButton, styles.saveFormBtn, saving && styles.disabled]}
              disabled={saving}
              onPress={() => void handleSave()}
            >
              {saving ? (
                <ActivityIndicator color="#FFFFFF" />
              ) : (
                <Text style={styles.addButtonText}>
                  {editingId ? 'Update Address' : 'Save Address'}
                </Text>
              )}
            </Pressable>

            <Pressable
              style={styles.cancelButton}
              disabled={saving}
              onPress={() => setFormVisible(false)}
            >
              <Text style={styles.cancelText}>Cancel</Text>
            </Pressable>
          </ScrollView>
        </KeyboardAvoidingView>
      )}
    </View>
  );
}

const styles = StyleSheet.create({
  safeArea: { flex: 1, backgroundColor: '#F8FAFC' },
  listShell: { flex: 1, width: '100%', alignSelf: 'center' },
  header: {
    padding: 18,
    borderBottomWidth: 1,
    borderBottomColor: '#F1DFE8',
    backgroundColor: '#FFFFFF',
    alignItems: 'center',
  },
  headerInner: {
    width: '100%',
    flexDirection: 'row',
    alignItems: 'center',
    justifyContent: 'space-between',
    gap: 10,
  },
  back: { fontSize: 32, color: '#0F2544', lineHeight: 34 },
  title: {
    flex: 1,
    textAlign: 'center',
    fontSize: 20,
    fontWeight: '900',
    color: '#0F2544',
  },
  cartPillBtn: {
    backgroundColor: '#FFF7ED',
    borderWidth: 1,
    borderColor: '#FED7AA',
    borderRadius: 999,
    paddingHorizontal: 10,
    paddingVertical: 5,
  },
  cartPillText: { color: '#0F2544', fontSize: 12, fontWeight: '800' },
  intro: { padding: 20, paddingBottom: 8 },
  introTitle: { fontSize: 19, fontWeight: '900', color: '#0F2544' },
  introText: { color: '#64748B', marginTop: 6, fontSize: 13, lineHeight: 19 },
  addButton: {
    backgroundColor: '#F97316',
    padding: 15,
    borderRadius: 14,
    alignItems: 'center',
    marginHorizontal: 20,
    marginVertical: 12,
  },
  saveFormBtn: {
    marginHorizontal: 0,
    marginTop: 20,
  },
  addButtonText: { color: '#FFFFFF', fontWeight: '900', fontSize: 14 },
  disabled: { opacity: 0.65 },
  list: { padding: 20, paddingTop: 5, paddingBottom: 35 },
  addressCard: {
    backgroundColor: '#FFFFFF',
    borderWidth: 1,
    borderColor: '#E2E8F0',
    borderRadius: 17,
    padding: 16,
    marginBottom: 13,
  },
  addressCardSelected: {
    borderColor: '#F97316',
    borderWidth: 1.5,
    backgroundColor: '#F8FAFC',
  },
  cardTop: {
    flexDirection: 'row',
    justifyContent: 'space-between',
    alignItems: 'center',
    marginBottom: 8,
    gap: 8,
  },
  badgesWrap: {
    flexDirection: 'row',
    alignItems: 'center',
    flexWrap: 'wrap',
    gap: 6,
    flex: 1,
  },
  labelBadge: {
    color: '#6B21A8',
    backgroundColor: '#F3E8FF',
    paddingHorizontal: 8,
    paddingVertical: 4,
    borderRadius: 8,
    fontSize: 10,
    fontWeight: '900',
  },
  defaultBadge: {
    color: '#B71F68',
    backgroundColor: '#FCE4EF',
    paddingHorizontal: 9,
    paddingVertical: 4,
    borderRadius: 8,
    fontSize: 9.5,
    fontWeight: '900',
  },
  activeLocBadge: {
    color: '#166534',
    backgroundColor: '#DCFCE7',
    paddingHorizontal: 8,
    paddingVertical: 4,
    borderRadius: 8,
    fontSize: 9.5,
    fontWeight: '900',
  },
  pinnedTag: {
    fontSize: 11,
    fontWeight: '800',
    color: '#0F766E',
  },
  unpinnedTag: {
    fontSize: 11,
    fontWeight: '800',
    color: '#B45309',
  },
  name: { color: '#0F2544', fontSize: 16, fontWeight: '900', marginBottom: 4 },
  detail: { color: '#64748B', fontSize: 13, lineHeight: 20 },
  actions: {
    flexDirection: 'row',
    alignItems: 'center',
    gap: 16,
    marginTop: 14,
    flexWrap: 'wrap',
  },
  deliverHereBtn: {
    backgroundColor: '#FCE4EF',
    paddingHorizontal: 11,
    paddingVertical: 6,
    borderRadius: 9,
  },
  deliverHereText: {
    color: '#B71F68',
    fontWeight: '900',
    fontSize: 12,
  },
  actionText: { color: '#0F2544', fontWeight: '800', fontSize: 12 },
  deleteText: { color: '#C02D59', fontWeight: '800', fontSize: 12 },
  empty: { alignItems: 'center', padding: 35 },
  loadingWrap: { alignItems: 'center', padding: 40, gap: 10 },
  emptyEmoji: { fontSize: 45 },
  emptyTitle: {
    color: '#0F2544',
    fontSize: 17,
    fontWeight: '900',
    marginTop: 12,
    textAlign: 'center',
  },
  emptyText: {
    color: '#64748B',
    textAlign: 'center',
    marginTop: 8,
    fontSize: 13,
    lineHeight: 19,
  },
  authPromptCard: {
    margin: 20,
    backgroundColor: '#FFFFFF',
    borderWidth: 1,
    borderColor: '#E2E8F0',
    borderRadius: 18,
    padding: 24,
    alignItems: 'center',
  },
  loginBtn: {
    marginTop: 16,
    backgroundColor: '#F97316',
    paddingHorizontal: 22,
    paddingVertical: 13,
    borderRadius: 13,
  },
  loginBtnText: {
    color: '#FFFFFF',
    fontWeight: '900',
    fontSize: 14,
  },
  errorBanner: {
    flexDirection: 'row',
    alignItems: 'center',
    justifyContent: 'space-between',
    marginHorizontal: 20,
    marginBottom: 8,
    padding: 12,
    borderRadius: 12,
    backgroundColor: '#FEF2F2',
    borderWidth: 1,
    borderColor: '#FECACA',
  },
  errorBannerText: {
    flex: 1,
    color: '#991B1B',
    fontSize: 12.5,
    fontWeight: '700',
  },
  retryText: {
    color: '#0F2544',
    fontWeight: '900',
    fontSize: 12.5,
    marginLeft: 10,
  },
  formContent: { padding: 20, paddingBottom: 40 },
  formTitle: {
    fontSize: 21,
    fontWeight: '900',
    color: '#0F2544',
    marginBottom: 8,
  },
  formErrorBox: {
    backgroundColor: '#FEF2F2',
    borderWidth: 1,
    borderColor: '#FECACA',
    borderRadius: 11,
    padding: 11,
    marginBottom: 8,
  },
  formErrorText: {
    color: '#991B1B',
    fontSize: 12.5,
    fontWeight: '700',
    lineHeight: 18,
  },
  label: {
    color: '#1E293B',
    fontSize: 13,
    fontWeight: '800',
    marginTop: 13,
    marginBottom: 7,
  },
  labelRow: {
    flexDirection: 'row',
    flexWrap: 'wrap',
    gap: 10,
  },
  labelChip: {
    paddingHorizontal: 16,
    paddingVertical: 8,
    borderRadius: 999,
    borderWidth: 1,
    borderColor: '#E2E8F0',
    backgroundColor: '#FFFFFF',
  },
  labelChipActive: {
    backgroundColor: '#F97316',
    borderColor: '#F97316',
  },
  labelChipText: {
    fontSize: 12.5,
    fontWeight: '800',
    color: '#1E293B',
  },
  labelChipTextActive: {
    color: '#FFFFFF',
  },
  row: {
    flexDirection: 'row',
    flexWrap: 'wrap',
    gap: 10,
  },
  halfCol: {
    flex: 1,
    minWidth: 126,
  },
  input: {
    minWidth: 0,
    backgroundColor: '#FFFFFF',
    borderWidth: 1,
    borderColor: '#E2E8F0',
    borderRadius: 13,
    padding: 14,
    color: '#0F2544',
    fontSize: 14,
  },
  multiline: { minHeight: 85, textAlignVertical: 'top' },
  defaultToggleRow: {
    flexDirection: 'row',
    alignItems: 'center',
    gap: 10,
    marginTop: 16,
  },
  defaultToggleBox: {
    fontSize: 18,
    color: '#0F2544',
  },
  defaultToggleText: {
    fontSize: 13.5,
    fontWeight: '700',
    color: '#0F2544',
  },
  cancelButton: { alignItems: 'center', padding: 14 },
  cancelText: { color: '#8D5471', fontWeight: '800' },
});

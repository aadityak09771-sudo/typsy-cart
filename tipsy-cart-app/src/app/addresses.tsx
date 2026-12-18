import React, { useCallback, useState } from 'react';
import {
  ActivityIndicator,
  Alert,
  FlatList,
  KeyboardAvoidingView,
  Platform,
  Pressable,
  RefreshControl,
  SafeAreaView,
  ScrollView,
  StatusBar,
  StyleSheet,
  Text,
  TextInput,
  View,
} from 'react-native';
import { useFocusEffect, useRouter } from 'expo-router';

import {
  LocationPinControls,
  ResolvedLocationFields,
} from '@/components/location-pin-controls';
import { useStore } from '@/context/store-context';
import { parseApiError } from '@/services/api';
import {
  AddressLabel,
  CustomerAddressRecord,
  hasValidCoords,
  normalizeAddressLabel,
} from '@/services/location';

type AddressFormState = {
  label: AddressLabel;
  full_name: string;
  phone: string;
  address_line: string;
  landmark: string;
  city: string;
  state: string;
  pincode: string;
  latitude: string;
  longitude: string;
  is_default: boolean;
};

const EMPTY_FORM: AddressFormState = {
  label: 'Home',
  full_name: '',
  phone: '',
  address_line: '',
  landmark: '',
  city: 'Kanpur',
  state: 'Uttar Pradesh',
  pincode: '',
  latitude: '',
  longitude: '',
  is_default: false,
};

const LABEL_OPTIONS: AddressLabel[] = ['Home', 'Work', 'Other'];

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
  } = useStore();

  const [refreshing, setRefreshing] = useState(false);
  const [formVisible, setFormVisible] = useState(false);
  const [editingId, setEditingId] = useState<number | null>(null);
  const [saving, setSaving] = useState(false);
  const [busyAddressId, setBusyAddressId] = useState<number | null>(null);
  const [formError, setFormError] = useState('');
  const [form, setForm] = useState<AddressFormState>(EMPTY_FORM);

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
    setForm((current) => ({ ...current, [field]: value }));
  }

  function openAddForm() {
    setEditingId(null);
    setFormError('');
    setForm({
      ...EMPTY_FORM,
      city: selectedLocation?.city || 'Kanpur',
      state: selectedLocation?.state || 'Uttar Pradesh',
      pincode: selectedLocation?.pincode || '',
      address_line: selectedLocation?.address_line || '',
      latitude: selectedLocation?.latitude || '',
      longitude: selectedLocation?.longitude || '',
      is_default: addresses.length === 0,
    });
    setFormVisible(true);
  }

  function openEditForm(item: CustomerAddressRecord) {
    setEditingId(item.id);
    setFormError('');
    setForm({
      label: normalizeAddressLabel(item.label),
      full_name: item.full_name,
      phone: item.phone.replace(/\D/g, '').slice(0, 10),
      address_line: item.address_line,
      landmark: item.landmark || '',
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
    setForm((current) => ({
      ...current,
      city: resolved.city || current.city,
      state: resolved.state || current.state,
      pincode: resolved.overwriteEmptyFields
        ? resolved.pincode ?? ''
        : resolved.pincode || current.pincode,
      address_line: resolved.overwriteEmptyFields
        ? resolved.address_line ?? ''
        : resolved.address_line || current.address_line,
    }));
  }

  async function handleSave() {
    if (saving) {
      return;
    }
    setFormError('');

    const fullName = form.full_name.trim();
    const phone = form.phone.replace(/\D/g, '');
    const addressLine = form.address_line.trim();
    const landmark = form.landmark.trim();
    const city = form.city.trim();
    const state = form.state.trim();
    const pincode = form.pincode.trim();

    if (!fullName || !phone || !addressLine || !city || !state || !pincode) {
      const msg = 'Saari required address details fill karein.';
      setFormError(msg);
      Alert.alert('Missing details', msg);
      return;
    }

    if (fullName.length > 150 || addressLine.length > 255) {
      const msg = 'Name ya address bahut lamba hai.';
      setFormError(msg);
      Alert.alert('Invalid details', msg);
      return;
    }

    if (!/^[6-9]\d{9}$/.test(phone)) {
      const msg = 'Valid 10-digit Indian mobile number enter karein.';
      setFormError(msg);
      Alert.alert('Invalid phone', msg);
      return;
    }

    if (!/^\d{6}$/.test(pincode)) {
      const msg = '6-digit PIN code enter karein.';
      setFormError(msg);
      Alert.alert('Invalid pincode', msg);
      return;
    }

    if (!hasValidCoords(form.latitude, form.longitude)) {
      const msg =
        'Delivery eligibility (10 km Kanpur) verify karne ke liye upar GPS use karein, Kanpur area chip select karein, ya coordinates pin karein.';
      setFormError(msg);
      Alert.alert('Delivery Pin Required', msg);
      return;
    }

    try {
      setSaving(true);
      await saveAddress(
        {
          label: form.label,
          full_name: fullName,
          phone,
          address_line: addressLine,
          landmark,
          city,
          state,
          pincode,
          latitude: form.latitude.trim(),
          longitude: form.longitude.trim(),
          is_default: form.is_default,
        },
        editingId
      );

      setFormVisible(false);
      setEditingId(null);
      setForm(EMPTY_FORM);
      Alert.alert(
        'Success',
        editingId
          ? 'Address update ho gaya aur aapke account ke saath sync hai.'
          : 'Address save ho gaya aur aapke account ke saath sync hai!'
      );
    } catch (error) {
      const parsed = parseApiError(error, 'Address save nahi ho paaya.');
      setFormError(parsed.message);
      Alert.alert('Address Validation', parsed.message);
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
        Alert.alert(
          'Delivery Unavailable',
          `${res.error || 'TipsyCart currently delivers only in selected areas of Kanpur.'}${distText}`
        );
        return;
      }

      Alert.alert(
        'Delivery Location Updated',
        `Delivering to ${res.location.display}${
          typeof res.distance_km === 'number' ? ` (${res.distance_km} km away)` : ''
        }.`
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
    } catch (error) {
      const parsed = parseApiError(error, 'Default address set nahi ho paaya.');
      Alert.alert('Error', parsed.message);
    } finally {
      setBusyAddressId(null);
    }
  }

  function handleDelete(item: CustomerAddressRecord) {
    Alert.alert('Delete address?', 'Kya aap yeh saved address delete karna chahte hain?', [
      { text: 'Cancel', style: 'cancel' },
      {
        text: 'Delete',
        style: 'destructive',
        onPress: () => {
          void (async () => {
            setBusyAddressId(item.id);
            try {
              await removeAddress(item.id);
            } catch (error) {
              const parsed = parseApiError(error, 'Address delete nahi ho paaya.');
              Alert.alert('Error', parsed.message);
            } finally {
              setBusyAddressId(null);
            }
          })();
        },
      },
    ]);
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
    <SafeAreaView style={styles.safeArea}>
      <StatusBar barStyle="dark-content" />

      <View style={styles.header}>
        <Pressable
          onPress={() => {
            if (formVisible && !saving) {
              setFormVisible(false);
              return;
            }
            router.back();
          }}
        >
          <Text style={styles.back}>‹</Text>
        </Pressable>
        <Text style={styles.title}>Saved Addresses</Text>
        <Pressable style={styles.cartPillBtn} onPress={openCart} hitSlop={8}>
          <Text style={styles.cartPillText}>
            🛒 {cartCount > 0 ? `(${cartCount})` : ''}
          </Text>
        </Pressable>
      </View>

      {addressesAuthRequired ? (
        <View style={styles.authPromptCard}>
          <Text style={styles.emptyEmoji}>📍</Text>
          <Text style={styles.emptyTitle}>Login to Sync Saved Addresses</Text>
          <Text style={styles.emptyText}>
            Aapke saved delivery addresses TipsyCart website aur app dono par
            automatically sync hote hain. Login karke addresses manage karein.
          </Text>
          <Pressable
            style={styles.loginBtn}
            onPress={() => router.push('/login')}
          >
            <Text style={styles.loginBtnText}>Login with Email OTP</Text>
          </Pressable>
        </View>
      ) : !formVisible ? (
        <>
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
              <ActivityIndicator size="large" color="#D63384" />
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
                  colors={['#D63384']}
                  tintColor="#D63384"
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
        </>
      ) : (
        <KeyboardAvoidingView
          style={{ flex: 1 }}
          behavior={Platform.OS === 'ios' ? 'padding' : undefined}
        >
          <ScrollView
            contentContainerStyle={styles.formContent}
            keyboardShouldPersistTaps="handled"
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

            <Text style={styles.label}>House No. / Street / Area *</Text>
            <TextInput
              style={[styles.input, styles.multiline]}
              value={form.address_line}
              onChangeText={(value) => updateField('address_line', value)}
              placeholder="House number, building, street, area"
              multiline
              maxLength={255}
              editable={!saving}
            />

            <Text style={styles.label}>Nearby Landmark (Optional)</Text>
            <TextInput
              style={styles.input}
              value={form.landmark}
              onChangeText={(value) => updateField('landmark', value)}
              placeholder="Near temple, park, school, main road"
              maxLength={150}
              editable={!saving}
            />

            <View style={styles.row}>
              <View style={styles.halfCol}>
                <Text style={styles.label}>City *</Text>
                <TextInput
                  style={styles.input}
                  value={form.city}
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

            <Text style={styles.label}>State *</Text>
            <TextInput
              style={styles.input}
              value={form.state}
              onChangeText={(value) => updateField('state', value)}
              placeholder="Uttar Pradesh"
              maxLength={100}
              editable={!saving}
            />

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
    </SafeAreaView>
  );
}

const styles = StyleSheet.create({
  safeArea: { flex: 1, backgroundColor: '#FFF8FA' },
  header: {
    flexDirection: 'row',
    alignItems: 'center',
    justifyContent: 'space-between',
    padding: 18,
    borderBottomWidth: 1,
    borderBottomColor: '#F1DFE8',
    backgroundColor: '#FFFFFF',
  },
  back: { fontSize: 32, color: '#C21868', lineHeight: 34 },
  title: { fontSize: 20, fontWeight: '900', color: '#351B2A' },
  cartPillBtn: {
    backgroundColor: '#FDF2F8',
    borderWidth: 1,
    borderColor: '#FBCFE8',
    borderRadius: 999,
    paddingHorizontal: 10,
    paddingVertical: 5,
  },
  cartPillText: { color: '#A51655', fontSize: 12, fontWeight: '800' },
  intro: { padding: 20, paddingBottom: 8 },
  introTitle: { fontSize: 19, fontWeight: '900', color: '#351B2A' },
  introText: { color: '#806676', marginTop: 6, fontSize: 13, lineHeight: 19 },
  addButton: {
    backgroundColor: '#D63384',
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
    borderColor: '#F0DFE8',
    borderRadius: 17,
    padding: 16,
    marginBottom: 13,
  },
  addressCardSelected: {
    borderColor: '#D63384',
    borderWidth: 1.5,
    backgroundColor: '#FFF5F9',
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
  name: { color: '#351B2A', fontSize: 16, fontWeight: '900', marginBottom: 4 },
  detail: { color: '#806676', fontSize: 13, lineHeight: 20 },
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
  actionText: { color: '#C21868', fontWeight: '800', fontSize: 12 },
  deleteText: { color: '#C02D59', fontWeight: '800', fontSize: 12 },
  empty: { alignItems: 'center', padding: 35 },
  loadingWrap: { alignItems: 'center', padding: 40, gap: 10 },
  emptyEmoji: { fontSize: 45 },
  emptyTitle: {
    color: '#351B2A',
    fontSize: 17,
    fontWeight: '900',
    marginTop: 12,
    textAlign: 'center',
  },
  emptyText: {
    color: '#806676',
    textAlign: 'center',
    marginTop: 8,
    fontSize: 13,
    lineHeight: 19,
  },
  authPromptCard: {
    margin: 20,
    backgroundColor: '#FFFFFF',
    borderWidth: 1,
    borderColor: '#F0DFE8',
    borderRadius: 18,
    padding: 24,
    alignItems: 'center',
  },
  loginBtn: {
    marginTop: 16,
    backgroundColor: '#D63384',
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
    color: '#C21868',
    fontWeight: '900',
    fontSize: 12.5,
    marginLeft: 10,
  },
  formContent: { padding: 20, paddingBottom: 40 },
  formTitle: {
    fontSize: 21,
    fontWeight: '900',
    color: '#351B2A',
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
    color: '#513347',
    fontSize: 13,
    fontWeight: '800',
    marginTop: 13,
    marginBottom: 7,
  },
  labelRow: {
    flexDirection: 'row',
    gap: 10,
  },
  labelChip: {
    paddingHorizontal: 16,
    paddingVertical: 8,
    borderRadius: 999,
    borderWidth: 1,
    borderColor: '#E9D4E0',
    backgroundColor: '#FFFFFF',
  },
  labelChipActive: {
    backgroundColor: '#D63384',
    borderColor: '#D63384',
  },
  labelChipText: {
    fontSize: 12.5,
    fontWeight: '800',
    color: '#513347',
  },
  labelChipTextActive: {
    color: '#FFFFFF',
  },
  row: {
    flexDirection: 'row',
    gap: 10,
  },
  halfCol: {
    flex: 1,
  },
  input: {
    backgroundColor: '#FFFFFF',
    borderWidth: 1,
    borderColor: '#E9D4E0',
    borderRadius: 13,
    padding: 14,
    color: '#351B2A',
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
    color: '#C21868',
  },
  defaultToggleText: {
    fontSize: 13.5,
    fontWeight: '700',
    color: '#351B2A',
  },
  cancelButton: { alignItems: 'center', padding: 14 },
  cancelText: { color: '#8D5471', fontWeight: '800' },
});

/**
 * إنترنت الأشياء — IoT Screen
 */
import React, { useEffect, useState, useCallback } from 'react';
import {
  View, Text, StyleSheet, ScrollView, FlatList,
  TouchableOpacity, RefreshControl, Alert, Switch,
} from 'react-native';
import { Colors, Spacing, FontSize, Radius, Shadow } from '../../constants/theme';
import { Card, SectionHeader, Badge, Loader, EmptyState } from '../../components/ui';
import api from '../../services/api';

interface IoTDevice {
  id: number;
  name: string;
  device_type: 'sensor' | 'meter' | 'camera' | 'lock' | 'hvac' | 'light';
  property_name: string;
  unit_number?: string;
  is_online: boolean;
  is_active: boolean;
  last_reading?: string;
  last_value?: number;
  unit_measure?: string;
  battery_level?: number;
  alerts: number;
}

const DEVICE_ICONS: Record<string, string> = {
  sensor:  '', meter:  '', camera: '',
  lock:    '', hvac:   '', light:  '',
};

const DEVICE_LABELS: Record<string, string> = {
  sensor: 'حساس', meter: 'عداد', camera: 'كاميرا',
  lock: 'قفل ذكي', hvac: 'تكييف', light: 'إضاءة',
};

export default function IoTScreen() {
  const [devices, setDevices]       = useState<IoTDevice[]>([]);
  const [loading, setLoading]       = useState(true);
  const [refreshing, setRefreshing] = useState(false);
  const [filterType, setFilterType] = useState<string | null>(null);

  const load = useCallback(async () => {
    try {
      const res = await api.get('/iot/devices', {
        params: { device_type: filterType || undefined },
      });
      setDevices(res.data?.items ?? res.data ?? []);
    } catch { console.error('IoT load error'); }
    finally { setLoading(false); setRefreshing(false); }
  }, [filterType]);

  useEffect(() => { load(); }, [load]);

  const toggleDevice = async (device: IoTDevice) => {
    Alert.alert(
      device.is_active ? 'إيقاف الجهاز' : 'تشغيل الجهاز',
      `هل تريد ${device.is_active ? 'إيقاف' : 'تشغيل'} ${device.name}؟`,
      [
        { text: 'إلغاء', style: 'cancel' },
        {
          text: 'تأكيد',
          onPress: async () => {
            try {
              await api.patch(`/iot/devices/${device.id}`, { is_active: !device.is_active });
              setDevices(prev =>
                prev.map(d => d.id === device.id ? { ...d, is_active: !d.is_active } : d));
            } catch {
              Alert.alert('خطأ', 'فشل التحكم بالجهاز');
            }
          },
        },
      ],
    );
  };

  const onlineCount  = devices.filter(d => d.is_online).length;
  const alertsCount  = devices.reduce((a, d) => a + (d.alerts ?? 0), 0);
  const deviceTypes  = Array.from(new Set(devices.map(d => d.device_type)));

  if (loading) return <Loader />;

  return (
    <ScrollView
      style={styles.root}
      showsVerticalScrollIndicator={false}
      refreshControl={
        <RefreshControl refreshing={refreshing}
          onRefresh={() => { setRefreshing(true); load(); }}
          colors={[Colors.primary]} tintColor={Colors.primary} />
      }
    >
      {/* Summary Cards */}
      <View style={styles.summaryRow}>
        <Card style={[styles.summaryCard, { borderTopColor: Colors.success, borderTopWidth: 3 }]}>
          <Text style={styles.summaryIcon}></Text>
          <Text style={styles.summaryValue}>{onlineCount}</Text>
          <Text style={styles.summaryLabel}>متصل</Text>
        </Card>
        <Card style={[styles.summaryCard, { borderTopColor: Colors.textMuted, borderTopWidth: 3 }]}>
          <Text style={styles.summaryIcon}></Text>
          <Text style={styles.summaryValue}>{devices.length - onlineCount}</Text>
          <Text style={styles.summaryLabel}>غير متصل</Text>
        </Card>
        <Card style={[styles.summaryCard, { borderTopColor: Colors.error, borderTopWidth: 3 }]}>
          <Text style={styles.summaryIcon}></Text>
          <Text style={styles.summaryValue}>{alertsCount}</Text>
          <Text style={styles.summaryLabel}>تنبيهات</Text>
        </Card>
        <Card style={[styles.summaryCard, { borderTopColor: Colors.primary, borderTopWidth: 3 }]}>
          <Text style={styles.summaryIcon}></Text>
          <Text style={styles.summaryValue}>{devices.length}</Text>
          <Text style={styles.summaryLabel}>إجمالي</Text>
        </Card>
      </View>

      {/* Type Filter */}
      {deviceTypes.length > 0 && (
        <>
          <SectionHeader title="تصفية حسب النوع" />
          <ScrollView horizontal showsHorizontalScrollIndicator={false}
            contentContainerStyle={styles.filterRow}>
            {[null, ...deviceTypes].map(t => (
              <TouchableOpacity
                key={t ?? 'all'}
                style={[styles.chip, filterType === t && styles.chipActive]}
                onPress={() => setFilterType(t)}
              >
                <Text style={[styles.chipText, filterType === t && styles.chipTextActive]}>
                  {t ? `${DEVICE_ICONS[t]} ${DEVICE_LABELS[t]}` : ' الكل'}
                </Text>
              </TouchableOpacity>
            ))}
          </ScrollView>
        </>
      )}

      {/* Devices List */}
      <SectionHeader title="الأجهزة" />
      {devices.length === 0
        ? <EmptyState icon="" title="لا توجد أجهزة مسجّلة" />
        : devices.map(device => (
          <Card key={device.id} style={styles.deviceCard}>
            <View style={styles.deviceHeader}>
              <View style={styles.deviceLeft}>
                <View style={[styles.deviceIconBg,
                  { backgroundColor: device.is_online ? Colors.success + '20' : Colors.border }]}>
                  <Text style={styles.deviceIcon}>{DEVICE_ICONS[device.device_type]}</Text>
                </View>
                <View>
                  <Text style={styles.deviceName}>{device.name}</Text>
                  <Text style={styles.deviceType}>{DEVICE_LABELS[device.device_type]}</Text>
                  <Text style={styles.deviceLocation}>
                     {device.property_name}{device.unit_number ? ` — ${device.unit_number}` : ''}
                  </Text>
                </View>
              </View>
              <View style={styles.deviceRight}>
                <View style={styles.statusRow}>
                  <View style={[styles.onlineDot,
                    { backgroundColor: device.is_online ? Colors.success : Colors.textMuted }]} />
                  <Text style={styles.statusText}>
                    {device.is_online ? 'متصل' : 'غير متصل'}
                  </Text>
                </View>
                {(device.device_type === 'lock' || device.device_type === 'light' || device.device_type === 'hvac') && (
                  <Switch
                    value={device.is_active}
                    onValueChange={() => toggleDevice(device)}
                    trackColor={{ false: Colors.border, true: Colors.primary + '60' }}
                    thumbColor={device.is_active ? Colors.primary : Colors.textMuted}
                  />
                )}
              </View>
            </View>

            {/* Reading */}
            {device.last_value !== undefined && (
              <View style={styles.readingRow}>
                <Text style={styles.readingLabel}>آخر قراءة:</Text>
                <Text style={styles.readingValue}>
                  {device.last_value} {device.unit_measure ?? ''}
                </Text>
                {device.last_reading && (
                  <Text style={styles.readingTime}>
                    {new Date(device.last_reading).toLocaleTimeString('ar-QA')}
                  </Text>
                )}
              </View>
            )}

            {/* Battery */}
            {device.battery_level !== undefined && (
              <View style={styles.batteryRow}>
                <Text style={styles.batteryIcon}>
                  {device.battery_level > 60 ? '' : device.battery_level > 20 ? '' : ''}
                </Text>
                <View style={styles.batteryBar}>
                  <View style={[styles.batteryFill,
                    {
                      width: `${device.battery_level}%` as any,
                      backgroundColor: device.battery_level > 60 ? Colors.success
                        : device.battery_level > 20 ? Colors.warning : Colors.error,
                    }]} />
                </View>
                <Text style={styles.batteryPct}>{device.battery_level}%</Text>
              </View>
            )}

            {/* Alerts */}
            {device.alerts > 0 && (
              <View style={styles.alertBadge}>
                <Text style={styles.alertText}> {device.alerts} تنبيه نشط</Text>
              </View>
            )}
          </Card>
        ))
      }

      <View style={{ height: Spacing.xl }} />
    </ScrollView>
  );
}

const styles = StyleSheet.create({
  root:          { flex: 1, backgroundColor: Colors.bg },
  summaryRow:    { flexDirection: 'row', padding: Spacing.md, gap: Spacing.sm },
  summaryCard:   { flex: 1, alignItems: 'center', padding: Spacing.sm },
  summaryIcon:   { fontSize: 18, marginBottom: 2 },
  summaryValue:  { fontSize: FontSize.xl, fontWeight: '800', color: Colors.textPrimary },
  summaryLabel:  { fontSize: FontSize.xs, color: Colors.textMuted },
  filterRow:     { paddingHorizontal: Spacing.md, paddingBottom: Spacing.sm, gap: Spacing.xs },
  chip:          {
    paddingHorizontal: Spacing.sm, paddingVertical: 6,
    borderRadius: Radius.full, backgroundColor: Colors.white,
    borderWidth: 1, borderColor: Colors.border,
  },
  chipActive:    { backgroundColor: Colors.primary, borderColor: Colors.primary },
  chipText:      { fontSize: FontSize.sm, color: Colors.textSecondary },
  chipTextActive: { color: Colors.white, fontWeight: '600' },
  deviceCard:    { marginHorizontal: Spacing.md, marginBottom: Spacing.sm, gap: Spacing.sm },
  deviceHeader:  { flexDirection: 'row', justifyContent: 'space-between', alignItems: 'flex-start' },
  deviceLeft:    { flexDirection: 'row', gap: Spacing.sm, flex: 1 },
  deviceIconBg:  {
    width: 48, height: 48, borderRadius: Radius.md,
    alignItems: 'center', justifyContent: 'center',
  },
  deviceIcon:    { fontSize: 24 },
  deviceName:    { fontSize: FontSize.md, fontWeight: '700', color: Colors.textPrimary },
  deviceType:    { fontSize: FontSize.xs, color: Colors.textMuted },
  deviceLocation: { fontSize: FontSize.xs, color: Colors.info, marginTop: 2 },
  deviceRight:   { alignItems: 'flex-end', gap: 6 },
  statusRow:     { flexDirection: 'row', alignItems: 'center', gap: 4 },
  onlineDot:     { width: 8, height: 8, borderRadius: 4 },
  statusText:    { fontSize: FontSize.xs, color: Colors.textMuted },
  readingRow:    {
    flexDirection: 'row', alignItems: 'center', gap: Spacing.sm,
    backgroundColor: Colors.bg, borderRadius: Radius.sm, padding: Spacing.xs,
  },
  readingLabel:  { fontSize: FontSize.sm, color: Colors.textMuted },
  readingValue:  { fontSize: FontSize.sm, fontWeight: '700', color: Colors.primary, flex: 1 },
  readingTime:   { fontSize: FontSize.xs, color: Colors.textMuted },
  batteryRow:    { flexDirection: 'row', alignItems: 'center', gap: Spacing.xs },
  batteryIcon:   { fontSize: 14 },
  batteryBar:    { flex: 1, height: 6, backgroundColor: Colors.border, borderRadius: 3, overflow: 'hidden' },
  batteryFill:   { height: '100%', borderRadius: 3 },
  batteryPct:    { fontSize: FontSize.xs, color: Colors.textMuted, width: 32, textAlign: 'right' },
  alertBadge:    {
    backgroundColor: Colors.errorBg ?? Colors.error + '15',
    borderRadius: Radius.sm, padding: Spacing.xs,
  },
  alertText:     { fontSize: FontSize.xs, color: Colors.error, fontWeight: '600' },
});

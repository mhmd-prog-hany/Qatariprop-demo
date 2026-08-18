/**
 * تفاصيل العقار
 */
import React, { useEffect, useState } from 'react';
import {
  View, Text, StyleSheet, ScrollView,
  TouchableOpacity, ActivityIndicator,
} from 'react-native';
import { useLocalSearchParams, useRouter } from 'expo-router';
import { Colors, Spacing, FontSize, Radius, Shadow } from '../../constants/theme';
import { Badge, Card, Row, SectionHeader, Loader } from '../../components/ui';
import { propertiesApi } from '../../services/api';

export default function PropertyDetailScreen() {
  const { id } = useLocalSearchParams<{ id: string }>();
  const router  = useRouter();
  const [prop, setProp] = useState<any>(null);
  const [loading, setLoading] = useState(true);

  useEffect(() => {
    propertiesApi.get(Number(id))
      .then(setProp)
      .catch(console.error)
      .finally(() => setLoading(false));
  }, [id]);

  if (loading) return <Loader />;
  if (!prop)   return (
    <View style={styles.center}>
      <Text style={styles.notFound}>لم يتم العثور على العقار</Text>
    </View>
  );

  const statusColor: Record<string, string> = {
    vacant:      Colors.success,
    occupied:    Colors.primaryLight,
    maintenance: Colors.warning,
    inactive:    Colors.textMuted,
  };
  const statusLabel: Record<string, string> = {
    vacant:      'شاغر',
    occupied:    'مشغول',
    maintenance: 'صيانة',
    inactive:    'غير نشط',
  };

  return (
    <ScrollView style={styles.root} showsVerticalScrollIndicator={false}>
      {/* Hero */}
      <View style={styles.hero}>
        <Text style={styles.heroIcon}></Text>
        <Text style={styles.heroName}>{prop.name_ar || prop.name}</Text>
        <Badge
          label={statusLabel[prop.status] || prop.status}
          color={statusColor[prop.status] || Colors.textMuted}
        />
        {prop.qrec_registration_number && (
          <Text style={styles.qrec}>
            رقم QREC: {prop.qrec_registration_number}
          </Text>
        )}
      </View>

      {/* Stats row */}
      <View style={styles.statsRow}>
        {[
          { label: 'الوحدات الكلية', value: prop.total_units ?? '-', icon: '' },
          { label: 'مشغولة',         value: prop.occupied_units ?? '-', icon: '' },
          { label: 'شاغرة',          value: prop.vacant_units   ?? '-', icon: '' },
          { label: 'الطوابق',        value: prop.floors          ?? '-', icon: '' },
        ].map((s) => (
          <View key={s.label} style={styles.statBox}>
            <Text style={styles.statIcon}>{s.icon}</Text>
            <Text style={styles.statVal}>{s.value}</Text>
            <Text style={styles.statLbl}>{s.label}</Text>
          </View>
        ))}
      </View>

      {/* Info */}
      <SectionHeader title="معلومات العقار" />
      <Card style={styles.infoCard}>
        <InfoRow label="النوع"      value={prop.property_type} />
        <InfoRow label="المدينة"    value={prop.city} />
        <InfoRow label="الحي"       value={prop.district} />
        <InfoRow label="الشارع"     value={prop.street} />
        <InfoRow label="المساحة"    value={prop.total_area ? `${prop.total_area} م²` : '-'} />
        <InfoRow label="سنة البناء" value={prop.construction_year} />
        <InfoRow label="مدير العقار" value={prop.property_manager_name} />
      </Card>

      {/* Financial */}
      <SectionHeader title="المعلومات المالية" />
      <Card style={styles.infoCard}>
        <InfoRow label="الإيجار الشهري" value={
          prop.monthly_rent ? `${prop.monthly_rent.toLocaleString()} ر.ق` : '-'
        } />
        <InfoRow label="الإيجار السنوي" value={
          prop.annual_rent ? `${prop.annual_rent.toLocaleString()} ر.ق` : '-'
        } />
        <InfoRow label="الودائع الكلية" value={
          prop.total_deposits ? `${prop.total_deposits.toLocaleString()} ر.ق` : '-'
        } />
        <InfoRow label="متوسط الإيجار/م²" value={
          prop.rent_per_sqm ? `${prop.rent_per_sqm.toFixed(1)} ر.ق` : '-'
        } />
      </Card>

      {/* Description */}
      {prop.description && (
        <>
          <SectionHeader title="الوصف" />
          <Card>
            <Text style={styles.desc}>{prop.description}</Text>
          </Card>
        </>
      )}

      <View style={{ height: 40 }} />
    </ScrollView>
  );
}

const InfoRow = ({ label, value }: { label: string; value?: any }) => (
  <Row style={styles.infoRow}>
    <Text style={styles.infoLabel}>{label}</Text>
    <Text style={styles.infoValue}>{value ?? '-'}</Text>
  </Row>
);

const styles = StyleSheet.create({
  root:   { flex: 1, backgroundColor: Colors.bg },
  center: { flex: 1, alignItems: 'center', justifyContent: 'center' },
  notFound: { fontSize: FontSize.lg, color: Colors.textMuted },

  hero: {
    backgroundColor: Colors.primary,
    alignItems: 'center',
    paddingTop: 40,
    paddingBottom: 32,
    paddingHorizontal: Spacing.lg,
  },
  heroIcon: { fontSize: 48, marginBottom: 12 },
  heroName: {
    fontSize: FontSize.xl, fontWeight: '800',
    color: Colors.white, textAlign: 'center', marginBottom: 8,
  },
  qrec: { color: 'rgba(255,255,255,0.65)', fontSize: FontSize.xs, marginTop: 8 },

  statsRow: {
    flexDirection: 'row',
    backgroundColor: Colors.white,
    paddingVertical: Spacing.md,
    borderBottomWidth: 1,
    borderBottomColor: Colors.divider,
    marginBottom: Spacing.sm,
  },
  statBox:  { flex: 1, alignItems: 'center' },
  statIcon: { fontSize: 20 },
  statVal:  { fontSize: FontSize.xl, fontWeight: '800', color: Colors.primary },
  statLbl:  { fontSize: FontSize.xs, color: Colors.textMuted, marginTop: 2 },

  infoCard: { marginHorizontal: Spacing.md, marginBottom: Spacing.sm },
  infoRow: {
    justifyContent: 'space-between',
    paddingVertical: 8,
    borderBottomWidth: 1,
    borderBottomColor: Colors.divider,
  },
  infoLabel: { fontSize: FontSize.sm, color: Colors.textSecondary, fontWeight: '500' },
  infoValue: { fontSize: FontSize.sm, color: Colors.textPrimary, fontWeight: '600' },

  desc: {
    fontSize: FontSize.sm,
    color: Colors.textPrimary,
    lineHeight: 22,
    textAlign: 'right',
  },
});

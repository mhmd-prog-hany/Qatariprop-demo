/**
 * بوابة الملاك — Owner Portal Screen
 */
import React, { useEffect, useState, useCallback } from 'react';
import {
  View, Text, StyleSheet, ScrollView, RefreshControl,
  TouchableOpacity, FlatList,
} from 'react-native';
import { Colors, Spacing, FontSize, Radius, Shadow } from '../../constants/theme';
import { Card, KpiCard, SectionHeader, Badge, Loader, EmptyState } from '../../components/ui';
import api from '../../services/api';

interface OwnerSummary {
  total_properties: number;
  occupied: number;
  vacant: number;
  monthly_revenue: number;
  pending_maintenance: number;
  occupancy_rate: number;
  properties: OwnerProperty[];
}

interface OwnerProperty {
  id: number;
  name: string;
  type: string;
  status: string;
  monthly_rent: number;
  tenant_name?: string;
  contract_end?: string;
}

export default function OwnerPortalScreen() {
  const [data, setData]         = useState<OwnerSummary | null>(null);
  const [loading, setLoading]   = useState(true);
  const [refreshing, setRefreshing] = useState(false);

  const load = useCallback(async () => {
    try {
      const res = await api.get('/owner-portal/summary');
      setData(res.data);
    } catch (e) {
      console.error(e);
    } finally {
      setLoading(false);
      setRefreshing(false);
    }
  }, []);

  useEffect(() => { load(); }, [load]);

  if (loading) return <Loader />;

  const statusColor = (s: string) => ({
    occupied: Colors.statusOccupied,
    vacant: Colors.statusVacant,
    maintenance: Colors.statusMaintenance,
  }[s] || Colors.textMuted);

  const statusLabel = (s: string) => ({
    occupied: 'مؤجّر',
    vacant: 'شاغر',
    maintenance: 'صيانة',
  }[s] || s);

  const fmtCurrency = (v: number) =>
    v >= 1_000_000 ? `${(v / 1_000_000).toFixed(1)}م ر.ق`
    : v >= 1_000   ? `${(v / 1_000).toFixed(0)}ك ر.ق`
    : `${v} ر.ق`;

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
      {/* Header Banner */}
      <View style={styles.banner}>
        <Text style={styles.bannerTitle}>بوابة الملاك</Text>
        <Text style={styles.bannerSub}>ملخص محفظتك العقارية</Text>
        <View style={styles.occupancyBadge}>
          <Text style={styles.occupancyText}>
            نسبة الإشغال: {data?.occupancy_rate?.toFixed(0) ?? 0}%
          </Text>
        </View>
      </View>

      {/* KPIs */}
      <View style={styles.kpiGrid}>
        <KpiCard icon="" label="إجمالي العقارات"
          value={data?.total_properties ?? 0} color={Colors.primary} />
        <KpiCard icon="" label="مؤجّرة"
          value={data?.occupied ?? 0} color={Colors.success} />
        <KpiCard icon="" label="شاغرة"
          value={data?.vacant ?? 0} color={Colors.warning} />
        <KpiCard icon="" label="إيراد شهري"
          value={fmtCurrency(data?.monthly_revenue ?? 0)} color={Colors.gold} />
      </View>

      {/* Properties List */}
      <SectionHeader title="عقاراتي" />
      {(data?.properties ?? []).length === 0
        ? <EmptyState icon="" title="لا توجد عقارات مسجّلة" />
        : (data?.properties ?? []).map(p => (
          <Card key={p.id} style={styles.propCard}>
            <View style={styles.propRow}>
              <View style={styles.propInfo}>
                <Text style={styles.propName}>{p.name}</Text>
                <Text style={styles.propType}>{p.type}</Text>
                {p.tenant_name
                  ? <Text style={styles.tenantName}> {p.tenant_name}</Text>
                  : null}
              </View>
              <View style={styles.propRight}>
                <Badge label={statusLabel(p.status)} color={statusColor(p.status)} />
                <Text style={styles.rentAmount}>
                  {fmtCurrency(p.monthly_rent)}/شهر
                </Text>
                {p.contract_end
                  ? <Text style={styles.contractEnd}>ينتهي: {p.contract_end}</Text>
                  : null}
              </View>
            </View>
          </Card>
        ))
      }

      {/* Maintenance Alert */}
      {(data?.pending_maintenance ?? 0) > 0 && (
        <Card style={styles.alertCard}>
          <Text style={styles.alertIcon}></Text>
          <Text style={styles.alertText}>
            يوجد {data?.pending_maintenance} طلب صيانة معلّق
          </Text>
        </Card>
      )}

      <View style={{ height: Spacing.xl }} />
    </ScrollView>
  );
}

const styles = StyleSheet.create({
  root:         { flex: 1, backgroundColor: Colors.bg },
  banner:       {
    backgroundColor: Colors.primary,
    padding: Spacing.lg,
    paddingTop: Spacing.xl,
  },
  bannerTitle:  { color: Colors.white, fontSize: FontSize.xl, fontWeight: '700' },
  bannerSub:    { color: Colors.white + 'cc', fontSize: FontSize.sm, marginTop: 4 },
  occupancyBadge: {
    marginTop: Spacing.sm,
    backgroundColor: Colors.white + '25',
    alignSelf: 'flex-start',
    paddingHorizontal: Spacing.sm,
    paddingVertical: 4,
    borderRadius: Radius.full,
  },
  occupancyText: { color: Colors.white, fontSize: FontSize.sm, fontWeight: '600' },
  kpiGrid:      {
    flexDirection: 'row', flexWrap: 'wrap',
    padding: Spacing.sm, gap: Spacing.sm,
  },
  propCard:     { marginHorizontal: Spacing.md, marginBottom: Spacing.sm },
  propRow:      { flexDirection: 'row', justifyContent: 'space-between', gap: Spacing.sm },
  propInfo:     { flex: 1 },
  propName:     { fontSize: FontSize.md, fontWeight: '600', color: Colors.textPrimary },
  propType:     { fontSize: FontSize.xs, color: Colors.textMuted, marginTop: 2 },
  tenantName:   { fontSize: FontSize.sm, color: Colors.info, marginTop: 4 },
  propRight:    { alignItems: 'flex-end', gap: 4 },
  rentAmount:   { fontSize: FontSize.sm, fontWeight: '700', color: Colors.primary, marginTop: 4 },
  contractEnd:  { fontSize: FontSize.xs, color: Colors.textMuted },
  alertCard:    {
    marginHorizontal: Spacing.md, marginBottom: Spacing.sm,
    backgroundColor: Colors.pendingBg,
    flexDirection: 'row', alignItems: 'center', gap: Spacing.sm,
  },
  alertIcon:    { fontSize: 20 },
  alertText:    { color: Colors.pendingText, fontSize: FontSize.sm, fontWeight: '600' },
});

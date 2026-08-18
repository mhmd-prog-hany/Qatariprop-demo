/**
 * شاشة الرئيسية - Dashboard
 */
import React, { useEffect, useState, useCallback } from 'react';
import {
  View, Text, StyleSheet, ScrollView, RefreshControl,
  TouchableOpacity, FlatList,
} from 'react-native';
import { useRouter } from 'expo-router';
import { StatusBar } from 'expo-status-bar';
import { Colors, Spacing, FontSize, Radius } from '../../constants/theme';
import { Card, KpiCard, SectionHeader, Badge, Loader, EmptyState, Row } from '../../components/ui';
import { dashboardApi, analyticsApi } from '../../services/api';
import { useAuthStore } from '../../services/authStore';
import { format } from 'date-fns';
import { ar } from 'date-fns/locale';

export default function DashboardScreen() {
  const router = useRouter();
  const { user, logout } = useAuthStore();
  const [summary, setSummary]     = useState<any>(null);
  const [kpis, setKpis]           = useState<any>(null);
  const [loading, setLoading]     = useState(true);
  const [refreshing, setRefreshing] = useState(false);

  const load = useCallback(async () => {
    try {
      const [s, k] = await Promise.all([
        dashboardApi.summary(),
        analyticsApi.kpis(),
      ]);
      setSummary(s);
      setKpis(k);
    } catch (e) {
      console.error(e);
    } finally {
      setLoading(false);
      setRefreshing(false);
    }
  }, []);

  useEffect(() => { load(); }, [load]);

  const onRefresh = () => { setRefreshing(true); load(); };

  const greeting = () => {
    const h = new Date().getHours();
    if (h < 12) return 'صباح الخير';
    if (h < 18) return 'مساء الخير';
    return 'مساء النور';
  };

  const formatCurrency = (v: number) =>
    v >= 1_000_000
      ? `${(v / 1_000_000).toFixed(1)}م`
      : v >= 1_000
      ? `${(v / 1_000).toFixed(0)}ك`
      : `${v}`;

  if (loading) return <Loader />;

  const recentPayments  = summary?.recent_payments  || [];
  const urgentMaint     = summary?.urgent_maintenance || [];
  const expiringContracts = summary?.expiring_contracts || [];

  return (
    <View style={styles.root}>
      <StatusBar style="light" />

      {/* Header */}
      <View style={styles.header}>
        <View>
          <Text style={styles.greeting}>{greeting()}</Text>
          <Text style={styles.userName}>
            {user?.first_name || user?.username || 'المدير'}
          </Text>
          <Text style={styles.date}>
            {format(new Date(), 'EEEE، d MMMM yyyy', { locale: ar })}
          </Text>
        </View>
        <TouchableOpacity style={styles.avatarBtn} onPress={() => {}}>
          <Text style={styles.avatarText}>
            {(user?.first_name || user?.username || 'م')[0].toUpperCase()}
          </Text>
        </TouchableOpacity>
      </View>

      <ScrollView
        style={styles.scroll}
        showsVerticalScrollIndicator={false}
        refreshControl={
          <RefreshControl refreshing={refreshing} onRefresh={onRefresh}
            colors={[Colors.primary]} tintColor={Colors.primary} />
        }
      >
        {/* KPI Grid */}
        <SectionHeader title="نظرة عامة" />
        <ScrollView horizontal showsHorizontalScrollIndicator={false}
          contentContainerStyle={styles.kpiRow}>
          <KpiCard
            label="إجمالي العقارات"
            value={kpis?.total_properties ?? '-'}
            icon=""
            color={Colors.primary}
          />
          <KpiCard
            label="نسبة الإشغال"
            value={kpis?.occupancy_rate != null ? `${kpis.occupancy_rate.toFixed(0)}%` : '-'}
            icon=""
            color={Colors.success}
          />
          <KpiCard
            label="إيرادات الشهر"
            value={kpis?.monthly_revenue != null ? `${formatCurrency(kpis.monthly_revenue)} ر.ق` : '-'}
            icon=""
            color={Colors.gold}
          />
          <KpiCard
            label="المستأجرون"
            value={kpis?.active_tenants ?? '-'}
            icon=""
            color={Colors.primaryLight}
          />
          <KpiCard
            label="المدفوعات المتأخرة"
            value={kpis?.overdue_payments ?? '-'}
            icon=""
            color={Colors.error}
          />
        </ScrollView>

        {/* Quick Actions */}
        <SectionHeader title="إجراءات سريعة" />
        <View style={styles.quickActions}>
          {[
            { label: 'العقارات', icon: '', route: '/(tabs)/properties' },
            { label: 'المستأجرون', icon: '', route: '/(tabs)/tenants' },
            { label: 'العقود', icon: '', route: '/(tabs)/contracts' },
            { label: 'المدفوعات', icon: '', route: '/(tabs)/payments' },
            { label: 'الصيانة', icon: '', route: '/(tabs)/maintenance' },
          ].map((a) => (
            <TouchableOpacity
              key={a.route}
              style={styles.qaBtn}
              onPress={() => router.push(a.route as any)}
              activeOpacity={0.7}
            >
              <Text style={styles.qaIcon}>{a.icon}</Text>
              <Text style={styles.qaLabel}>{a.label}</Text>
            </TouchableOpacity>
          ))}
        </View>

        {/* Urgent Maintenance */}
        {urgentMaint.length > 0 && (
          <>
            <SectionHeader
              title="صيانة عاجلة"
              action="عرض الكل"
              onAction={() => router.push('/(tabs)/maintenance')}
            />
            {urgentMaint.slice(0, 3).map((m: any) => (
              <Card key={m.id} style={styles.alertCard}>
                <Row>
                  <View style={styles.alertDot} />
                  <View style={{ flex: 1 }}>
                    <Text style={styles.alertTitle}>{m.title}</Text>
                    <Text style={styles.alertSub}>{m.property_name}</Text>
                  </View>
                  <Badge
                    label={m.priority === 'urgent' ? 'عاجل' : 'عالي'}
                    color={Colors.error}
                  />
                </Row>
              </Card>
            ))}
          </>
        )}

        {/* Expiring Contracts */}
        {expiringContracts.length > 0 && (
          <>
            <SectionHeader
              title="عقود تنتهي قريباً"
              action="عرض الكل"
              onAction={() => router.push('/(tabs)/contracts')}
            />
            {expiringContracts.slice(0, 3).map((c: any) => (
              <Card key={c.id}>
                <Row style={{ justifyContent: 'space-between' }}>
                  <View>
                    <Text style={styles.listTitle}>{c.tenant_name}</Text>
                    <Text style={styles.listSub}>{c.property_name}</Text>
                  </View>
                  <View style={{ alignItems: 'flex-end' }}>
                    <Badge label="ينتهي قريباً" color={Colors.warning} />
                    <Text style={styles.listDate}>
                      {c.end_date
                        ? format(new Date(c.end_date), 'dd/MM/yyyy')
                        : '-'}
                    </Text>
                  </View>
                </Row>
              </Card>
            ))}
          </>
        )}

        {/* Recent Payments */}
        {recentPayments.length > 0 && (
          <>
            <SectionHeader
              title="أحدث المدفوعات"
              action="عرض الكل"
              onAction={() => router.push('/(tabs)/payments')}
            />
            {recentPayments.slice(0, 5).map((p: any) => {
              const statusColor =
                p.status === 'paid'    ? Colors.success  :
                p.status === 'overdue' ? Colors.error    :
                Colors.warning;
              const statusLabel =
                p.status === 'paid'    ? 'مدفوع'   :
                p.status === 'overdue' ? 'متأخر'   :
                'معلق';
              return (
                <Card key={p.id}>
                  <Row style={{ justifyContent: 'space-between' }}>
                    <View>
                      <Text style={styles.listTitle}>{p.tenant_name}</Text>
                      <Text style={styles.listSub}>
                        {p.due_date
                          ? format(new Date(p.due_date), 'dd/MM/yyyy')
                          : '-'}
                      </Text>
                    </View>
                    <View style={{ alignItems: 'flex-end' }}>
                      <Text style={[styles.amount, { color: statusColor }]}>
                        {p.amount?.toLocaleString()} ر.ق
                      </Text>
                      <Badge label={statusLabel} color={statusColor} />
                    </View>
                  </Row>
                </Card>
              );
            })}
          </>
        )}

        <View style={{ height: Spacing.xl }} />
      </ScrollView>
    </View>
  );
}

const styles = StyleSheet.create({
  root:   { flex: 1, backgroundColor: Colors.bg },
  scroll: { flex: 1 },

  header: {
    backgroundColor: Colors.primary,
    paddingHorizontal: Spacing.lg,
    paddingTop: 56,
    paddingBottom: Spacing.xl,
    flexDirection: 'row',
    justifyContent: 'space-between',
    alignItems: 'flex-start',
  },
  greeting: { color: 'rgba(255,255,255,0.7)', fontSize: FontSize.sm },
  userName: { color: Colors.white, fontSize: FontSize.xl, fontWeight: '800', marginTop: 2 },
  date:     { color: 'rgba(255,255,255,0.6)', fontSize: FontSize.xs, marginTop: 4 },

  avatarBtn: {
    width: 44, height: 44, borderRadius: 22,
    backgroundColor: 'rgba(255,255,255,0.2)',
    alignItems: 'center', justifyContent: 'center',
    borderWidth: 2, borderColor: 'rgba(255,255,255,0.3)',
  },
  avatarText: { color: Colors.white, fontWeight: '700', fontSize: FontSize.lg },

  kpiRow: { paddingHorizontal: Spacing.sm, paddingBottom: Spacing.sm },

  quickActions: {
    flexDirection: 'row',
    flexWrap: 'wrap',
    paddingHorizontal: Spacing.sm,
    marginBottom: Spacing.sm,
  },
  qaBtn: {
    width: '18%',
    aspectRatio: 1,
    backgroundColor: Colors.white,
    borderRadius: Radius.md,
    alignItems: 'center',
    justifyContent: 'center',
    margin: '1%',
    shadowColor: '#000',
    shadowOffset: { width: 0, height: 1 },
    shadowOpacity: 0.06,
    shadowRadius: 4,
    elevation: 2,
  },
  qaIcon:  { fontSize: 22 },
  qaLabel: { fontSize: 9, color: Colors.textSecondary, marginTop: 4, textAlign: 'center' },

  alertCard: { borderLeftWidth: 3, borderLeftColor: Colors.error },
  alertDot:  {
    width: 8, height: 8, borderRadius: 4,
    backgroundColor: Colors.error, marginRight: Spacing.sm,
  },
  alertTitle: { fontSize: FontSize.sm, fontWeight: '600', color: Colors.textPrimary },
  alertSub:   { fontSize: FontSize.xs, color: Colors.textMuted, marginTop: 2 },

  listTitle: { fontSize: FontSize.sm, fontWeight: '600', color: Colors.textPrimary },
  listSub:   { fontSize: FontSize.xs, color: Colors.textMuted, marginTop: 2 },
  listDate:  { fontSize: FontSize.xs, color: Colors.textMuted, marginTop: 4 },
  amount:    { fontSize: FontSize.md, fontWeight: '700' },
});

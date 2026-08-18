/**
 * شاشة المدفوعات
 */
import React, { useEffect, useState, useCallback } from 'react';
import {
  View, Text, StyleSheet, FlatList, TouchableOpacity,
  RefreshControl, ActivityIndicator,
} from 'react-native';
import { format } from 'date-fns';
import { Colors, Spacing, FontSize, Radius, Shadow } from '../../constants/theme';
import { Badge, EmptyState, Loader, Row, KpiCard } from '../../components/ui';
import { paymentsApi } from '../../services/api';

const STATUS_FILTERS = [
  { key: '', label: 'الكل' },
  { key: 'paid', label: 'مدفوع' },
  { key: 'pending', label: 'معلق' },
  { key: 'overdue', label: 'متأخر' },
];

export default function PaymentsScreen() {
  const [items, setItems]   = useState<any[]>([]);
  const [total, setTotal]   = useState(0);
  const [page, setPage]     = useState(1);
  const [loading, setLoading]       = useState(true);
  const [loadingMore, setLoadingMore] = useState(false);
  const [refreshing, setRefreshing]   = useState(false);
  const [statusFilter, setStatusFilter] = useState('');
  const [summary, setSummary] = useState<any>(null);
  const PAGE_SIZE = 15;

  const load = useCallback(async (p = 1, append = false) => {
    if (!append) setLoading(true);
    else setLoadingMore(true);
    try {
      const data = await paymentsApi.list({
        page: p, page_size: PAGE_SIZE,
        status: statusFilter || undefined,
      });
      const newItems = data.items || data.payments || data.results || [];
      setItems(append ? (prev) => [...prev, ...newItems] : newItems);
      setTotal(data.total || 0);
      setPage(p);
      if (data.summary) setSummary(data.summary);
    } catch (e) {
      console.error(e);
    } finally {
      setLoading(false);
      setLoadingMore(false);
      setRefreshing(false);
    }
  }, [statusFilter]);

  useEffect(() => { load(1); }, [load]);

  const onRefresh    = () => { setRefreshing(true); load(1); };
  const onEndReached = () => {
    if (!loadingMore && items.length < total) load(page + 1, true);
  };

  const statusConfig: Record<string, { label: string; color: string; bg: string }> = {
    paid:    { label: 'مدفوع',  color: Colors.success,  bg: '#EAFAF1' },
    pending: { label: 'معلق',   color: Colors.warning,  bg: '#FEF9E7' },
    overdue: { label: 'متأخر',  color: Colors.error,    bg: '#FDEDEC' },
    partial: { label: 'جزئي',   color: Colors.info,     bg: '#EBF5FB' },
    waived:  { label: 'معفى',   color: Colors.textMuted, bg: Colors.bg },
  };

  const renderItem = ({ item }: { item: any }) => {
    const cfg = statusConfig[item.status] || { label: item.status, color: Colors.textMuted, bg: Colors.bg };

    return (
      <View style={styles.card}>
        <Row style={styles.cardRow}>
          <View style={[styles.statusBar, { backgroundColor: cfg.color }]} />
          <View style={{ flex: 1 }}>
            <Text style={styles.tenantName} numberOfLines={1}>
              {item.tenant_name || '-'}
            </Text>
            <Text style={styles.propName} numberOfLines={1}>
               {item.property_name || '-'}
            </Text>
            <Text style={styles.dueDate}>
               استحقاق: {item.due_date ? format(new Date(item.due_date), 'dd/MM/yyyy') : '-'}
            </Text>
            {item.paid_date && (
              <Text style={styles.paidDate}>
                 دفع: {format(new Date(item.paid_date), 'dd/MM/yyyy')}
              </Text>
            )}
          </View>
          <View style={{ alignItems: 'flex-end', gap: 6 }}>
            <Text style={[styles.amount, { color: cfg.color }]}>
              {item.amount?.toLocaleString()} ر.ق
            </Text>
            <View style={[styles.badge, { backgroundColor: cfg.bg }]}>
              <Text style={[styles.badgeText, { color: cfg.color }]}>{cfg.label}</Text>
            </View>
            {item.payment_type && (
              <Text style={styles.payType}>{item.payment_type}</Text>
            )}
          </View>
        </Row>
      </View>
    );
  };

  return (
    <View style={styles.root}>
      {/* Mini summary */}
      {summary && (
        <ScrollableKpis summary={summary} />
      )}

      {/* Filter */}
      <View style={styles.filterRow}>
        {STATUS_FILTERS.map((f) => (
          <TouchableOpacity
            key={f.key}
            style={[styles.filterBtn, statusFilter === f.key && styles.filterBtnActive]}
            onPress={() => setStatusFilter(f.key)}
          >
            <Text style={[styles.filterLabel, statusFilter === f.key && styles.filterLabelActive]}>
              {f.label}
            </Text>
          </TouchableOpacity>
        ))}
      </View>

      <Text style={styles.total}>{total} دفعة</Text>

      {loading ? (
        <Loader />
      ) : (
        <FlatList
          data={items}
          keyExtractor={(i) => String(i.id)}
          renderItem={renderItem}
          contentContainerStyle={styles.list}
          refreshControl={
            <RefreshControl refreshing={refreshing} onRefresh={onRefresh}
              colors={[Colors.primary]} tintColor={Colors.primary} />
          }
          onEndReached={onEndReached}
          onEndReachedThreshold={0.3}
          ListEmptyComponent={
            <EmptyState icon="" title="لا توجد مدفوعات" subtitle="جرّب تغيير الفلتر" />
          }
          ListFooterComponent={
            loadingMore
              ? <ActivityIndicator color={Colors.primary} style={{ marginVertical: 16 }} />
              : null
          }
        />
      )}
    </View>
  );
}

const ScrollableKpis = ({ summary }: { summary: any }) => {
  const { ScrollView } = require('react-native');
  return (
    <ScrollView
      horizontal showsHorizontalScrollIndicator={false}
      contentContainerStyle={{ paddingHorizontal: Spacing.sm, paddingVertical: Spacing.sm }}
    >
      <KpiCard
        label="إجمالي مستحق"
        value={summary.total_due != null ? `${(summary.total_due / 1000).toFixed(0)}ك` : '-'}
        icon=""
        color={Colors.primary}
      />
      <KpiCard
        label="مدفوع"
        value={summary.total_paid != null ? `${(summary.total_paid / 1000).toFixed(0)}ك` : '-'}
        icon=""
        color={Colors.success}
      />
      <KpiCard
        label="متأخر"
        value={summary.total_overdue != null ? `${(summary.total_overdue / 1000).toFixed(0)}ك` : '-'}
        icon=""
        color={Colors.error}
      />
      <KpiCard
        label="معدل التحصيل"
        value={summary.collection_rate != null ? `${summary.collection_rate.toFixed(0)}%` : '-'}
        icon=""
        color={Colors.gold}
      />
    </ScrollView>
  );
};

const styles = StyleSheet.create({
  root: { flex: 1, backgroundColor: Colors.bg },

  filterRow: {
    flexDirection: 'row',
    paddingHorizontal: Spacing.md,
    paddingBottom: Spacing.sm,
    gap: 8,
  },
  filterBtn: {
    paddingHorizontal: 12, paddingVertical: 6,
    borderRadius: Radius.full,
    backgroundColor: Colors.white,
    borderWidth: 1, borderColor: Colors.border,
  },
  filterBtnActive: { backgroundColor: Colors.primary, borderColor: Colors.primary },
  filterLabel:       { fontSize: FontSize.xs, color: Colors.textSecondary, fontWeight: '500' },
  filterLabelActive: { color: Colors.white },

  total: {
    fontSize: FontSize.xs, color: Colors.textMuted,
    textAlign: 'right', paddingHorizontal: Spacing.lg, marginBottom: Spacing.xs,
  },

  list: { paddingHorizontal: Spacing.md, paddingBottom: Spacing.xl },

  card: {
    backgroundColor: Colors.white,
    borderRadius: Radius.md,
    marginBottom: Spacing.sm,
    overflow: 'hidden',
    ...Shadow.sm,
  },
  cardRow: {
    padding: Spacing.md,
    gap: Spacing.sm,
    alignItems: 'flex-start',
  },
  statusBar: { width: 4, borderRadius: 2, alignSelf: 'stretch', minHeight: 60 },

  tenantName: { fontSize: FontSize.md, fontWeight: '700', color: Colors.textPrimary },
  propName:   { fontSize: FontSize.xs, color: Colors.textMuted, marginTop: 2 },
  dueDate:    { fontSize: FontSize.xs, color: Colors.textMuted, marginTop: 3 },
  paidDate:   { fontSize: FontSize.xs, color: Colors.success, marginTop: 2 },

  amount:    { fontSize: FontSize.lg, fontWeight: '800' },
  badge:     { paddingHorizontal: 8, paddingVertical: 3, borderRadius: Radius.full },
  badgeText: { fontSize: FontSize.xs, fontWeight: '600' },
  payType:   { fontSize: FontSize.xs, color: Colors.textMuted },
});

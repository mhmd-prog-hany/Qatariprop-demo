/**
 * شاشة العقود
 */
import React, { useEffect, useState, useCallback } from 'react';
import {
  View, Text, StyleSheet, FlatList, TouchableOpacity,
  RefreshControl, ActivityIndicator,
} from 'react-native';
import { useRouter } from 'expo-router';
import { format, differenceInDays } from 'date-fns';
import { Colors, Spacing, FontSize, Radius, Shadow } from '../../constants/theme';
import { Badge, EmptyState, Loader, Row } from '../../components/ui';
import { contractsApi } from '../../services/api';

const STATUS_FILTERS = [
  { key: '', label: 'الكل' },
  { key: 'active', label: 'نشط' },
  { key: 'expiring', label: 'ينتهي قريباً' },
  { key: 'expired', label: 'منتهي' },
  { key: 'terminated', label: 'ملغي' },
];

export default function ContractsScreen() {
  const router = useRouter();
  const [items, setItems]   = useState<any[]>([]);
  const [total, setTotal]   = useState(0);
  const [page, setPage]     = useState(1);
  const [loading, setLoading]     = useState(true);
  const [loadingMore, setLoadingMore] = useState(false);
  const [refreshing, setRefreshing]   = useState(false);
  const [statusFilter, setStatusFilter] = useState('');
  const PAGE_SIZE = 15;

  const load = useCallback(async (p = 1, append = false) => {
    if (!append) setLoading(true);
    else setLoadingMore(true);
    try {
      const data = await contractsApi.list({
        page: p, page_size: PAGE_SIZE,
        status: statusFilter || undefined,
      });
      const newItems = data.items || data.contracts || data.results || [];
      setItems(append ? (prev) => [...prev, ...newItems] : newItems);
      setTotal(data.total || 0);
      setPage(p);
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

  const statusColor: Record<string, string> = {
    active:      Colors.success,
    expiring:    Colors.warning,
    expired:     Colors.textMuted,
    terminated:  Colors.error,
    draft:       Colors.info,
  };
  const statusLabel: Record<string, string> = {
    active:      'نشط',
    expiring:    'ينتهي قريباً',
    expired:     'منتهي',
    terminated:  'ملغي',
    draft:       'مسودة',
  };

  const renderItem = ({ item }: { item: any }) => {
    const endDate    = item.end_date ? new Date(item.end_date) : null;
    const daysLeft   = endDate ? differenceInDays(endDate, new Date()) : null;

    return (
      <TouchableOpacity
        style={styles.card}
        onPress={() => router.push(`/contracts/${item.id}` as any)}
        activeOpacity={0.75}
      >
        <Row style={styles.cardHeader}>
          <View style={styles.contractIcon}>
            <Text style={{ fontSize: 22 }}></Text>
          </View>
          <View style={{ flex: 1 }}>
            <Text style={styles.contractNum} numberOfLines={1}>
              {item.contract_number || `عقد #${item.id}`}
            </Text>
            <Text style={styles.tenant} numberOfLines={1}>
               {item.tenant_name || '-'}
            </Text>
          </View>
          <Badge
            label={statusLabel[item.status] || item.status}
            color={statusColor[item.status] || Colors.textMuted}
          />
        </Row>

        <View style={styles.cardBody}>
          <InfoChip icon="" label={item.property_name || '-'} />
          <InfoChip
            icon=""
            label={
              endDate ? format(endDate, 'dd/MM/yyyy') : '-'
            }
          />
          {daysLeft != null && daysLeft >= 0 && (
            <InfoChip
              icon=""
              label={`${daysLeft} يوم`}
              color={daysLeft < 30 ? Colors.error : daysLeft < 90 ? Colors.warning : Colors.textSecondary}
            />
          )}
          {item.monthly_rent != null && (
            <InfoChip
              icon=""
              label={`${item.monthly_rent.toLocaleString()} ر.ق`}
              color={Colors.primary}
            />
          )}
        </View>
      </TouchableOpacity>
    );
  };

  const InfoChip = ({ icon, label, color }: any) => (
    <View style={styles.chip}>
      <Text style={styles.chipIcon}>{icon}</Text>
      <Text style={[styles.chipLabel, color ? { color } : null]}>{label}</Text>
    </View>
  );

  return (
    <View style={styles.root}>
      {/* Filter */}
      <View style={styles.filterScroll}>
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

      <Text style={styles.total}>{total} عقد</Text>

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
            <EmptyState icon="" title="لا توجد عقود" subtitle="جرّب تغيير الفلتر" />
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

const styles = StyleSheet.create({
  root: { flex: 1, backgroundColor: Colors.bg },

  filterScroll: {
    flexDirection: 'row',
    paddingHorizontal: Spacing.md,
    paddingVertical: Spacing.sm,
    gap: 8,
    flexWrap: 'wrap',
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
    padding: Spacing.md,
    marginBottom: Spacing.sm,
    ...Shadow.sm,
  },
  cardHeader: {
    justifyContent: 'space-between',
    marginBottom: Spacing.sm,
    gap: Spacing.sm,
  },
  contractIcon: {
    width: 44, height: 44, borderRadius: Radius.sm,
    backgroundColor: Colors.primary + '15',
    alignItems: 'center', justifyContent: 'center',
  },
  contractNum: { fontSize: FontSize.md, fontWeight: '700', color: Colors.textPrimary },
  tenant:      { fontSize: FontSize.xs, color: Colors.textMuted, marginTop: 2 },

  cardBody: {
    flexDirection: 'row',
    flexWrap: 'wrap',
    gap: 6,
    borderTopWidth: 1,
    borderTopColor: Colors.divider,
    paddingTop: Spacing.sm,
  },
  chip:      { flexDirection: 'row', alignItems: 'center', gap: 4 },
  chipIcon:  { fontSize: 12 },
  chipLabel: { fontSize: FontSize.xs, color: Colors.textSecondary },
});

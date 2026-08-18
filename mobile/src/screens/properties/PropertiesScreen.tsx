/**
 * شاشة العقارات
 */
import React, { useEffect, useState, useCallback } from 'react';
import {
  View, Text, StyleSheet, FlatList, TouchableOpacity,
  TextInput, RefreshControl, ActivityIndicator,
} from 'react-native';
import { useRouter } from 'expo-router';
import { Colors, Spacing, FontSize, Radius, Shadow } from '../../constants/theme';
import { Badge, EmptyState, Loader } from '../../components/ui';
import { propertiesApi } from '../../services/api';

const STATUS_FILTERS = [
  { key: '', label: 'الكل' },
  { key: 'vacant', label: 'شاغر' },
  { key: 'occupied', label: 'مشغول' },
  { key: 'maintenance', label: 'صيانة' },
];

const TYPE_ICONS: Record<string, string> = {
  apartment:    '',
  villa:        '',
  office:       '',
  commercial:   '',
  warehouse:    '',
  land:         '',
};

export default function PropertiesScreen() {
  const router = useRouter();
  const [items, setItems]         = useState<any[]>([]);
  const [total, setTotal]         = useState(0);
  const [page, setPage]           = useState(1);
  const [loading, setLoading]     = useState(true);
  const [loadingMore, setLoadingMore] = useState(false);
  const [refreshing, setRefreshing]   = useState(false);
  const [search, setSearch]       = useState('');
  const [statusFilter, setStatusFilter] = useState('');
  const PAGE_SIZE = 15;

  const load = useCallback(async (p = 1, append = false) => {
    if (!append) setLoading(true);
    else setLoadingMore(true);
    try {
      const data = await propertiesApi.list({
        page: p, page_size: PAGE_SIZE,
        status: statusFilter || undefined,
        q: search || undefined,
      });
      const newItems = data.items || data.properties || data.results || [];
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
  }, [search, statusFilter]);

  useEffect(() => { load(1); }, [load]);

  const onRefresh = () => { setRefreshing(true); load(1); };

  const onEndReached = () => {
    if (!loadingMore && items.length < total) {
      load(page + 1, true);
    }
  };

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

  const renderItem = ({ item }: { item: any }) => (
    <TouchableOpacity
      style={styles.card}
      onPress={() => router.push(`/properties/${item.id}` as any)}
      activeOpacity={0.75}
    >
      <View style={styles.cardHeader}>
        <Text style={styles.typeIcon}>
          {TYPE_ICONS[item.property_type] || ''}
        </Text>
        <View style={{ flex: 1 }}>
          <Text style={styles.propName} numberOfLines={1}>
            {item.name_ar || item.name}
          </Text>
          <Text style={styles.propLocation} numberOfLines={1}>
             {[item.city, item.district].filter(Boolean).join(' — ')}
          </Text>
        </View>
        <Badge
          label={statusLabel[item.status] || item.status}
          color={statusColor[item.status] || Colors.textMuted}
        />
      </View>

      <View style={styles.cardStats}>
        <Stat icon="" label="الوحدات" value={item.total_units ?? '-'} />
        <Stat icon="" label="مشغولة" value={item.occupied_units ?? '-'} />
        <Stat icon="" label="الإيجار" value={
          item.monthly_rent
            ? `${item.monthly_rent.toLocaleString()} ر.ق`
            : '-'
        } />
        <Stat icon="" label="المساحة" value={
          item.total_area ? `${item.total_area} م²` : '-'
        } />
      </View>
    </TouchableOpacity>
  );

  const Stat = ({ icon, label, value }: any) => (
    <View style={styles.stat}>
      <Text style={styles.statIcon}>{icon}</Text>
      <Text style={styles.statValue}>{value}</Text>
      <Text style={styles.statLabel}>{label}</Text>
    </View>
  );

  return (
    <View style={styles.root}>
      {/* Search Bar */}
      <View style={styles.searchWrap}>
        <TextInput
          style={styles.search}
          placeholder="ابحث عن عقار..."
          placeholderTextColor={Colors.textMuted}
          value={search}
          onChangeText={(t) => { setSearch(t); }}
          onSubmitEditing={() => load(1)}
          returnKeyType="search"
          textAlign="right"
        />
        <Text style={styles.searchIcon}></Text>
      </View>

      {/* Status Filter */}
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

      {/* Total */}
      <Text style={styles.totalLabel}>
        {total} عقار
      </Text>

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
            <EmptyState icon="" title="لا توجد عقارات" subtitle="جرّب تغيير معايير البحث" />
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

  searchWrap: {
    flexDirection: 'row',
    alignItems: 'center',
    backgroundColor: Colors.white,
    marginHorizontal: Spacing.md,
    marginTop: Spacing.md,
    marginBottom: Spacing.sm,
    borderRadius: Radius.md,
    borderWidth: 1,
    borderColor: Colors.border,
    paddingHorizontal: Spacing.md,
    ...Shadow.sm,
  },
  search:     { flex: 1, height: 46, color: Colors.textPrimary, fontSize: FontSize.md },
  searchIcon: { fontSize: 18 },

  filterRow: {
    flexDirection: 'row',
    paddingHorizontal: Spacing.md,
    paddingBottom: Spacing.sm,
    gap: 8,
  },
  filterBtn: {
    paddingHorizontal: 12,
    paddingVertical: 6,
    borderRadius: Radius.full,
    backgroundColor: Colors.white,
    borderWidth: 1,
    borderColor: Colors.border,
  },
  filterBtnActive: {
    backgroundColor: Colors.primary,
    borderColor: Colors.primary,
  },
  filterLabel:       { fontSize: FontSize.xs, color: Colors.textSecondary, fontWeight: '500' },
  filterLabelActive: { color: Colors.white },

  totalLabel: {
    fontSize: FontSize.xs,
    color: Colors.textMuted,
    textAlign: 'right',
    paddingHorizontal: Spacing.lg,
    marginBottom: Spacing.xs,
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
    flexDirection: 'row',
    alignItems: 'center',
    marginBottom: Spacing.sm,
    gap: Spacing.sm,
  },
  typeIcon:     { fontSize: 28 },
  propName:     { fontSize: FontSize.md, fontWeight: '700', color: Colors.textPrimary },
  propLocation: { fontSize: FontSize.xs, color: Colors.textMuted, marginTop: 2 },

  cardStats: {
    flexDirection: 'row',
    justifyContent: 'space-around',
    borderTopWidth: 1,
    borderTopColor: Colors.divider,
    paddingTop: Spacing.sm,
  },
  stat:      { alignItems: 'center' },
  statIcon:  { fontSize: 16 },
  statValue: { fontSize: FontSize.sm, fontWeight: '700', color: Colors.textPrimary },
  statLabel: { fontSize: 10, color: Colors.textMuted },
});

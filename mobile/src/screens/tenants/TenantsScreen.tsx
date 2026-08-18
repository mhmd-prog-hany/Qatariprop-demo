/**
 * شاشة المستأجرين
 */
import React, { useEffect, useState, useCallback } from 'react';
import {
  View, Text, StyleSheet, FlatList, TouchableOpacity,
  TextInput, RefreshControl, ActivityIndicator,
} from 'react-native';
import { useRouter } from 'expo-router';
import { Colors, Spacing, FontSize, Radius, Shadow } from '../../constants/theme';
import { Badge, EmptyState, Loader, Row } from '../../components/ui';
import { tenantsApi } from '../../services/api';

export default function TenantsScreen() {
  const router = useRouter();
  const [items, setItems]         = useState<any[]>([]);
  const [total, setTotal]         = useState(0);
  const [page, setPage]           = useState(1);
  const [loading, setLoading]     = useState(true);
  const [loadingMore, setLoadingMore] = useState(false);
  const [refreshing, setRefreshing]   = useState(false);
  const [search, setSearch]       = useState('');
  const PAGE_SIZE = 15;

  const load = useCallback(async (p = 1, append = false) => {
    if (!append) setLoading(true);
    else setLoadingMore(true);
    try {
      const data = await tenantsApi.list({ page: p, page_size: PAGE_SIZE, q: search || undefined });
      const newItems = data.items || data.tenants || data.results || [];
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
  }, [search]);

  useEffect(() => { load(1); }, [load]);

  const onRefresh   = () => { setRefreshing(true); load(1); };
  const onEndReached = () => {
    if (!loadingMore && items.length < total) load(page + 1, true);
  };

  const initials = (t: any) => {
    const name = t.first_name_ar || t.first_name || t.company_name || t.name || '؟';
    return name.substring(0, 2).toUpperCase();
  };

  const fullName = (t: any) =>
    [t.first_name_ar || t.first_name, t.last_name_ar || t.last_name]
      .filter(Boolean).join(' ') || t.company_name || t.name || '-';

  const renderItem = ({ item }: { item: any }) => (
    <TouchableOpacity
      style={styles.card}
      onPress={() => router.push(`/tenants/${item.id}` as any)}
      activeOpacity={0.75}
    >
      <View style={styles.avatar}>
        <Text style={styles.avatarText}>{initials(item)}</Text>
      </View>
      <View style={{ flex: 1 }}>
        <Text style={styles.name} numberOfLines={1}>{fullName(item)}</Text>
        <Text style={styles.sub} numberOfLines={1}>
          {item.tenant_type === 'company'
            ? ` ${item.company_name || '-'}`
            : ` ${item.phone || item.mobile || '-'}`}
        </Text>
        {item.national_id && (
          <Text style={styles.sub}> {item.national_id}</Text>
        )}
      </View>
      <View style={{ alignItems: 'flex-end', gap: 6 }}>
        <Badge
          label={item.is_active ? 'نشط' : 'غير نشط'}
          color={item.is_active ? Colors.success : Colors.textMuted}
        />
        {item.active_contracts_count != null && (
          <Text style={styles.contracts}>
             {item.active_contracts_count} عقد
          </Text>
        )}
      </View>
    </TouchableOpacity>
  );

  return (
    <View style={styles.root}>
      <View style={styles.searchWrap}>
        <TextInput
          style={styles.search}
          placeholder="ابحث عن مستأجر..."
          placeholderTextColor={Colors.textMuted}
          value={search}
          onChangeText={setSearch}
          onSubmitEditing={() => load(1)}
          returnKeyType="search"
          textAlign="right"
        />
        <Text style={styles.searchIcon}></Text>
      </View>

      <Text style={styles.total}>{total} مستأجر</Text>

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
            <EmptyState icon="" title="لا يوجد مستأجرون" subtitle="جرّب تغيير معايير البحث" />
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
    flexDirection: 'row',
    alignItems: 'center',
    gap: Spacing.sm,
    ...Shadow.sm,
  },
  avatar: {
    width: 46, height: 46, borderRadius: 23,
    backgroundColor: Colors.primary + '20',
    alignItems: 'center', justifyContent: 'center',
  },
  avatarText: { fontSize: FontSize.md, fontWeight: '700', color: Colors.primary },
  name:      { fontSize: FontSize.md, fontWeight: '700', color: Colors.textPrimary },
  sub:       { fontSize: FontSize.xs, color: Colors.textMuted, marginTop: 2 },
  contracts: { fontSize: FontSize.xs, color: Colors.primary, fontWeight: '600' },
});

/**
 * العمليات الجماعية — Bulk Operations Screen
 */
import React, { useEffect, useState, useCallback } from 'react';
import {
  View, Text, StyleSheet, FlatList, TouchableOpacity,
  Alert, ScrollView, ActivityIndicator,
} from 'react-native';
import { Colors, Spacing, FontSize, Radius, Shadow } from '../../constants/theme';
import { Card, SectionHeader, Badge, Loader, EmptyState } from '../../components/ui';
import api from '../../services/api';

interface SelectableItem {
  id: number;
  name: string;
  subtitle: string;
  status?: string;
}

type EntityType = 'properties' | 'tenants' | 'contracts' | 'payments';

const ENTITY_CONFIG: Record<EntityType, { label: string; icon: string; endpoint: string }> = {
  properties: { label: 'عقارات',  icon: '', endpoint: '/properties' },
  tenants:    { label: 'مستأجرون', icon: '', endpoint: '/tenants' },
  contracts:  { label: 'عقود',    icon: '', endpoint: '/contracts' },
  payments:   { label: 'مدفوعات', icon: '', endpoint: '/payments' },
};

const BULK_ACTIONS: Record<EntityType, { id: string; label: string; icon: string; destructive?: boolean }[]> = {
  properties: [
    { id: 'update_status',  label: 'تحديث الحالة',          icon: '' },
    { id: 'export',         label: 'تصدير إلى Excel',        icon: '' },
    { id: 'assign_manager', label: 'تعيين مدير عقار',        icon: '' },
    { id: 'archive',        label: 'أرشفة',                  icon: '', destructive: true },
  ],
  tenants: [
    { id: 'send_reminder', label: 'إرسال تذكير دفعات',       icon: '' },
    { id: 'send_whatsapp', label: 'إرسال واتساب جماعي',      icon: '' },
    { id: 'export',        label: 'تصدير إلى Excel',         icon: '' },
    { id: 'deactivate',    label: 'إلغاء تنشيط',             icon: '', destructive: true },
  ],
  contracts: [
    { id: 'renew',          label: 'تجديد العقود',           icon: '' },
    { id: 'send_expiry',    label: 'إشعار انتهاء',            icon: '' },
    { id: 'export',         label: 'تصدير إلى Excel',         icon: '' },
    { id: 'terminate',      label: 'إنهاء العقود',            icon: '', destructive: true },
  ],
  payments: [
    { id: 'mark_paid',     label: 'تحديد كمدفوعة',           icon: '' },
    { id: 'send_receipt',  label: 'إرسال إيصالات',           icon: '' },
    { id: 'export',        label: 'تصدير إلى Excel',         icon: '' },
    { id: 'flag_overdue',  label: 'تحديد كمتأخرة',           icon: '' },
  ],
};

export default function BulkOpsScreen() {
  const [entityType, setEntityType]   = useState<EntityType>('tenants');
  const [items, setItems]             = useState<SelectableItem[]>([]);
  const [selected, setSelected]       = useState<Set<number>>(new Set());
  const [loading, setLoading]         = useState(true);
  const [processing, setProcessing]   = useState(false);

  const load = useCallback(async () => {
    setLoading(true);
    setSelected(new Set());
    try {
      const cfg = ENTITY_CONFIG[entityType];
      const res = await api.get(cfg.endpoint, { params: { page_size: 100 } });
      const raw = res.data?.items ?? res.data ?? [];
      const mapped: SelectableItem[] = raw.map((r: any) => ({
        id: r.id,
        name: r.name ?? r.full_name ?? r.title ?? `#${r.id}`,
        subtitle: r.email ?? r.property_name ?? r.contract_number ?? r.status ?? '',
        status: r.status,
      }));
      setItems(mapped);
    } catch { console.error('bulk load error'); }
    finally { setLoading(false); }
  }, [entityType]);

  useEffect(() => { load(); }, [load]);

  const toggleSelect = (id: number) => {
    setSelected(prev => {
      const next = new Set(prev);
      next.has(id) ? next.delete(id) : next.add(id);
      return next;
    });
  };

  const toggleSelectAll = () => {
    setSelected(prev =>
      prev.size === items.length ? new Set() : new Set(items.map(i => i.id)));
  };

  const runAction = async (actionId: string, destructive?: boolean) => {
    if (selected.size === 0) {
      Alert.alert('تنبيه', 'يرجى تحديد عنصر واحد على الأقل');
      return;
    }
    const action = BULK_ACTIONS[entityType].find(a => a.id === actionId);
    const confirmMsg = `سيتم تنفيذ "${action?.label}" على ${selected.size} عنصر`;

    Alert.alert(
      destructive ? ' تأكيد عملية حساسة' : 'تأكيد العملية',
      confirmMsg,
      [
        { text: 'إلغاء', style: 'cancel' },
        {
          text: 'تنفيذ', style: destructive ? 'destructive' : 'default',
          onPress: async () => {
            setProcessing(true);
            try {
              const cfg = ENTITY_CONFIG[entityType];
              const res = await api.post(`${cfg.endpoint}/bulk-action`, {
                action: actionId,
                ids: Array.from(selected),
              });
              Alert.alert(' تم', res.data?.message ?? `تمت معالجة ${selected.size} عنصر بنجاح`);
              setSelected(new Set());
              load();
            } catch (e: any) {
              Alert.alert('خطأ', e?.response?.data?.detail || 'فشلت العملية الجماعية');
            } finally {
              setProcessing(false);
            }
          },
        },
      ],
    );
  };

  return (
    <View style={styles.root}>
      {/* Entity Type Selector */}
      <ScrollView horizontal showsHorizontalScrollIndicator={false}
        contentContainerStyle={styles.entityRow}>
        {(Object.keys(ENTITY_CONFIG) as EntityType[]).map(key => (
          <TouchableOpacity
            key={key}
            style={[styles.entityChip, entityType === key && styles.entityChipActive]}
            onPress={() => setEntityType(key)}
          >
            <Text style={[styles.entityText, entityType === key && styles.entityTextActive]}>
              {ENTITY_CONFIG[key].icon} {ENTITY_CONFIG[key].label}
            </Text>
          </TouchableOpacity>
        ))}
      </ScrollView>

      {/* Select All Bar */}
      <View style={styles.selectBar}>
        <TouchableOpacity style={styles.selectAllBtn} onPress={toggleSelectAll}>
          <View style={[styles.checkbox, selected.size === items.length && items.length > 0 && styles.checkboxChecked]}>
            {selected.size === items.length && items.length > 0 && <Text style={styles.checkmark}></Text>}
          </View>
          <Text style={styles.selectAllText}>تحديد الكل ({items.length})</Text>
        </TouchableOpacity>
        <Text style={styles.selectedCount}>{selected.size} محدد</Text>
      </View>

      {/* Items List */}
      {loading ? <Loader /> : (
        <FlatList
          data={items}
          keyExtractor={i => String(i.id)}
          ListEmptyComponent={<EmptyState icon="" title="لا توجد عناصر" />}
          contentContainerStyle={styles.list}
          renderItem={({ item }) => (
            <TouchableOpacity onPress={() => toggleSelect(item.id)} activeOpacity={0.7}>
              <Card style={[styles.itemCard, selected.has(item.id) && styles.itemCardSelected]}>
                <View style={[styles.checkbox, selected.has(item.id) && styles.checkboxChecked]}>
                  {selected.has(item.id) && <Text style={styles.checkmark}></Text>}
                </View>
                <View style={styles.itemInfo}>
                  <Text style={styles.itemName}>{item.name}</Text>
                  <Text style={styles.itemSubtitle}>{item.subtitle}</Text>
                </View>
              </Card>
            </TouchableOpacity>
          )}
        />
      )}

      {/* Action Bar */}
      {selected.size > 0 && (
        <View style={styles.actionBar}>
          <ScrollView horizontal showsHorizontalScrollIndicator={false}
            contentContainerStyle={styles.actionRow}>
            {BULK_ACTIONS[entityType].map(action => (
              <TouchableOpacity
                key={action.id}
                style={[styles.actionChip, action.destructive && styles.actionChipDestructive]}
                onPress={() => runAction(action.id, action.destructive)}
                disabled={processing}
              >
                {processing
                  ? <ActivityIndicator size="small" color={Colors.white} />
                  : <Text style={styles.actionChipText}>{action.icon} {action.label}</Text>}
              </TouchableOpacity>
            ))}
          </ScrollView>
        </View>
      )}
    </View>
  );
}

const styles = StyleSheet.create({
  root:               { flex: 1, backgroundColor: Colors.bg },
  entityRow:          { padding: Spacing.md, gap: Spacing.sm },
  entityChip:         {
    paddingHorizontal: Spacing.md, paddingVertical: Spacing.xs,
    borderRadius: Radius.full, backgroundColor: Colors.white,
    borderWidth: 1, borderColor: Colors.border,
  },
  entityChipActive:   { backgroundColor: Colors.primary, borderColor: Colors.primary },
  entityText:         { fontSize: FontSize.sm, color: Colors.textSecondary },
  entityTextActive:   { color: Colors.white, fontWeight: '700' },
  selectBar:          {
    flexDirection: 'row', justifyContent: 'space-between', alignItems: 'center',
    paddingHorizontal: Spacing.md, paddingBottom: Spacing.sm,
  },
  selectAllBtn:       { flexDirection: 'row', alignItems: 'center', gap: Spacing.xs },
  selectAllText:      { fontSize: FontSize.sm, color: Colors.textSecondary, fontWeight: '600' },
  selectedCount:      { fontSize: FontSize.sm, color: Colors.primary, fontWeight: '700' },
  checkbox:           {
    width: 22, height: 22, borderRadius: Radius.xs,
    borderWidth: 2, borderColor: Colors.border,
    alignItems: 'center', justifyContent: 'center',
  },
  checkboxChecked:    { backgroundColor: Colors.primary, borderColor: Colors.primary },
  checkmark:          { color: Colors.white, fontSize: 14, fontWeight: '800' },
  list:               { padding: Spacing.md, gap: Spacing.xs, paddingBottom: 100 },
  itemCard:           { flexDirection: 'row', alignItems: 'center', gap: Spacing.sm },
  itemCardSelected:   { backgroundColor: Colors.primary + '10', borderWidth: 1, borderColor: Colors.primary + '40' },
  itemInfo:           { flex: 1 },
  itemName:           { fontSize: FontSize.md, fontWeight: '600', color: Colors.textPrimary },
  itemSubtitle:       { fontSize: FontSize.xs, color: Colors.textMuted, marginTop: 2 },
  actionBar:          {
    position: 'absolute', bottom: 0, left: 0, right: 0,
    backgroundColor: Colors.white, borderTopWidth: 1, borderTopColor: Colors.border,
    paddingVertical: Spacing.sm, ...Shadow.lg,
  },
  actionRow:          { paddingHorizontal: Spacing.md, gap: Spacing.sm },
  actionChip:         {
    paddingHorizontal: Spacing.md, paddingVertical: Spacing.sm,
    borderRadius: Radius.md, backgroundColor: Colors.primary,
    minWidth: 80, alignItems: 'center',
  },
  actionChipDestructive: { backgroundColor: Colors.error },
  actionChipText:     { color: Colors.white, fontSize: FontSize.xs, fontWeight: '700' },
});

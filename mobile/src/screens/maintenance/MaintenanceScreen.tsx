/**
 * شاشة الصيانة — عرض + إنشاء طلبات
 */
import React, { useEffect, useState, useCallback } from 'react';
import {
  View, Text, StyleSheet, FlatList, TouchableOpacity,
  RefreshControl, ActivityIndicator, Modal, ScrollView, Alert,
  TextInput as RNTextInput,
} from 'react-native';
import { format } from 'date-fns';
import { Colors, Spacing, FontSize, Radius, Shadow } from '../../constants/theme';
import { Badge, EmptyState, Loader, Row, Button, Input } from '../../components/ui';
import { maintenanceApi, propertiesApi } from '../../services/api';
import { enqueue, isOnline } from '../../services/offlineSync';

const STATUS_FILTERS = [
  { key: '', label: 'الكل' },
  { key: 'open', label: 'مفتوح' },
  { key: 'in_progress', label: 'جارٍ' },
  { key: 'completed', label: 'مكتمل' },
  { key: 'cancelled', label: 'ملغي' },
];

const PRIORITY_COLORS: Record<string, string> = {
  urgent:   Colors.error,
  high:     Colors.warning,
  medium:   Colors.info,
  low:      Colors.success,
};
const PRIORITY_LABELS: Record<string, string> = {
  urgent: 'عاجل',
  high:   'عالي',
  medium: 'متوسط',
  low:    'منخفض',
};
const STATUS_LABELS: Record<string, string> = {
  open:        'مفتوح',
  in_progress: 'جارٍ',
  completed:   'مكتمل',
  cancelled:   'ملغي',
  on_hold:     'موقوف',
};

export default function MaintenanceScreen() {
  const [items, setItems]   = useState<any[]>([]);
  const [total, setTotal]   = useState(0);
  const [page, setPage]     = useState(1);
  const [loading, setLoading]       = useState(true);
  const [loadingMore, setLoadingMore] = useState(false);
  const [refreshing, setRefreshing]   = useState(false);
  const [statusFilter, setStatusFilter] = useState('');
  const [showCreate, setShowCreate] = useState(false);
  const PAGE_SIZE = 15;

  const load = useCallback(async (p = 1, append = false) => {
    if (!append) setLoading(true);
    else setLoadingMore(true);
    try {
      const data = await maintenanceApi.list({
        page: p, page_size: PAGE_SIZE,
        status: statusFilter || undefined,
      });
      const newItems = data.items || data.requests || data.results || [];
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

  const renderItem = ({ item }: { item: any }) => {
    const priColor = PRIORITY_COLORS[item.priority] || Colors.textMuted;
    const priLabel = PRIORITY_LABELS[item.priority] || item.priority;
    const stsLabel = STATUS_LABELS[item.status] || item.status;
    const stsColor = {
      open:        Colors.primary,
      in_progress: Colors.warning,
      completed:   Colors.success,
      cancelled:   Colors.textMuted,
      on_hold:     Colors.info,
    }[item.status as string] || Colors.textMuted;

    return (
      <View style={[styles.card, { borderLeftColor: priColor }]}>
        <Row style={{ justifyContent: 'space-between', marginBottom: 6 }}>
          <View style={{ flex: 1 }}>
            <Text style={styles.title} numberOfLines={2}>{item.title}</Text>
            <Text style={styles.sub}> {item.property_name || '-'}</Text>
            {item.reported_date && (
              <Text style={styles.sub}>
                 {format(new Date(item.reported_date), 'dd/MM/yyyy')}
              </Text>
            )}
          </View>
          <View style={{ gap: 6, alignItems: 'flex-end' }}>
            <Badge label={priLabel} color={priColor} />
            <Badge label={stsLabel} color={stsColor} />
          </View>
        </Row>
        {item.description ? (
          <Text style={styles.desc} numberOfLines={2}>{item.description}</Text>
        ) : null}
        {item.estimated_cost != null && (
          <Text style={styles.cost}>
             التكلفة المقدرة: {item.estimated_cost.toLocaleString()} ر.ق
          </Text>
        )}
      </View>
    );
  };

  return (
    <View style={styles.root}>
      {/* Filter + New */}
      <Row style={styles.topBar}>
        <ScrollView horizontal showsHorizontalScrollIndicator={false} style={{ flex: 1 }}>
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
        </ScrollView>
        <TouchableOpacity style={styles.addBtn} onPress={() => setShowCreate(true)}>
          <Text style={styles.addBtnText}>+ جديد</Text>
        </TouchableOpacity>
      </Row>

      <Text style={styles.totalLabel}>{total} طلب صيانة</Text>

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
            <EmptyState icon="" title="لا توجد طلبات صيانة" />
          }
          ListFooterComponent={
            loadingMore
              ? <ActivityIndicator color={Colors.primary} style={{ marginVertical: 16 }} />
              : null
          }
        />
      )}

      {/* Create Modal */}
      <CreateModal
        visible={showCreate}
        onClose={() => setShowCreate(false)}
        onCreated={() => { setShowCreate(false); load(1); }}
      />
    </View>
  );
}

//  Create Maintenance Request Modal 
function CreateModal({
  visible, onClose, onCreated,
}: { visible: boolean; onClose: () => void; onCreated: () => void }) {
  const [title, setTitle]       = useState('');
  const [desc, setDesc]         = useState('');
  const [propId, setPropId]     = useState('');
  const [category, setCategory] = useState('general');
  const [priority, setPriority] = useState('medium');
  const [saving, setSaving]     = useState(false);

  const priorities = [
    { k: 'low', l: 'منخفض' }, { k: 'medium', l: 'متوسط' },
    { k: 'high', l: 'عالي' }, { k: 'urgent', l: 'عاجل' },
  ];
  const categories = [
    { k: 'plumbing', l: 'سباكة' }, { k: 'electrical', l: 'كهرباء' },
    { k: 'hvac', l: 'تكييف' }, { k: 'structural', l: 'هيكلي' },
    { k: 'cleaning', l: 'تنظيف' }, { k: 'general', l: 'عام' },
  ];

  const submit = async () => {
    if (!title.trim() || !propId.trim()) {
      Alert.alert('تنبيه', 'الرجاء إدخال العنوان ورقم العقار');
      return;
    }
    setSaving(true);
    const payload = {
      property_id: Number(propId),
      title: title.trim(),
      description: desc.trim(),
      category,
      priority,
    };
    try {
      const online = await isOnline();
      if (!online) {
        await enqueue({ method: 'POST', url: '/maintenance/requests', data: payload });
        Alert.alert('تم الحفظ مؤقتًا', 'لا يوجد اتصال بالإنترنت — سيتم إرسال الطلب تلقائيًا عند استعادة الاتصال');
        setTitle(''); setDesc(''); setPropId('');
        setCategory('general'); setPriority('medium');
        onCreated();
        return;
      }
      await maintenanceApi.create(payload);
      Alert.alert('تم', 'تم إنشاء طلب الصيانة بنجاح');
      setTitle(''); setDesc(''); setPropId('');
      setCategory('general'); setPriority('medium');
      onCreated();
    } catch (e: any) {
      // Network failure mid-request → queue for later instead of losing the data
      if (!e?.response) {
        await enqueue({ method: 'POST', url: '/maintenance/requests', data: payload });
        Alert.alert('تم الحفظ مؤقتًا', 'تعذّر الاتصال بالخادم — سيُعاد إرسال الطلب تلقائيًا عند استعادة الاتصال');
        setTitle(''); setDesc(''); setPropId('');
        onCreated();
      } else {
        Alert.alert('خطأ', e?.response?.data?.detail || 'فشل إنشاء الطلب');
      }
    } finally {
      setSaving(false);
    }
  };

  return (
    <Modal visible={visible} animationType="slide" presentationStyle="pageSheet" onRequestClose={onClose}>
      <View style={modal.root}>
        <Row style={modal.header}>
          <TouchableOpacity onPress={onClose}>
            <Text style={modal.cancel}>إلغاء</Text>
          </TouchableOpacity>
          <Text style={modal.headerTitle}>طلب صيانة جديد</Text>
          <View style={{ width: 40 }} />
        </Row>

        <ScrollView style={modal.scroll} contentContainerStyle={modal.content}>
          <Input
            label="العنوان *"
            value={title}
            onChangeText={setTitle}
            placeholder="مثال: تسرب مياه في الحمام"
          />
          <Input
            label="رقم العقار *"
            value={propId}
            onChangeText={setPropId}
            placeholder="أدخل ID العقار"
          />

          <Text style={modal.groupLabel}>الأولوية</Text>
          <Row style={modal.chipRow}>
            {priorities.map((p) => (
              <TouchableOpacity
                key={p.k}
                style={[
                  modal.chip,
                  priority === p.k && { backgroundColor: PRIORITY_COLORS[p.k], borderColor: PRIORITY_COLORS[p.k] },
                ]}
                onPress={() => setPriority(p.k)}
              >
                <Text style={[modal.chipText, priority === p.k && { color: Colors.white }]}>
                  {p.l}
                </Text>
              </TouchableOpacity>
            ))}
          </Row>

          <Text style={modal.groupLabel}>الفئة</Text>
          <Row style={modal.chipRow}>
            {categories.map((c) => (
              <TouchableOpacity
                key={c.k}
                style={[
                  modal.chip,
                  category === c.k && { backgroundColor: Colors.primary, borderColor: Colors.primary },
                ]}
                onPress={() => setCategory(c.k)}
              >
                <Text style={[modal.chipText, category === c.k && { color: Colors.white }]}>
                  {c.l}
                </Text>
              </TouchableOpacity>
            ))}
          </Row>

          <Text style={modal.groupLabel}>الوصف</Text>
          <RNTextInput
            style={modal.textarea}
            value={desc}
            onChangeText={setDesc}
            placeholder="وصف تفصيلي للمشكلة..."
            placeholderTextColor={Colors.textMuted}
            multiline
            numberOfLines={4}
            textAlign="right"
            textAlignVertical="top"
          />

          <Button title="إرسال الطلب" onPress={submit} loading={saving} style={{ marginTop: Spacing.md }} />
        </ScrollView>
      </View>
    </Modal>
  );
}

const styles = StyleSheet.create({
  root: { flex: 1, backgroundColor: Colors.bg },

  topBar: {
    paddingHorizontal: Spacing.md,
    paddingVertical: Spacing.sm,
    gap: Spacing.sm,
    alignItems: 'center',
  },
  filterRow: { flexDirection: 'row', gap: 8 },
  filterBtn: {
    paddingHorizontal: 12, paddingVertical: 6,
    borderRadius: Radius.full,
    backgroundColor: Colors.white,
    borderWidth: 1, borderColor: Colors.border,
  },
  filterBtnActive: { backgroundColor: Colors.primary, borderColor: Colors.primary },
  filterLabel:       { fontSize: FontSize.xs, color: Colors.textSecondary, fontWeight: '500' },
  filterLabelActive: { color: Colors.white },

  addBtn: {
    paddingHorizontal: 14, paddingVertical: 8,
    borderRadius: Radius.md,
    backgroundColor: Colors.primary,
  },
  addBtnText: { color: Colors.white, fontSize: FontSize.xs, fontWeight: '700' },

  totalLabel: {
    fontSize: FontSize.xs, color: Colors.textMuted,
    textAlign: 'right', paddingHorizontal: Spacing.lg, marginBottom: Spacing.xs,
  },

  list: { paddingHorizontal: Spacing.md, paddingBottom: Spacing.xl },

  card: {
    backgroundColor: Colors.white,
    borderRadius: Radius.md,
    padding: Spacing.md,
    marginBottom: Spacing.sm,
    borderLeftWidth: 4,
    ...Shadow.sm,
  },
  title: { fontSize: FontSize.md, fontWeight: '700', color: Colors.textPrimary },
  sub:   { fontSize: FontSize.xs, color: Colors.textMuted, marginTop: 2 },
  desc:  { fontSize: FontSize.xs, color: Colors.textSecondary, marginTop: 4, lineHeight: 18 },
  cost:  { fontSize: FontSize.xs, color: Colors.primary, marginTop: 4, fontWeight: '600' },
});

const modal = StyleSheet.create({
  root:   { flex: 1, backgroundColor: Colors.bg },
  header: {
    padding: Spacing.md,
    borderBottomWidth: 1, borderBottomColor: Colors.border,
    backgroundColor: Colors.white,
    justifyContent: 'space-between',
  },
  cancel:      { color: Colors.primary, fontSize: FontSize.md },
  headerTitle: { fontSize: FontSize.lg, fontWeight: '700', color: Colors.textPrimary },
  scroll:      { flex: 1 },
  content:     { padding: Spacing.md },

  groupLabel: {
    fontSize: FontSize.sm, fontWeight: '600',
    color: Colors.textSecondary, marginBottom: Spacing.sm,
    textAlign: 'right',
  },
  chipRow: { flexWrap: 'wrap', gap: 8, marginBottom: Spacing.md },
  chip: {
    paddingHorizontal: 12, paddingVertical: 6,
    borderRadius: Radius.full,
    borderWidth: 1.5, borderColor: Colors.border,
    backgroundColor: Colors.white,
  },
  chipText: { fontSize: FontSize.xs, color: Colors.textSecondary, fontWeight: '500' },

  textarea: {
    borderWidth: 1.5, borderColor: Colors.border,
    borderRadius: Radius.md, padding: Spacing.md,
    minHeight: 100, fontSize: FontSize.md,
    color: Colors.textPrimary, backgroundColor: Colors.white,
  },
});

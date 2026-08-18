/**
 * إدارة الزوار — Visitor Screen
 */
import React, { useEffect, useState, useCallback } from 'react';
import {
  View, Text, StyleSheet, FlatList, TouchableOpacity,
  RefreshControl, Alert, TextInput, Modal,
} from 'react-native';
import { Colors, Spacing, FontSize, Radius, Shadow } from '../../constants/theme';
import { Card, Badge, Loader, EmptyState, SectionHeader } from '../../components/ui';
import api from '../../services/api';

interface Visitor {
  id: number;
  name: string;
  phone?: string;
  id_number?: string;
  purpose: string;
  property_name?: string;
  unit_number?: string;
  status: 'pending' | 'approved' | 'rejected' | 'visited';
  scheduled_at?: string;
  created_at: string;
}

const STATUS_CONFIG: Record<string, { label: string; color: string; icon: string }> = {
  pending:  { label: 'بانتظار الموافقة', color: Colors.warning, icon: '' },
  approved: { label: 'تمت الموافقة',      color: Colors.success, icon: '' },
  rejected: { label: 'مرفوض',             color: Colors.error,   icon: '' },
  visited:  { label: 'زار',               color: Colors.info,    icon: '' },
};

export default function VisitorScreen() {
  const [visitors, setVisitors]         = useState<Visitor[]>([]);
  const [loading, setLoading]           = useState(true);
  const [refreshing, setRefreshing]     = useState(false);
  const [showModal, setShowModal]       = useState(false);
  const [filterStatus, setFilterStatus] = useState<string | null>(null);
  const [form, setForm] = useState({
    name: '', phone: '', id_number: '', purpose: '',
    unit_number: '', scheduled_at: '',
  });

  const load = useCallback(async () => {
    try {
      const res = await api.get('/visitors', {
        params: { status: filterStatus || undefined },
      });
      setVisitors(res.data?.items ?? res.data ?? []);
    } catch (e) { console.error(e); }
    finally { setLoading(false); setRefreshing(false); }
  }, [filterStatus]);

  useEffect(() => { load(); }, [load]);

  const registerVisitor = async () => {
    if (!form.name.trim() || !form.purpose.trim()) {
      Alert.alert('تنبيه', 'الاسم والغرض من الزيارة مطلوبان');
      return;
    }
    try {
      await api.post('/visitors', form);
      setShowModal(false);
      setForm({ name: '', phone: '', id_number: '', purpose: '', unit_number: '', scheduled_at: '' });
      load();
      Alert.alert('', 'تم تسجيل الزيارة بنجاح');
    } catch (e: any) {
      Alert.alert('خطأ', e?.response?.data?.detail || 'فشل التسجيل');
    }
  };

  const updateStatus = async (id: number, status: string) => {
    try {
      await api.patch(`/visitors/${id}`, { status });
      setVisitors(prev => prev.map(v => v.id === id ? { ...v, status: status as any } : v));
    } catch { Alert.alert('خطأ', 'فشل تحديث الحالة'); }
  };

  if (loading) return <Loader />;

  const statuses = ['pending', 'approved', 'rejected', 'visited'];

  return (
    <View style={styles.root}>
      {/* Filter Row */}
      <FlatList
        horizontal
        data={[null, ...statuses]}
        keyExtractor={s => s ?? 'all'}
        showsHorizontalScrollIndicator={false}
        contentContainerStyle={styles.filterRow}
        renderItem={({ item: s }) => (
          <TouchableOpacity
            style={[styles.chip, filterStatus === s && styles.chipActive]}
            onPress={() => setFilterStatus(s)}
          >
            <Text style={[styles.chipText, filterStatus === s && styles.chipTextActive]}>
              {s ? STATUS_CONFIG[s].label : 'الكل'}
            </Text>
          </TouchableOpacity>
        )}
      />

      {/* Add Button */}
      <TouchableOpacity style={styles.addBtn} onPress={() => setShowModal(true)}>
        <Text style={styles.addBtnText}>+ تسجيل زيارة جديدة</Text>
      </TouchableOpacity>

      {/* List */}
      <FlatList
        data={visitors}
        keyExtractor={v => String(v.id)}
        refreshControl={
          <RefreshControl refreshing={refreshing}
            onRefresh={() => { setRefreshing(true); load(); }}
            colors={[Colors.primary]} tintColor={Colors.primary} />
        }
        ListEmptyComponent={<EmptyState icon="" title="لا توجد زيارات" />}
        contentContainerStyle={styles.list}
        renderItem={({ item: v }) => {
          const cfg = STATUS_CONFIG[v.status];
          return (
            <Card style={styles.visitorCard}>
              <View style={styles.visitorHeader}>
                <View>
                  <Text style={styles.visitorName}>{v.name}</Text>
                  {v.phone && <Text style={styles.visitorPhone}> {v.phone}</Text>}
                  {v.id_number && <Text style={styles.visitorId}> {v.id_number}</Text>}
                </View>
                <Badge label={cfg.label} color={cfg.color} />
              </View>
              <Text style={styles.purpose}>الغرض: {v.purpose}</Text>
              {v.unit_number && <Text style={styles.unit}>الوحدة: {v.unit_number}</Text>}
              {v.scheduled_at && (
                <Text style={styles.scheduled}>
                   {new Date(v.scheduled_at).toLocaleString('ar-QA')}
                </Text>
              )}
              {v.status === 'pending' && (
                <View style={styles.actionRow}>
                  <TouchableOpacity
                    style={[styles.actionBtn, { backgroundColor: Colors.success }]}
                    onPress={() => updateStatus(v.id, 'approved')}
                  >
                    <Text style={styles.actionBtnText}>موافقة</Text>
                  </TouchableOpacity>
                  <TouchableOpacity
                    style={[styles.actionBtn, { backgroundColor: Colors.error }]}
                    onPress={() => updateStatus(v.id, 'rejected')}
                  >
                    <Text style={styles.actionBtnText}>رفض</Text>
                  </TouchableOpacity>
                  <TouchableOpacity
                    style={[styles.actionBtn, { backgroundColor: Colors.info }]}
                    onPress={() => updateStatus(v.id, 'visited')}
                  >
                    <Text style={styles.actionBtnText}>زيارة</Text>
                  </TouchableOpacity>
                </View>
              )}
            </Card>
          );
        }}
      />

      {/* Register Modal */}
      <Modal visible={showModal} animationType="slide" transparent onRequestClose={() => setShowModal(false)}>
        <View style={styles.modalOverlay}>
          <View style={styles.modalContent}>
            <Text style={styles.modalTitle}>تسجيل زيارة جديدة</Text>
            {[
              { key: 'name',         label: 'اسم الزائر *',    placeholder: 'الاسم الكامل' },
              { key: 'phone',        label: 'رقم الهاتف',       placeholder: '+974 xxxx xxxx' },
              { key: 'id_number',    label: 'رقم الهوية',       placeholder: 'رقم الهوية الوطنية' },
              { key: 'purpose',      label: 'غرض الزيارة *',   placeholder: 'فحص عقار / اجتماع...' },
              { key: 'unit_number',  label: 'رقم الوحدة',       placeholder: 'A-101' },
              { key: 'scheduled_at', label: 'موعد الزيارة',     placeholder: '2025-01-15 10:00' },
            ].map(f => (
              <View key={f.key} style={styles.formField}>
                <Text style={styles.formLabel}>{f.label}</Text>
                <TextInput
                  style={styles.formInput}
                  value={(form as any)[f.key]}
                  onChangeText={v => setForm(p => ({ ...p, [f.key]: v }))}
                  placeholder={f.placeholder}
                  placeholderTextColor={Colors.textMuted}
                  textAlign="right"
                />
              </View>
            ))}
            <View style={styles.modalActions}>
              <TouchableOpacity style={styles.cancelBtn} onPress={() => setShowModal(false)}>
                <Text style={styles.cancelBtnText}>إلغاء</Text>
              </TouchableOpacity>
              <TouchableOpacity style={styles.submitBtn} onPress={registerVisitor}>
                <Text style={styles.submitBtnText}>تسجيل</Text>
              </TouchableOpacity>
            </View>
          </View>
        </View>
      </Modal>
    </View>
  );
}

const styles = StyleSheet.create({
  root:            { flex: 1, backgroundColor: Colors.bg },
  filterRow:       { paddingHorizontal: Spacing.md, paddingVertical: Spacing.sm, gap: Spacing.xs },
  chip:            {
    paddingHorizontal: Spacing.sm, paddingVertical: 6,
    borderRadius: Radius.full, backgroundColor: Colors.white,
    borderWidth: 1, borderColor: Colors.border,
  },
  chipActive:      { backgroundColor: Colors.primary, borderColor: Colors.primary },
  chipText:        { fontSize: FontSize.xs, color: Colors.textSecondary },
  chipTextActive:  { color: Colors.white, fontWeight: '600' },
  addBtn:          {
    marginHorizontal: Spacing.md, marginBottom: Spacing.sm,
    backgroundColor: Colors.primary, borderRadius: Radius.md,
    padding: Spacing.sm, alignItems: 'center',
  },
  addBtnText:      { color: Colors.white, fontWeight: '700', fontSize: FontSize.md },
  list:            { padding: Spacing.md, gap: Spacing.sm },
  visitorCard:     { gap: Spacing.xs },
  visitorHeader:   { flexDirection: 'row', justifyContent: 'space-between', alignItems: 'flex-start' },
  visitorName:     { fontSize: FontSize.md, fontWeight: '700', color: Colors.textPrimary },
  visitorPhone:    { fontSize: FontSize.sm, color: Colors.textSecondary, marginTop: 2 },
  visitorId:       { fontSize: FontSize.sm, color: Colors.textSecondary },
  purpose:         { fontSize: FontSize.sm, color: Colors.textSecondary },
  unit:            { fontSize: FontSize.sm, color: Colors.info },
  scheduled:       { fontSize: FontSize.sm, color: Colors.textMuted },
  actionRow:       { flexDirection: 'row', gap: Spacing.xs, marginTop: Spacing.xs },
  actionBtn:       { flex: 1, padding: 8, borderRadius: Radius.sm, alignItems: 'center' },
  actionBtnText:   { color: Colors.white, fontSize: FontSize.xs, fontWeight: '700' },
  modalOverlay:    { flex: 1, backgroundColor: '#00000060', justifyContent: 'flex-end' },
  modalContent:    {
    backgroundColor: Colors.white, borderTopLeftRadius: Radius.xl,
    borderTopRightRadius: Radius.xl, padding: Spacing.lg, gap: Spacing.sm,
  },
  modalTitle:      { fontSize: FontSize.lg, fontWeight: '700', color: Colors.textPrimary, textAlign: 'center', marginBottom: Spacing.sm },
  formField:       { gap: 4 },
  formLabel:       { fontSize: FontSize.xs, color: Colors.textMuted, fontWeight: '600' },
  formInput:       {
    borderWidth: 1, borderColor: Colors.border, borderRadius: Radius.sm,
    paddingHorizontal: Spacing.sm, paddingVertical: 10,
    fontSize: FontSize.sm, color: Colors.textPrimary, backgroundColor: Colors.bg,
  },
  modalActions:    { flexDirection: 'row', gap: Spacing.sm, marginTop: Spacing.sm },
  cancelBtn:       { flex: 1, padding: 12, borderRadius: Radius.md, backgroundColor: Colors.bg, alignItems: 'center', borderWidth: 1, borderColor: Colors.border },
  cancelBtnText:   { color: Colors.textSecondary, fontWeight: '600' },
  submitBtn:       { flex: 1, padding: 12, borderRadius: Radius.md, backgroundColor: Colors.primary, alignItems: 'center' },
  submitBtnText:   { color: Colors.white, fontWeight: '700' },
});

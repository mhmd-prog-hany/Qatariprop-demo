/**
 * واتساب — WhatsApp Integration Screen
 */
import React, { useEffect, useState, useCallback } from 'react';
import {
  View, Text, StyleSheet, FlatList, TouchableOpacity,
  RefreshControl, Alert, TextInput, Modal, ScrollView,
} from 'react-native';
import { Colors, Spacing, FontSize, Radius, Shadow } from '../../constants/theme';
import { Card, SectionHeader, Badge, Loader, EmptyState } from '../../components/ui';
import api from '../../services/api';

interface WaMessage {
  id: number;
  recipient_name: string;
  recipient_phone: string;
  template_name: string;
  status: 'pending' | 'sent' | 'delivered' | 'failed' | 'read';
  sent_at?: string;
  created_at: string;
  message_type: 'payment_reminder' | 'contract_expiry' | 'maintenance_update' | 'custom';
}

interface WaTemplate {
  id: string;
  name: string;
  label: string;
  icon: string;
  vars: string[];
}

const TEMPLATES: WaTemplate[] = [
  { id: 'payment_reminder', name: 'تذكير دفع',        icon: '', label: 'تذكير بموعد الدفع',    vars: ['tenant_name', 'amount', 'due_date'] },
  { id: 'contract_expiry',  name: 'انتهاء عقد',       icon: '', label: 'إشعار انتهاء العقد',   vars: ['tenant_name', 'expiry_date'] },
  { id: 'maintenance_done', name: 'صيانة مكتملة',     icon: '', label: 'إشعار اكتمال الصيانة', vars: ['tenant_name', 'request_title'] },
  { id: 'welcome',          name: 'ترحيب بمستأجر',    icon: '', label: 'رسالة ترحيب',          vars: ['tenant_name', 'property_name'] },
];

const STATUS_CONFIG: Record<string, { label: string; color: string }> = {
  pending:   { label: 'في الانتظار', color: Colors.warning },
  sent:      { label: 'مرسلة',       color: Colors.info },
  delivered: { label: 'مستلمة',      color: Colors.success },
  read:      { label: 'مقروءة',      color: Colors.primary },
  failed:    { label: 'فشلت',        color: Colors.error },
};

export default function WhatsAppScreen() {
  const [messages, setMessages]         = useState<WaMessage[]>([]);
  const [loading, setLoading]           = useState(true);
  const [refreshing, setRefreshing]     = useState(false);
  const [showModal, setShowModal]       = useState(false);
  const [selectedTemplate, setTemplate] = useState<WaTemplate | null>(null);
  const [sending, setSending]           = useState(false);
  const [form, setForm] = useState({ phone: '', name: '', vars: {} as Record<string, string> });

  const load = useCallback(async () => {
    try {
      const res = await api.get('/whatsapp/messages', { params: { page_size: 50 } });
      setMessages(res.data?.items ?? res.data ?? []);
    } catch { console.error('WA load error'); }
    finally { setLoading(false); setRefreshing(false); }
  }, []);

  useEffect(() => { load(); }, [load]);

  const sendMessage = async () => {
    if (!selectedTemplate || !form.phone.trim() || !form.name.trim()) {
      Alert.alert('تنبيه', 'يرجى اختيار قالب وإدخال بيانات المستلم');
      return;
    }
    setSending(true);
    try {
      await api.post('/whatsapp/send', {
        template_id: selectedTemplate.id,
        recipient_phone: form.phone,
        recipient_name: form.name,
        variables: form.vars,
      });
      setShowModal(false);
      setTemplate(null);
      setForm({ phone: '', name: '', vars: {} });
      load();
      Alert.alert('', 'تم إرسال الرسالة بنجاح');
    } catch (e: any) {
      Alert.alert('خطأ', e?.response?.data?.detail || 'فشل الإرسال');
    } finally {
      setSending(false);
    }
  };

  const sendBulk = async (templateId: string) => {
    Alert.alert(
      'إرسال جماعي',
      'سيتم إرسال الرسالة لجميع المستأجرين المؤهلين. هل أنت متأكد؟',
      [
        { text: 'إلغاء', style: 'cancel' },
        {
          text: 'إرسال',
          onPress: async () => {
            try {
              const res = await api.post('/whatsapp/send-bulk', { template_id: templateId });
              Alert.alert('', `تم إرسال ${res.data?.sent_count ?? 0} رسالة`);
              load();
            } catch {
              Alert.alert('خطأ', 'فشل الإرسال الجماعي');
            }
          },
        },
      ],
    );
  };

  if (loading) return <Loader />;

  const sentCount      = messages.filter(m => m.status !== 'failed').length;
  const deliveredCount = messages.filter(m => m.status === 'delivered' || m.status === 'read').length;
  const failedCount    = messages.filter(m => m.status === 'failed').length;

  return (
    <View style={styles.root}>
      <ScrollView showsVerticalScrollIndicator={false}>
        {/* Stats */}
        <View style={styles.statsRow}>
          <Card style={styles.statCard}>
            <Text style={styles.statIcon}></Text>
            <Text style={styles.statValue}>{sentCount}</Text>
            <Text style={styles.statLabel}>مرسلة</Text>
          </Card>
          <Card style={styles.statCard}>
            <Text style={styles.statIcon}></Text>
            <Text style={styles.statValue}>{deliveredCount}</Text>
            <Text style={styles.statLabel}>مستلمة</Text>
          </Card>
          <Card style={styles.statCard}>
            <Text style={styles.statIcon}></Text>
            <Text style={styles.statValue}>{failedCount}</Text>
            <Text style={styles.statLabel}>فشلت</Text>
          </Card>
        </View>

        {/* Quick Bulk Actions */}
        <SectionHeader title="إرسال جماعي سريع" />
        <View style={styles.bulkGrid}>
          {TEMPLATES.map(t => (
            <TouchableOpacity key={t.id} style={styles.bulkCard} onPress={() => sendBulk(t.id)}>
              <Text style={styles.bulkIcon}>{t.icon}</Text>
              <Text style={styles.bulkLabel}>{t.label}</Text>
              <Text style={styles.bulkAction}>إرسال للكل ↗</Text>
            </TouchableOpacity>
          ))}
        </View>

        {/* Send Single */}
        <TouchableOpacity style={styles.sendBtn} onPress={() => setShowModal(true)}>
          <Text style={styles.sendBtnText}> إرسال رسالة مخصصة</Text>
        </TouchableOpacity>

        {/* Messages History */}
        <SectionHeader title="سجل الرسائل" />
        {messages.length === 0
          ? <EmptyState icon="" title="لا توجد رسائل مرسلة" />
          : messages.map(m => {
            const cfg = STATUS_CONFIG[m.status];
            return (
              <Card key={m.id} style={styles.msgCard}>
                <View style={styles.msgHeader}>
                  <View>
                    <Text style={styles.recipientName}>{m.recipient_name}</Text>
                    <Text style={styles.recipientPhone}>{m.recipient_phone}</Text>
                  </View>
                  <Badge label={cfg.label} color={cfg.color} />
                </View>
                <Text style={styles.templateName}> {m.template_name}</Text>
                <Text style={styles.msgTime}>
                  {new Date(m.sent_at ?? m.created_at).toLocaleString('ar-QA')}
                </Text>
              </Card>
            );
          })}

        <View style={{ height: Spacing.xl }} />
      </ScrollView>

      {/* Send Modal */}
      <Modal visible={showModal} animationType="slide" transparent
        onRequestClose={() => setShowModal(false)}>
        <View style={styles.modalOverlay}>
          <View style={styles.modalContent}>
            <Text style={styles.modalTitle}>إرسال رسالة واتساب</Text>

            <Text style={styles.sectionLabel}>اختر القالب</Text>
            <View style={styles.templateGrid}>
              {TEMPLATES.map(t => (
                <TouchableOpacity
                  key={t.id}
                  style={[styles.templateChip, selectedTemplate?.id === t.id && styles.templateChipActive]}
                  onPress={() => { setTemplate(t); setForm(p => ({ ...p, vars: {} })); }}
                >
                  <Text>{t.icon} {t.name}</Text>
                </TouchableOpacity>
              ))}
            </View>

            <Text style={styles.sectionLabel}>بيانات المستلم</Text>
            <TextInput style={styles.input} value={form.name} onChangeText={v => setForm(p => ({ ...p, name: v }))}
              placeholder="اسم المستلم" placeholderTextColor={Colors.textMuted} textAlign="right" />
            <TextInput style={styles.input} value={form.phone} onChangeText={v => setForm(p => ({ ...p, phone: v }))}
              placeholder="+974 xxxx xxxx" placeholderTextColor={Colors.textMuted} textAlign="right"
              keyboardType="phone-pad" />

            {selectedTemplate?.vars.map(v => (
              <TextInput key={v} style={styles.input}
                value={form.vars[v] ?? ''}
                onChangeText={val => setForm(p => ({ ...p, vars: { ...p.vars, [v]: val } }))}
                placeholder={v.replace(/_/g, ' ')}
                placeholderTextColor={Colors.textMuted} textAlign="right" />
            ))}

            <View style={styles.modalActions}>
              <TouchableOpacity style={styles.cancelBtn} onPress={() => setShowModal(false)}>
                <Text style={styles.cancelBtnText}>إلغاء</Text>
              </TouchableOpacity>
              <TouchableOpacity
                style={[styles.greenBtn, sending && { opacity: 0.6 }]}
                onPress={sendMessage} disabled={sending}>
                <Text style={styles.greenBtnText}>{sending ? 'جارٍ الإرسال...' : ' إرسال'}</Text>
              </TouchableOpacity>
            </View>
          </View>
        </View>
      </Modal>
    </View>
  );
}

const styles = StyleSheet.create({
  root:              { flex: 1, backgroundColor: Colors.bg },
  statsRow:          { flexDirection: 'row', padding: Spacing.md, gap: Spacing.sm },
  statCard:          { flex: 1, alignItems: 'center', gap: 4 },
  statIcon:          { fontSize: 20 },
  statValue:         { fontSize: FontSize.xl, fontWeight: '800', color: Colors.textPrimary },
  statLabel:         { fontSize: FontSize.xs, color: Colors.textMuted },
  bulkGrid:          { flexDirection: 'row', flexWrap: 'wrap', paddingHorizontal: Spacing.md, gap: Spacing.sm, marginBottom: Spacing.sm },
  bulkCard:          {
    width: '47%', backgroundColor: Colors.white, borderRadius: Radius.md,
    padding: Spacing.sm, ...Shadow.sm, gap: 4,
    borderLeftWidth: 3, borderLeftColor: '#25D366',
  },
  bulkIcon:          { fontSize: 22 },
  bulkLabel:         { fontSize: FontSize.sm, fontWeight: '600', color: Colors.textPrimary },
  bulkAction:        { fontSize: FontSize.xs, color: '#25D366', fontWeight: '700' },
  sendBtn:           {
    marginHorizontal: Spacing.md, marginBottom: Spacing.sm,
    backgroundColor: '#25D366', borderRadius: Radius.md,
    padding: Spacing.sm, alignItems: 'center',
  },
  sendBtnText:       { color: Colors.white, fontWeight: '700', fontSize: FontSize.md },
  msgCard:           { marginHorizontal: Spacing.md, marginBottom: Spacing.sm, gap: 4 },
  msgHeader:         { flexDirection: 'row', justifyContent: 'space-between', alignItems: 'flex-start' },
  recipientName:     { fontSize: FontSize.md, fontWeight: '700', color: Colors.textPrimary },
  recipientPhone:    { fontSize: FontSize.xs, color: Colors.textMuted },
  templateName:      { fontSize: FontSize.sm, color: Colors.textSecondary },
  msgTime:           { fontSize: FontSize.xs, color: Colors.textMuted },
  modalOverlay:      { flex: 1, backgroundColor: '#00000060', justifyContent: 'flex-end' },
  modalContent:      {
    backgroundColor: Colors.white, borderTopLeftRadius: Radius.xl,
    borderTopRightRadius: Radius.xl, padding: Spacing.lg, gap: Spacing.sm,
    maxHeight: '85%',
  },
  modalTitle:        { fontSize: FontSize.lg, fontWeight: '700', color: Colors.textPrimary, textAlign: 'center' },
  sectionLabel:      { fontSize: FontSize.sm, fontWeight: '700', color: Colors.textSecondary, marginTop: Spacing.xs },
  templateGrid:      { flexDirection: 'row', flexWrap: 'wrap', gap: Spacing.xs },
  templateChip:      {
    paddingHorizontal: Spacing.sm, paddingVertical: 6,
    backgroundColor: Colors.bg, borderRadius: Radius.sm,
    borderWidth: 1, borderColor: Colors.border,
  },
  templateChipActive: { backgroundColor: '#25D36615', borderColor: '#25D366' },
  input:             {
    borderWidth: 1, borderColor: Colors.border, borderRadius: Radius.sm,
    paddingHorizontal: Spacing.sm, paddingVertical: 10,
    fontSize: FontSize.sm, color: Colors.textPrimary, backgroundColor: Colors.bg,
  },
  modalActions:      { flexDirection: 'row', gap: Spacing.sm, marginTop: Spacing.xs },
  cancelBtn:         { flex: 1, padding: 12, borderRadius: Radius.md, backgroundColor: Colors.bg, alignItems: 'center', borderWidth: 1, borderColor: Colors.border },
  cancelBtnText:     { color: Colors.textSecondary, fontWeight: '600' },
  greenBtn:          { flex: 1, padding: 12, borderRadius: Radius.md, backgroundColor: '#25D366', alignItems: 'center' },
  greenBtnText:      { color: Colors.white, fontWeight: '700' },
});

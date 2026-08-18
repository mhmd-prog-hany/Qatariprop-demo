/**
 * بوابة المستأجر — Tenant Portal Screen
 * مساحة المستأجر الذاتية: ملخص العقد، المدفوعات المعلقة والدفع الإلكتروني،
 * طلبات الصيانة (عرض + إنشاء)، وبيانات الاتصال.
 */
import React, { useEffect, useState, useCallback } from 'react';
import {
  View, Text, StyleSheet, ScrollView, RefreshControl,
  TouchableOpacity, TextInput, Modal, Linking, Alert,
} from 'react-native';
import { format } from 'date-fns';
import { Colors, Spacing, FontSize, Radius, Shadow } from '../../constants/theme';
import { Card, KpiCard, SectionHeader, Badge, Loader, EmptyState, Button } from '../../components/ui';
import { tenantPortalApi } from '../../services/api';

//  Types 
interface MoneyVal { amount: string; currency: string }

interface TenantSummary {
  has_tenant_profile: boolean;
  tenant: {
    id: number; full_name: string; full_name_ar: string;
    reference_code?: string; phone?: string; email?: string;
  } | null;
  active_contract: {
    id: number; contract_number?: string; property_name?: string;
    start_date?: string; end_date?: string;
    monthly_rent?: MoneyVal | null;
  } | null;
  days_to_expiry: number | null;
  pending_payments: PaymentItem[];
  pending_payments_total: MoneyVal;
  paid_payments_recent: PaymentItem[];
  maintenance_requests_recent: MaintenanceItem[];
  open_maintenance_count: number;
}

interface PaymentItem {
  id: number; reference_number?: string; status: string;
  amount_due?: MoneyVal | null; amount_paid?: MoneyVal | null;
  due_date?: string; payment_date?: string; payment_type?: string;
}

interface MaintenanceItem {
  id: number; reference_number?: string; status: string; priority: string;
  category: string; title: string; description?: string;
  created_at?: string; days_open?: number;
}

type TabKey = 'overview' | 'payments' | 'maintenance' | 'profile';

const TABS: { key: TabKey; label: string; icon: string }[] = [
  { key: 'overview',    label: 'نظرة عامة', icon: '' },
  { key: 'payments',    label: 'المدفوعات', icon: '' },
  { key: 'maintenance', label: 'الصيانة',   icon: '' },
  { key: 'profile',     label: 'حسابي',     icon: '' },
];

const PAYMENT_STATUS_CFG: Record<string, { label: string; color: string; bg: string }> = {
  paid:      { label: 'مدفوع',  color: Colors.success, bg: Colors.paidBg },
  pending:   { label: 'معلق',   color: Colors.warning, bg: Colors.pendingBg },
  overdue:   { label: 'متأخر',  color: Colors.error,   bg: Colors.overdueBg },
  partial:   { label: 'جزئي',   color: Colors.info,    bg: '#EBF5FB' },
  waived:    { label: 'معفى',   color: Colors.textMuted, bg: Colors.bg },
  refunded:  { label: 'مُسترد', color: Colors.textMuted, bg: Colors.bg },
  cancelled: { label: 'ملغي',   color: Colors.textMuted, bg: Colors.bg },
};

const MAINT_STATUS_CFG: Record<string, { label: string; color: string }> = {
  open:           { label: 'مفتوح',        color: Colors.warning },
  assigned:       { label: 'مُسند',         color: Colors.info },
  in_progress:    { label: 'قيد التنفيذ',   color: Colors.primary },
  pending_parts:  { label: 'بانتظار قطع',   color: Colors.warning },
  completed:      { label: 'مكتمل',        color: Colors.success },
  closed:         { label: 'مغلق',         color: Colors.textMuted },
  cancelled:      { label: 'ملغي',         color: Colors.textMuted },
};

const CATEGORY_LABELS: Record<string, string> = {
  plumbing: 'سباكة', electrical: 'كهرباء', hvac: 'تكييف', structural: 'هيكلي',
  painting: 'دهان', cleaning: 'تنظيف', pest_control: 'مكافحة آفات',
  appliances: 'أجهزة', security: 'أمن', landscaping: 'تنسيق حدائق', other: 'أخرى',
};

const PRIORITY_LABELS: Record<string, { label: string; color: string }> = {
  low:       { label: 'منخفض', color: Colors.textMuted },
  medium:    { label: 'متوسط', color: Colors.info },
  high:      { label: 'عالي',  color: Colors.warning },
  urgent:    { label: 'عاجل',  color: Colors.error },
  emergency: { label: 'طارئ',  color: Colors.accent },
};

const fmtMoney = (m?: MoneyVal | null) => {
  if (!m) return '-';
  const n = Number(m.amount);
  if (Number.isNaN(n)) return `${m.amount} ${m.currency}`;
  return `${n.toLocaleString('ar-QA')} ${m.currency === 'QAR' ? 'ر.ق' : m.currency}`;
};

const fmtDate = (d?: string) => {
  if (!d) return '-';
  try { return format(new Date(d), 'dd/MM/yyyy'); } catch { return d; }
};

export default function TenantPortalScreen() {
  const [tab, setTab]               = useState<TabKey>('overview');
  const [summary, setSummary]       = useState<TenantSummary | null>(null);
  const [loading, setLoading]       = useState(true);
  const [refreshing, setRefreshing] = useState(false);
  const [payingId, setPayingId]     = useState<number | null>(null);

  const load = useCallback(async () => {
    try {
      const data = await tenantPortalApi.summary();
      setSummary(data);
    } catch (e) {
      console.error('tenant-portal summary error', e);
    } finally {
      setLoading(false);
      setRefreshing(false);
    }
  }, []);

  useEffect(() => { load(); }, [load]);

  const onRefresh = () => { setRefreshing(true); load(); };

  const handlePay = async (paymentId: number) => {
    setPayingId(paymentId);
    try {
      const res = await tenantPortalApi.payInvoice(paymentId);
      if (res?.checkout_url) {
        const supported = await Linking.canOpenURL(res.checkout_url);
        if (supported) {
          await Linking.openURL(res.checkout_url);
        } else {
          Alert.alert('تعذر فتح رابط الدفع', res.checkout_url);
        }
      } else {
        Alert.alert('خطأ', 'تعذر بدء عملية الدفع');
      }
    } catch (e: any) {
      Alert.alert('خطأ', e?.response?.data?.detail || 'فشل بدء عملية الدفع');
    } finally {
      setPayingId(null);
    }
  };

  if (loading) return <Loader />;

  if (summary && !summary.has_tenant_profile) {
    return (
      <View style={styles.root}>
        <EmptyState
          icon=""
          title="لا يوجد ملف مستأجر مرتبط"
          subtitle="يرجى التواصل مع إدارة العقار لربط حسابك بملف المستأجر"
        />
      </View>
    );
  }

  return (
    <View style={styles.root}>
      {/* Tabs */}
      <View style={styles.tabBar}>
        {TABS.map(t => (
          <TouchableOpacity
            key={t.key}
            style={[styles.tabBtn, tab === t.key && styles.tabBtnActive]}
            onPress={() => setTab(t.key)}
            activeOpacity={0.8}
          >
            <Text style={styles.tabIcon}>{t.icon}</Text>
            <Text style={[styles.tabLabel, tab === t.key && styles.tabLabelActive]}>
              {t.label}
            </Text>
          </TouchableOpacity>
        ))}
      </View>

      <ScrollView
        style={{ flex: 1 }}
        showsVerticalScrollIndicator={false}
        refreshControl={
          <RefreshControl refreshing={refreshing} onRefresh={onRefresh}
            colors={[Colors.primary]} tintColor={Colors.primary} />
        }
      >
        {tab === 'overview' && (
          <OverviewTab summary={summary} onPay={handlePay} payingId={payingId} onGoTab={setTab} />
        )}
        {tab === 'payments' && <PaymentsTab onPay={handlePay} payingId={payingId} />}
        {tab === 'maintenance' && <MaintenanceTab onCreated={load} />}
        {tab === 'profile' && <ProfileTab summary={summary} onUpdated={load} />}

        <View style={{ height: Spacing.xl }} />
      </ScrollView>
    </View>
  );
}

// 
// Overview Tab
// 
function OverviewTab({
  summary, onPay, payingId, onGoTab,
}: {
  summary: TenantSummary | null;
  onPay: (id: number) => void;
  payingId: number | null;
  onGoTab: (t: TabKey) => void;
}) {
  const contract = summary?.active_contract;
  const expiry = summary?.days_to_expiry;

  return (
    <View>
      {/* Banner */}
      <View style={styles.banner}>
        <Text style={styles.bannerTitle}>بوابة المستأجر</Text>
        <Text style={styles.bannerSub}>
          مرحباً {summary?.tenant?.full_name_ar || summary?.tenant?.full_name || ''}
        </Text>
        {contract ? (
          <View style={styles.expiryBadge}>
            <Text style={styles.expiryText}>
              {expiry != null && expiry >= 0
                ? `العقد ينتهي خلال ${expiry} يوم`
                : expiry != null
                  ? 'العقد منتهي'
                  : 'لا يوجد تاريخ انتهاء محدد'}
            </Text>
          </View>
        ) : (
          <View style={styles.expiryBadge}>
            <Text style={styles.expiryText}>لا يوجد عقد نشط حالياً</Text>
          </View>
        )}
      </View>

      {/* KPIs */}
      <View style={styles.kpiGrid}>
        <KpiCard icon="" label="مستحق الدفع"
          value={fmtMoney(summary?.pending_payments_total)} color={Colors.warning} />
        <KpiCard icon="" label="فواتير معلقة"
          value={summary?.pending_payments?.length ?? 0} color={Colors.info} />
        <KpiCard icon="" label="طلبات صيانة مفتوحة"
          value={summary?.open_maintenance_count ?? 0} color={Colors.primary} />
        <KpiCard icon="" label="العقار"
          value={contract?.property_name ?? '-'} color={Colors.gold} />
      </View>

      {/* Active contract */}
      {contract && (
        <>
          <SectionHeader title="العقد الحالي" />
          <Card style={styles.contractCard}>
            <View style={styles.contractRow}>
              <Text style={styles.contractLabel}>رقم العقد</Text>
              <Text style={styles.contractValue}>{contract.contract_number || '-'}</Text>
            </View>
            <View style={styles.contractRow}>
              <Text style={styles.contractLabel}>الإيجار الشهري</Text>
              <Text style={[styles.contractValue, { color: Colors.primary, fontWeight: '800' }]}>
                {fmtMoney(contract.monthly_rent)}
              </Text>
            </View>
            <View style={styles.contractRow}>
              <Text style={styles.contractLabel}>تاريخ البداية</Text>
              <Text style={styles.contractValue}>{fmtDate(contract.start_date)}</Text>
            </View>
            <View style={styles.contractRow}>
              <Text style={styles.contractLabel}>تاريخ الانتهاء</Text>
              <Text style={styles.contractValue}>{fmtDate(contract.end_date)}</Text>
            </View>
          </Card>
        </>
      )}

      {/* Pending payments preview */}
      <SectionHeader
        title="فواتير معلّقة"
        action={summary?.pending_payments?.length ? 'عرض الكل' : undefined}
        onAction={() => onGoTab('payments')}
      />
      {!summary?.pending_payments?.length ? (
        <EmptyState icon="" title="لا توجد فواتير معلّقة" subtitle="جميع المدفوعات محدّثة" />
      ) : (
        summary.pending_payments.slice(0, 3).map(p => (
          <PaymentCard key={p.id} item={p} onPay={onPay} paying={payingId === p.id} />
        ))
      )}

      {/* Recent maintenance preview */}
      <SectionHeader
        title="طلبات صيانة حديثة"
        action="عرض الكل"
        onAction={() => onGoTab('maintenance')}
      />
      {!summary?.maintenance_requests_recent?.length ? (
        <EmptyState icon="" title="لا توجد طلبات صيانة" />
      ) : (
        summary.maintenance_requests_recent.map(m => (
          <MaintenanceCard key={m.id} item={m} />
        ))
      )}
    </View>
  );
}

// 
// Payments Tab
// 
function PaymentsTab({
  onPay, payingId,
}: { onPay: (id: number) => void; payingId: number | null }) {
  const [items, setItems]   = useState<PaymentItem[]>([]);
  const [loading, setLoading] = useState(true);
  const [filter, setFilter] = useState('');

  const FILTERS = [
    { key: '', label: 'الكل' },
    { key: 'pending', label: 'معلق' },
    { key: 'paid', label: 'مدفوع' },
    { key: 'overdue', label: 'متأخر' },
  ];

  const load = useCallback(async () => {
    setLoading(true);
    try {
      const data = await tenantPortalApi.payments({ page: 1, page_size: 50, status: filter || undefined });
      setItems(data.items ?? []);
    } catch (e) {
      console.error(e);
    } finally {
      setLoading(false);
    }
  }, [filter]);

  useEffect(() => { load(); }, [load]);

  return (
    <View>
      <View style={styles.filterRow}>
        {FILTERS.map(f => (
          <TouchableOpacity
            key={f.key}
            style={[styles.filterBtn, filter === f.key && styles.filterBtnActive]}
            onPress={() => setFilter(f.key)}
          >
            <Text style={[styles.filterLabel, filter === f.key && styles.filterLabelActive]}>
              {f.label}
            </Text>
          </TouchableOpacity>
        ))}
      </View>

      {loading ? (
        <Loader />
      ) : items.length === 0 ? (
        <EmptyState icon="" title="لا توجد مدفوعات" subtitle="جرّب تغيير الفلتر" />
      ) : (
        <View style={{ paddingHorizontal: Spacing.md }}>
          {items.map(p => (
            <PaymentCard key={p.id} item={p} onPay={onPay} paying={payingId === p.id} />
          ))}
        </View>
      )}
    </View>
  );
}

function PaymentCard({
  item, onPay, paying,
}: { item: PaymentItem; onPay: (id: number) => void; paying: boolean }) {
  const cfg = PAYMENT_STATUS_CFG[item.status] || { label: item.status, color: Colors.textMuted, bg: Colors.bg };
  const canPay = item.status === 'pending' || item.status === 'overdue' || item.status === 'partial';

  return (
    <Card style={styles.paymentCard}>
      <View style={styles.paymentRow}>
        <View style={[styles.statusBar, { backgroundColor: cfg.color }]} />
        <View style={{ flex: 1 }}>
          <Text style={styles.paymentRef}>{item.reference_number || `#${item.id}`}</Text>
          <Text style={styles.paymentMeta}> استحقاق: {fmtDate(item.due_date)}</Text>
          {item.payment_date && (
            <Text style={styles.paymentMetaPaid}> تاريخ الدفع: {fmtDate(item.payment_date)}</Text>
          )}
        </View>
        <View style={{ alignItems: 'flex-end', gap: 6 }}>
          <Text style={[styles.paymentAmount, { color: cfg.color }]}>
            {fmtMoney(item.amount_due)}
          </Text>
          <Badge label={cfg.label} color={cfg.color} />
        </View>
      </View>
      {canPay && (
        <Button
          title={paying ? 'جارٍ التحويل...' : ' ادفع الآن'}
          onPress={() => onPay(item.id)}
          loading={paying}
          style={styles.payBtn}
        />
      )}
    </Card>
  );
}

// 
// Maintenance Tab
// 
function MaintenanceTab({ onCreated }: { onCreated: () => void }) {
  const [items, setItems]     = useState<MaintenanceItem[]>([]);
  const [loading, setLoading] = useState(true);
  const [showModal, setShowModal] = useState(false);
  const [submitting, setSubmitting] = useState(false);
  const [form, setForm] = useState({
    title: '', description: '', category: 'plumbing', priority: 'medium',
  });

  const load = useCallback(async () => {
    setLoading(true);
    try {
      const data = await tenantPortalApi.maintenance({ page: 1, page_size: 50 });
      setItems(data.items ?? []);
    } catch (e) {
      console.error(e);
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => { load(); }, [load]);

  const submit = async () => {
    if (!form.title.trim() || form.title.trim().length < 5) {
      Alert.alert('تنبيه', 'يرجى إدخال عنوان لا يقل عن 5 أحرف');
      return;
    }
    setSubmitting(true);
    try {
      await tenantPortalApi.createMaintenance(form);
      setShowModal(false);
      setForm({ title: '', description: '', category: 'plumbing', priority: 'medium' });
      load();
      onCreated();
      Alert.alert('', 'تم إرسال طلب الصيانة بنجاح');
    } catch (e: any) {
      Alert.alert('خطأ', e?.response?.data?.detail || 'فشل إرسال الطلب');
    } finally {
      setSubmitting(false);
    }
  };

  return (
    <View>
      <TouchableOpacity style={styles.newRequestBtn} onPress={() => setShowModal(true)} activeOpacity={0.85}>
        <Text style={styles.newRequestText}>+ طلب صيانة جديد</Text>
      </TouchableOpacity>

      {loading ? (
        <Loader />
      ) : items.length === 0 ? (
        <EmptyState icon="" title="لا توجد طلبات صيانة" subtitle="اضغط أعلاه لإنشاء طلب جديد" />
      ) : (
        <View style={{ paddingHorizontal: Spacing.md }}>
          {items.map(m => <MaintenanceCard key={m.id} item={m} />)}
        </View>
      )}

      <Modal visible={showModal} animationType="slide" transparent onRequestClose={() => setShowModal(false)}>
        <View style={styles.modalOverlay}>
          <View style={styles.modalContent}>
            <Text style={styles.modalTitle}>طلب صيانة جديد</Text>

            <Text style={styles.sectionLabel}>العنوان</Text>
            <TextInput
              style={styles.input}
              value={form.title}
              onChangeText={v => setForm(p => ({ ...p, title: v }))}
              placeholder="مثال: تسريب مياه في الحمام"
              placeholderTextColor={Colors.textMuted}
              textAlign="right"
            />

            <Text style={styles.sectionLabel}>الوصف</Text>
            <TextInput
              style={[styles.input, { height: 90, textAlignVertical: 'top' }]}
              value={form.description}
              onChangeText={v => setForm(p => ({ ...p, description: v }))}
              placeholder="تفاصيل إضافية عن المشكلة"
              placeholderTextColor={Colors.textMuted}
              textAlign="right"
              multiline
            />

            <Text style={styles.sectionLabel}>نوع الصيانة</Text>
            <View style={styles.chipGrid}>
              {Object.entries(CATEGORY_LABELS).map(([key, label]) => (
                <TouchableOpacity
                  key={key}
                  style={[styles.chip, form.category === key && styles.chipActive]}
                  onPress={() => setForm(p => ({ ...p, category: key }))}
                >
                  <Text style={[styles.chipText, form.category === key && styles.chipTextActive]}>{label}</Text>
                </TouchableOpacity>
              ))}
            </View>

            <Text style={styles.sectionLabel}>الأولوية</Text>
            <View style={styles.chipGrid}>
              {Object.entries(PRIORITY_LABELS).map(([key, cfg]) => (
                <TouchableOpacity
                  key={key}
                  style={[
                    styles.chip,
                    form.priority === key && { backgroundColor: cfg.color + '20', borderColor: cfg.color },
                  ]}
                  onPress={() => setForm(p => ({ ...p, priority: key }))}
                >
                  <Text style={[styles.chipText, form.priority === key && { color: cfg.color, fontWeight: '700' }]}>
                    {cfg.label}
                  </Text>
                </TouchableOpacity>
              ))}
            </View>

            <View style={styles.modalActions}>
              <TouchableOpacity style={styles.cancelBtn} onPress={() => setShowModal(false)}>
                <Text style={styles.cancelBtnText}>إلغاء</Text>
              </TouchableOpacity>
              <TouchableOpacity
                style={[styles.submitBtn, submitting && { opacity: 0.6 }]}
                onPress={submit}
                disabled={submitting}
              >
                <Text style={styles.submitBtnText}>{submitting ? 'جارٍ الإرسال...' : ' إرسال الطلب'}</Text>
              </TouchableOpacity>
            </View>
          </View>
        </View>
      </Modal>
    </View>
  );
}

function MaintenanceCard({ item }: { item: MaintenanceItem }) {
  const statusCfg = MAINT_STATUS_CFG[item.status] || { label: item.status, color: Colors.textMuted };
  const priorityCfg = PRIORITY_LABELS[item.priority] || { label: item.priority, color: Colors.textMuted };

  return (
    <Card style={styles.maintCard}>
      <View style={styles.maintHeader}>
        <Text style={styles.maintTitle} numberOfLines={1}>{item.title}</Text>
        <Badge label={statusCfg.label} color={statusCfg.color} />
      </View>
      {item.description ? (
        <Text style={styles.maintDesc} numberOfLines={2}>{item.description}</Text>
      ) : null}
      <View style={styles.maintFooter}>
        <Text style={styles.maintMeta}>
          {CATEGORY_LABELS[item.category] || item.category}
        </Text>
        <View style={[styles.priorityDot, { backgroundColor: priorityCfg.color }]} />
        <Text style={[styles.maintMeta, { color: priorityCfg.color }]}>{priorityCfg.label}</Text>
        {item.reference_number ? (
          <Text style={styles.maintMeta}>· {item.reference_number}</Text>
        ) : null}
      </View>
    </Card>
  );
}

// 
// Profile Tab
// 
function ProfileTab({
  summary, onUpdated,
}: { summary: TenantSummary | null; onUpdated: () => void }) {
  const [phone, setPhone] = useState(summary?.tenant?.phone ?? '');
  const [email, setEmail] = useState(summary?.tenant?.email ?? '');
  const [saving, setSaving] = useState(false);

  useEffect(() => {
    setPhone(summary?.tenant?.phone ?? '');
    setEmail(summary?.tenant?.email ?? '');
  }, [summary?.tenant?.phone, summary?.tenant?.email]);

  const save = async () => {
    setSaving(true);
    try {
      await tenantPortalApi.updateProfile({ phone, email });
      onUpdated();
      Alert.alert('', 'تم تحديث بياناتك بنجاح');
    } catch (e: any) {
      Alert.alert('خطأ', e?.response?.data?.detail || 'فشل تحديث البيانات');
    } finally {
      setSaving(false);
    }
  };

  return (
    <View style={{ paddingHorizontal: Spacing.md }}>
      <Card style={styles.profileCard}>
        <View style={styles.avatar}>
          <Text style={styles.avatarText}>
            {(summary?.tenant?.full_name_ar || summary?.tenant?.full_name || '؟').charAt(0)}
          </Text>
        </View>
        <Text style={styles.profileName}>
          {summary?.tenant?.full_name_ar || summary?.tenant?.full_name}
        </Text>
        {summary?.tenant?.reference_code ? (
          <Text style={styles.profileRef}> {summary.tenant.reference_code}</Text>
        ) : null}
      </Card>

      <SectionHeader title="بيانات الاتصال" />
      <Card>
        <Text style={styles.fieldLabel}>رقم الهاتف</Text>
        <TextInput
          style={styles.input}
          value={phone}
          onChangeText={setPhone}
          placeholder="+974 xxxx xxxx"
          placeholderTextColor={Colors.textMuted}
          textAlign="right"
          keyboardType="phone-pad"
        />
        <Text style={[styles.fieldLabel, { marginTop: Spacing.sm }]}>البريد الإلكتروني</Text>
        <TextInput
          style={styles.input}
          value={email}
          onChangeText={setEmail}
          placeholder="example@email.com"
          placeholderTextColor={Colors.textMuted}
          textAlign="right"
          keyboardType="email-address"
          autoCapitalize="none"
        />
        <Button
          title={saving ? 'جارٍ الحفظ...' : 'حفظ التغييرات'}
          onPress={save}
          loading={saving}
          style={{ marginTop: Spacing.md }}
        />
      </Card>
    </View>
  );
}

// 
// Styles
// 
const styles = StyleSheet.create({
  root: { flex: 1, backgroundColor: Colors.bg },

  tabBar: {
    flexDirection: 'row',
    backgroundColor: Colors.white,
    borderBottomWidth: 1,
    borderBottomColor: Colors.border,
  },
  tabBtn: {
    flex: 1, alignItems: 'center', paddingVertical: Spacing.sm,
    borderBottomWidth: 2, borderBottomColor: 'transparent',
  },
  tabBtnActive: { borderBottomColor: Colors.primary },
  tabIcon: { fontSize: 16 },
  tabLabel: { fontSize: FontSize.xs, color: Colors.textMuted, marginTop: 2, fontWeight: '600' },
  tabLabelActive: { color: Colors.primary },

  banner: {
    backgroundColor: Colors.primary,
    padding: Spacing.lg,
    paddingTop: Spacing.lg,
  },
  bannerTitle: { color: Colors.white, fontSize: FontSize.xl, fontWeight: '700' },
  bannerSub:   { color: Colors.white + 'cc', fontSize: FontSize.sm, marginTop: 4 },
  expiryBadge: {
    marginTop: Spacing.sm,
    backgroundColor: Colors.white + '25',
    alignSelf: 'flex-start',
    paddingHorizontal: Spacing.sm,
    paddingVertical: 4,
    borderRadius: Radius.full,
  },
  expiryText: { color: Colors.white, fontSize: FontSize.sm, fontWeight: '600' },

  kpiGrid: {
    flexDirection: 'row', flexWrap: 'wrap',
    padding: Spacing.sm, gap: Spacing.sm,
  },

  contractCard: { marginHorizontal: Spacing.md, gap: 8 },
  contractRow: {
    flexDirection: 'row', justifyContent: 'space-between', alignItems: 'center',
  },
  contractLabel: { fontSize: FontSize.sm, color: Colors.textMuted },
  contractValue: { fontSize: FontSize.sm, color: Colors.textPrimary, fontWeight: '600' },

  filterRow: {
    flexDirection: 'row', paddingHorizontal: Spacing.md,
    paddingVertical: Spacing.sm, gap: 8,
  },
  filterBtn: {
    paddingHorizontal: 12, paddingVertical: 6, borderRadius: Radius.full,
    backgroundColor: Colors.white, borderWidth: 1, borderColor: Colors.border,
  },
  filterBtnActive: { backgroundColor: Colors.primary, borderColor: Colors.primary },
  filterLabel: { fontSize: FontSize.xs, color: Colors.textSecondary, fontWeight: '500' },
  filterLabelActive: { color: Colors.white },

  paymentCard: { marginHorizontal: Spacing.md, gap: Spacing.sm },
  paymentRow: { flexDirection: 'row', gap: Spacing.sm, alignItems: 'flex-start' },
  statusBar: { width: 4, borderRadius: 2, alignSelf: 'stretch', minHeight: 50 },
  paymentRef: { fontSize: FontSize.md, fontWeight: '700', color: Colors.textPrimary },
  paymentMeta: { fontSize: FontSize.xs, color: Colors.textMuted, marginTop: 3 },
  paymentMetaPaid: { fontSize: FontSize.xs, color: Colors.success, marginTop: 2 },
  paymentAmount: { fontSize: FontSize.lg, fontWeight: '800' },
  payBtn: { marginTop: Spacing.xs },

  newRequestBtn: {
    marginHorizontal: Spacing.md, marginVertical: Spacing.sm,
    backgroundColor: Colors.primary, borderRadius: Radius.md,
    padding: Spacing.sm, alignItems: 'center',
  },
  newRequestText: { color: Colors.white, fontWeight: '700', fontSize: FontSize.md },

  maintCard: { marginHorizontal: Spacing.md, gap: 6 },
  maintHeader: { flexDirection: 'row', justifyContent: 'space-between', alignItems: 'center', gap: Spacing.sm },
  maintTitle: { fontSize: FontSize.md, fontWeight: '700', color: Colors.textPrimary, flex: 1 },
  maintDesc: { fontSize: FontSize.sm, color: Colors.textSecondary },
  maintFooter: { flexDirection: 'row', alignItems: 'center', gap: 6 },
  maintMeta: { fontSize: FontSize.xs, color: Colors.textMuted },
  priorityDot: { width: 6, height: 6, borderRadius: 3 },

  profileCard: { marginHorizontal: Spacing.md, alignItems: 'center', gap: 6, paddingVertical: Spacing.lg },
  avatar: {
    width: 64, height: 64, borderRadius: 32,
    backgroundColor: Colors.primary, alignItems: 'center', justifyContent: 'center',
  },
  avatarText: { color: Colors.white, fontSize: FontSize.xxl, fontWeight: '700' },
  profileName: { fontSize: FontSize.lg, fontWeight: '700', color: Colors.textPrimary },
  profileRef: { fontSize: FontSize.xs, color: Colors.textMuted },

  fieldLabel: { fontSize: FontSize.sm, color: Colors.textSecondary, fontWeight: '600', marginBottom: 6, textAlign: 'right' },
  input: {
    borderWidth: 1, borderColor: Colors.border, borderRadius: Radius.sm,
    paddingHorizontal: Spacing.sm, paddingVertical: 10,
    fontSize: FontSize.sm, color: Colors.textPrimary, backgroundColor: Colors.bg,
  },

  sectionLabel: { fontSize: FontSize.sm, fontWeight: '700', color: Colors.textSecondary, marginTop: Spacing.sm, marginBottom: 4, textAlign: 'right' },
  chipGrid: { flexDirection: 'row', flexWrap: 'wrap', gap: Spacing.xs },
  chip: {
    paddingHorizontal: Spacing.sm, paddingVertical: 6,
    backgroundColor: Colors.bg, borderRadius: Radius.sm,
    borderWidth: 1, borderColor: Colors.border,
  },
  chipActive: { backgroundColor: Colors.primary + '15', borderColor: Colors.primary },
  chipText: { fontSize: FontSize.xs, color: Colors.textSecondary },
  chipTextActive: { color: Colors.primary, fontWeight: '700' },

  modalOverlay: { flex: 1, backgroundColor: '#00000060', justifyContent: 'flex-end' },
  modalContent: {
    backgroundColor: Colors.white, borderTopLeftRadius: Radius.xl,
    borderTopRightRadius: Radius.xl, padding: Spacing.lg, gap: Spacing.xs,
    maxHeight: '88%',
  },
  modalTitle: { fontSize: FontSize.lg, fontWeight: '700', color: Colors.textPrimary, textAlign: 'center', marginBottom: Spacing.xs },
  modalActions: { flexDirection: 'row', gap: Spacing.sm, marginTop: Spacing.sm },
  cancelBtn: {
    flex: 1, padding: 12, borderRadius: Radius.md, backgroundColor: Colors.bg,
    alignItems: 'center', borderWidth: 1, borderColor: Colors.border,
  },
  cancelBtnText: { color: Colors.textSecondary, fontWeight: '600' },
  submitBtn: { flex: 1, padding: 12, borderRadius: Radius.md, backgroundColor: Colors.primary, alignItems: 'center' },
  submitBtnText: { color: Colors.white, fontWeight: '700' },
});

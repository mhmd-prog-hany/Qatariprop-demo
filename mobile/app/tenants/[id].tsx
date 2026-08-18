/**
 * تفاصيل المستأجر
 */
import React, { useEffect, useState } from 'react';
import { View, Text, StyleSheet, ScrollView } from 'react-native';
import { useLocalSearchParams } from 'expo-router';
import { format } from 'date-fns';
import { Colors, Spacing, FontSize, Radius, Shadow } from '../../src/constants/theme';
import { Badge, Card, Row, SectionHeader, Loader } from '../../src/components/ui';
import { tenantsApi } from '../../src/services/api';

export default function TenantDetailScreen() {
  const { id } = useLocalSearchParams<{ id: string }>();
  const [tenant, setTenant] = useState<any>(null);
  const [loading, setLoading] = useState(true);

  useEffect(() => {
    tenantsApi.get(Number(id))
      .then(setTenant)
      .catch(console.error)
      .finally(() => setLoading(false));
  }, [id]);

  if (loading) return <Loader />;
  if (!tenant)
    return (
      <View style={styles.center}>
        <Text style={styles.notFound}>لم يتم العثور على المستأجر</Text>
      </View>
    );

  const fullName =
    [tenant.first_name_ar || tenant.first_name, tenant.last_name_ar || tenant.last_name]
      .filter(Boolean).join(' ') || tenant.company_name || tenant.name || '-';

  const initials = fullName.substring(0, 2).toUpperCase();

  return (
    <ScrollView style={styles.root} showsVerticalScrollIndicator={false}>
      {/* Hero */}
      <View style={styles.hero}>
        <View style={styles.avatar}>
          <Text style={styles.avatarText}>{initials}</Text>
        </View>
        <Text style={styles.name}>{fullName}</Text>
        <Badge
          label={tenant.is_active ? 'نشط' : 'غير نشط'}
          color={tenant.is_active ? Colors.success : Colors.textMuted}
        />
        {tenant.tenant_type === 'company' && (
          <Text style={styles.type}> مؤسسة / شركة</Text>
        )}
      </View>

      {/* Stats */}
      <View style={styles.statsRow}>
        {[
          { label: 'العقود النشطة',  value: tenant.active_contracts_count  ?? '-', icon: '' },
          { label: 'إجمالي الدفعات', value: tenant.total_payments_count    ?? '-', icon: '' },
          { label: 'المتأخر',        value: tenant.overdue_payments_count   ?? '-', icon: '' },
        ].map((s) => (
          <View key={s.label} style={styles.statBox}>
            <Text style={styles.statIcon}>{s.icon}</Text>
            <Text style={styles.statVal}>{s.value}</Text>
            <Text style={styles.statLbl}>{s.label}</Text>
          </View>
        ))}
      </View>

      {/* Personal Info */}
      <SectionHeader title="المعلومات الشخصية" />
      <Card style={styles.card}>
        <InfoRow label="الاسم الأول (ع)"  value={tenant.first_name_ar} />
        <InfoRow label="الاسم الأول (en)" value={tenant.first_name} />
        <InfoRow label="الهوية / الإقامة" value={tenant.national_id} />
        <InfoRow label="الجنسية"           value={tenant.nationality} />
        <InfoRow label="تاريخ الميلاد"     value={
          tenant.date_of_birth ? format(new Date(tenant.date_of_birth), 'dd/MM/yyyy') : '-'
        } />
      </Card>

      {/* Contact */}
      <SectionHeader title="بيانات التواصل" />
      <Card style={styles.card}>
        <InfoRow label="الهاتف"            value={tenant.phone || tenant.mobile} />
        <InfoRow label="البريد الإلكتروني" value={tenant.email} />
        <InfoRow label="واتساب"            value={tenant.whatsapp} />
        <InfoRow label="العنوان"           value={tenant.address} />
      </Card>

      {/* Company (if applicable) */}
      {tenant.tenant_type === 'company' && (
        <>
          <SectionHeader title="بيانات الشركة" />
          <Card style={styles.card}>
            <InfoRow label="اسم الشركة"      value={tenant.company_name} />
            <InfoRow label="السجل التجاري"   value={tenant.commercial_registration} />
            <InfoRow label="المسمى الوظيفي"  value={tenant.contact_person_title} />
            <InfoRow label="جهة الاتصال"     value={tenant.contact_person_name} />
          </Card>
        </>
      )}

      {/* Emergency Contact */}
      {tenant.emergency_contact_name && (
        <>
          <SectionHeader title="جهة الطوارئ" />
          <Card style={styles.card}>
            <InfoRow label="الاسم"    value={tenant.emergency_contact_name} />
            <InfoRow label="الهاتف"   value={tenant.emergency_contact_phone} />
            <InfoRow label="العلاقة"  value={tenant.emergency_contact_relation} />
          </Card>
        </>
      )}

      {/* Notes */}
      {tenant.notes && (
        <>
          <SectionHeader title="ملاحظات" />
          <Card style={styles.card}>
            <Text style={styles.notes}>{tenant.notes}</Text>
          </Card>
        </>
      )}

      <View style={{ height: 40 }} />
    </ScrollView>
  );
}

const InfoRow = ({ label, value }: { label: string; value?: any }) => (
  <Row style={styles.infoRow}>
    <Text style={styles.infoLabel}>{label}</Text>
    <Text style={styles.infoValue}>{value ?? '-'}</Text>
  </Row>
);

const styles = StyleSheet.create({
  root:     { flex: 1, backgroundColor: Colors.bg },
  center:   { flex: 1, alignItems: 'center', justifyContent: 'center' },
  notFound: { fontSize: FontSize.lg, color: Colors.textMuted },

  hero: {
    backgroundColor: Colors.primary,
    alignItems: 'center',
    paddingTop: 40,
    paddingBottom: 32,
    paddingHorizontal: Spacing.lg,
  },
  avatar: {
    width: 80, height: 80, borderRadius: 40,
    backgroundColor: 'rgba(255,255,255,0.2)',
    alignItems: 'center', justifyContent: 'center',
    borderWidth: 3, borderColor: 'rgba(255,255,255,0.4)',
    marginBottom: 12,
  },
  avatarText: { fontSize: FontSize.xxl, fontWeight: '800', color: Colors.white },
  name:       { fontSize: FontSize.xl, fontWeight: '800', color: Colors.white, marginBottom: 8 },
  type:       { color: 'rgba(255,255,255,0.65)', fontSize: FontSize.xs, marginTop: 8 },

  statsRow: {
    flexDirection: 'row',
    backgroundColor: Colors.white,
    paddingVertical: Spacing.md,
    borderBottomWidth: 1,
    borderBottomColor: Colors.divider,
    marginBottom: Spacing.sm,
  },
  statBox:  { flex: 1, alignItems: 'center' },
  statIcon: { fontSize: 20 },
  statVal:  { fontSize: FontSize.xl, fontWeight: '800', color: Colors.primary },
  statLbl:  { fontSize: FontSize.xs, color: Colors.textMuted, marginTop: 2, textAlign: 'center' },

  card: { marginHorizontal: Spacing.md, marginBottom: Spacing.sm },

  infoRow: {
    justifyContent: 'space-between',
    paddingVertical: 8,
    borderBottomWidth: 1,
    borderBottomColor: Colors.divider,
  },
  infoLabel: { fontSize: FontSize.sm, color: Colors.textSecondary, fontWeight: '500' },
  infoValue: { fontSize: FontSize.sm, color: Colors.textPrimary, fontWeight: '600', maxWidth: '55%', textAlign: 'right' },

  notes: { fontSize: FontSize.sm, color: Colors.textPrimary, lineHeight: 22, textAlign: 'right' },
});

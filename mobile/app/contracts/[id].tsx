/**
 * تفاصيل العقد
 */
import React, { useEffect, useState } from 'react';
import { View, Text, StyleSheet, ScrollView } from 'react-native';
import { useLocalSearchParams } from 'expo-router';
import { format, differenceInDays } from 'date-fns';
import { Colors, Spacing, FontSize } from '../../src/constants/theme';
import { Badge, Card, Row, SectionHeader, Loader } from '../../src/components/ui';
import { contractsApi } from '../../src/services/api';

export default function ContractDetailScreen() {
  const { id } = useLocalSearchParams<{ id: string }>();
  const [contract, setContract] = useState<any>(null);
  const [loading, setLoading]   = useState(true);

  useEffect(() => {
    contractsApi.get(Number(id))
      .then(setContract)
      .catch(console.error)
      .finally(() => setLoading(false));
  }, [id]);

  if (loading) return <Loader />;
  if (!contract)
    return (
      <View style={styles.center}>
        <Text style={styles.notFound}>لم يتم العثور على العقد</Text>
      </View>
    );

  const statusColor: Record<string, string> = {
    active:     Colors.success,
    expiring:   Colors.warning,
    expired:    Colors.textMuted,
    terminated: Colors.error,
    draft:      Colors.info,
  };
  const statusLabel: Record<string, string> = {
    active:     'نشط',
    expiring:   'ينتهي قريباً',
    expired:    'منتهي',
    terminated: 'ملغي',
    draft:      'مسودة',
  };

  const endDate  = contract.end_date  ? new Date(contract.end_date)  : null;
  const startDate = contract.start_date ? new Date(contract.start_date) : null;
  const daysLeft  = endDate ? differenceInDays(endDate, new Date()) : null;

  return (
    <ScrollView style={styles.root} showsVerticalScrollIndicator={false}>
      {/* Hero */}
      <View style={styles.hero}>
        <Text style={styles.heroIcon}></Text>
        <Text style={styles.contractNum}>
          {contract.contract_number || `عقد #${contract.id}`}
        </Text>
        <Badge
          label={statusLabel[contract.status] || contract.status}
          color={statusColor[contract.status] || Colors.textMuted}
        />
        {daysLeft != null && daysLeft >= 0 && (
          <View style={styles.daysLeftPill}>
            <Text style={[
              styles.daysLeftText,
              { color: daysLeft < 30 ? Colors.error : daysLeft < 90 ? Colors.warning : Colors.white },
            ]}>
               {daysLeft} يوم متبقٍ
            </Text>
          </View>
        )}
      </View>

      {/* Financial Summary */}
      <View style={styles.statsRow}>
        {[
          {
            label: 'الإيجار الشهري',
            value: contract.monthly_rent != null ? `${contract.monthly_rent.toLocaleString()}` : '-',
            sub: 'ر.ق', icon: '',
          },
          {
            label: 'الإيجار السنوي',
            value: contract.annual_rent != null ? `${contract.annual_rent.toLocaleString()}` : '-',
            sub: 'ر.ق', icon: '',
          },
          {
            label: 'الوديعة',
            value: contract.security_deposit != null ? `${contract.security_deposit.toLocaleString()}` : '-',
            sub: 'ر.ق', icon: '',
          },
        ].map((s) => (
          <View key={s.label} style={styles.statBox}>
            <Text style={styles.statIcon}>{s.icon}</Text>
            <Text style={styles.statVal}>{s.value}</Text>
            <Text style={styles.statSub}>{s.sub}</Text>
            <Text style={styles.statLbl}>{s.label}</Text>
          </View>
        ))}
      </View>

      {/* Parties */}
      <SectionHeader title="أطراف العقد" />
      <Card style={styles.card}>
        <InfoRow label="المستأجر"   value={contract.tenant_name} />
        <InfoRow label="العقار"     value={contract.property_name} />
        <InfoRow label="الوحدة"     value={contract.unit_number} />
      </Card>

      {/* Dates */}
      <SectionHeader title="مدة العقد" />
      <Card style={styles.card}>
        <InfoRow
          label="تاريخ البداية"
          value={startDate ? format(startDate, 'dd/MM/yyyy') : '-'}
        />
        <InfoRow
          label="تاريخ النهاية"
          value={endDate ? format(endDate, 'dd/MM/yyyy') : '-'}
        />
        <InfoRow
          label="مدة العقد"
          value={
            startDate && endDate
              ? `${differenceInDays(endDate, startDate)} يوم`
              : '-'
          }
        />
        <InfoRow label="دورة الدفع" value={contract.payment_frequency} />
      </Card>

      {/* Financial Details */}
      <SectionHeader title="التفاصيل المالية" />
      <Card style={styles.card}>
        <InfoRow label="نوع الإيجار"       value={contract.rent_type} />
        <InfoRow label="الزيادة السنوية"   value={
          contract.rent_escalation_rate != null
            ? `${contract.rent_escalation_rate}%`
            : '-'
        } />
        <InfoRow label="إجمالي المدفوع"    value={
          contract.total_paid != null
            ? `${contract.total_paid.toLocaleString()} ر.ق`
            : '-'
        } />
        <InfoRow label="الرصيد المستحق"   value={
          contract.outstanding_balance != null
            ? `${contract.outstanding_balance.toLocaleString()} ر.ق`
            : '-'
        } />
      </Card>

      {/* Terms */}
      {contract.special_terms && (
        <>
          <SectionHeader title="الشروط الخاصة" />
          <Card style={styles.card}>
            <Text style={styles.terms}>{contract.special_terms}</Text>
          </Card>
        </>
      )}

      {/* Notes */}
      {contract.notes && (
        <>
          <SectionHeader title="ملاحظات" />
          <Card style={styles.card}>
            <Text style={styles.terms}>{contract.notes}</Text>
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
    gap: 8,
  },
  heroIcon:     { fontSize: 44 },
  contractNum:  { fontSize: FontSize.xl, fontWeight: '800', color: Colors.white },
  daysLeftPill: {
    marginTop: 8,
    backgroundColor: 'rgba(255,255,255,0.15)',
    paddingHorizontal: 16,
    paddingVertical: 6,
    borderRadius: 20,
  },
  daysLeftText: { fontSize: FontSize.sm, fontWeight: '700' },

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
  statVal:  { fontSize: FontSize.lg, fontWeight: '800', color: Colors.primary },
  statSub:  { fontSize: 10, color: Colors.textMuted },
  statLbl:  { fontSize: 10, color: Colors.textMuted, marginTop: 2, textAlign: 'center' },

  card: { marginHorizontal: Spacing.md, marginBottom: Spacing.sm },

  infoRow: {
    justifyContent: 'space-between',
    paddingVertical: 8,
    borderBottomWidth: 1,
    borderBottomColor: Colors.divider,
  },
  infoLabel: { fontSize: FontSize.sm, color: Colors.textSecondary, fontWeight: '500' },
  infoValue: {
    fontSize: FontSize.sm, color: Colors.textPrimary,
    fontWeight: '600', maxWidth: '55%', textAlign: 'right',
  },
  terms: {
    fontSize: FontSize.sm, color: Colors.textPrimary,
    lineHeight: 22, textAlign: 'right',
  },
});

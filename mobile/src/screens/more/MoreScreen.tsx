/**
 * المزيد — More/Menu Screen — hub for additional features
 */
import React from 'react';
import { View, Text, StyleSheet, ScrollView, TouchableOpacity } from 'react-native';
import { useRouter } from 'expo-router';
import { Colors, Spacing, FontSize, Radius, Shadow } from '../../constants/theme';
import { Card, SectionHeader } from '../../components/ui';
import { useAuthStore } from '../../services/authStore';

interface MenuItem {
  id: string;
  label: string;
  description: string;
  icon: string;
  route: string;
  color: string;
  roles?: string[];
}

const MENU_ITEMS: MenuItem[] = [
  { id: 'owner',         label: 'بوابة الملاك',      description: 'ملخص المحفظة العقارية',     icon: '', route: '/more/owner-portal',  color: Colors.primary, roles: ['owner', 'admin'] },
  { id: 'tenant',        label: 'بوابة المستأجر',    description: 'عقدي ومدفوعاتي وطلبات الصيانة', icon: '', route: '/more/tenant-portal', color: Colors.primaryLight, roles: ['tenant', 'admin'] },
  { id: 'reports',       label: 'التقارير',          description: 'تقارير الإيرادات والإشغال',  icon: '', route: '/more/reports',       color: Colors.info },
  { id: 'documents',     label: 'المستندات',         description: 'عقود وإيصالات ومرفقات',      icon: '', route: '/more/documents',     color: Colors.gold },
  { id: 'notifications', label: 'الإشعارات',         description: 'تنبيهات النظام والمدفوعات',  icon: '', route: '/more/notifications', color: Colors.warning },
  { id: 'whatsapp',      label: 'واتساب',            description: 'رسائل وتذكيرات تلقائية',     icon: '', route: '/more/whatsapp',      color: '#25D366' },
  { id: 'ai',            label: 'المساعد الذكي',     description: 'استفسارات بالذكاء الاصطناعي', icon: '', route: '/more/ai-assistant',  color: Colors.success },
  { id: 'visitor',       label: 'إدارة الزوار',      description: 'تسجيل وموافقة الزيارات',     icon: '', route: '/more/visitors',      color: Colors.error, roles: ['owner', 'admin'] },
  { id: 'iot',           label: 'إنترنت الأشياء',     description: 'أجهزة وحساسات ذكية',         icon: '', route: '/more/iot',           color: Colors.textSecondary, roles: ['owner', 'admin'] },
  { id: 'bulk',          label: 'العمليات الجماعية', description: 'إجراءات على عناصر متعددة',   icon: '', route: '/more/bulk-ops',      color: Colors.primaryDark ?? Colors.primary, roles: ['owner', 'admin'] },
];

export default function MoreScreen() {
  const router = useRouter();
  const { user, logout } = useAuthStore();

  const visibleItems = MENU_ITEMS.filter(
    item => !item.roles || (user?.role ? item.roles.includes(user.role) : false)
  );

  return (
    <ScrollView style={styles.root} showsVerticalScrollIndicator={false}>
      {/* User Card */}
      <Card style={styles.userCard}>
        <View style={styles.avatar}>
          <Text style={styles.avatarText}>{(`${user?.first_name ?? ''} ${user?.last_name ?? ''}`.trim() || user?.email || '؟').charAt(0)}</Text>
        </View>
        <View style={{ flex: 1 }}>
          <Text style={styles.userName}>{`${user?.first_name ?? ''} ${user?.last_name ?? ''}`.trim() || 'مستخدم'}</Text>
          <Text style={styles.userRole}>{user?.role ?? ''}</Text>
        </View>
      </Card>

      <SectionHeader title="الميزات الإضافية" />
      <View style={styles.grid}>
        {visibleItems.map(item => (
          <TouchableOpacity
            key={item.id}
            style={styles.menuCard}
            onPress={() => router.push(item.route as any)}
            activeOpacity={0.8}
          >
            <View style={[styles.iconBg, { backgroundColor: item.color + '18' }]}>
              <Text style={styles.icon}>{item.icon}</Text>
            </View>
            <Text style={styles.menuLabel}>{item.label}</Text>
            <Text style={styles.menuDesc}>{item.description}</Text>
          </TouchableOpacity>
        ))}
      </View>

      <TouchableOpacity style={styles.logoutBtn} onPress={logout}>
        <Text style={styles.logoutText}>تسجيل الخروج </Text>
      </TouchableOpacity>

      <View style={{ height: Spacing.xl }} />
    </ScrollView>
  );
}

const styles = StyleSheet.create({
  root:        { flex: 1, backgroundColor: Colors.bg },
  userCard:    {
    flexDirection: 'row', alignItems: 'center', gap: Spacing.sm,
    margin: Spacing.md,
  },
  avatar:      {
    width: 52, height: 52, borderRadius: 26,
    backgroundColor: Colors.primary, alignItems: 'center', justifyContent: 'center',
  },
  avatarText:  { color: Colors.white, fontSize: FontSize.xl, fontWeight: '700' },
  userName:    { fontSize: FontSize.md, fontWeight: '700', color: Colors.textPrimary },
  userRole:    { fontSize: FontSize.xs, color: Colors.textMuted, marginTop: 2 },
  grid:        {
    flexDirection: 'row', flexWrap: 'wrap',
    paddingHorizontal: Spacing.md, gap: Spacing.sm,
  },
  menuCard:    {
    width: '47%', backgroundColor: Colors.white, borderRadius: Radius.md,
    padding: Spacing.md, gap: 4, ...Shadow.sm,
  },
  iconBg:      {
    width: 44, height: 44, borderRadius: Radius.md,
    alignItems: 'center', justifyContent: 'center', marginBottom: 4,
  },
  icon:        { fontSize: 22 },
  menuLabel:   { fontSize: FontSize.sm, fontWeight: '700', color: Colors.textPrimary },
  menuDesc:    { fontSize: FontSize.xs, color: Colors.textMuted, lineHeight: 16 },
  logoutBtn:   {
    marginHorizontal: Spacing.md, marginTop: Spacing.lg,
    padding: Spacing.sm, borderRadius: Radius.md,
    borderWidth: 1, borderColor: Colors.error, alignItems: 'center',
  },
  logoutText:  { color: Colors.error, fontWeight: '700' },
});

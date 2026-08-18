/**
 * شاشة الملف الشخصي والإعدادات
 */
import React, { useState } from 'react';
import {
  View, Text, StyleSheet, ScrollView,
  TouchableOpacity, Alert, Switch,
} from 'react-native';
import { useRouter } from 'expo-router';
import { Colors, Spacing, FontSize, Radius, Shadow } from '../../constants/theme';
import { Card, Row, Button } from '../../components/ui';
import { useAuthStore } from '../../services/authStore';
import { BASE_URL } from '../../services/api';

export default function ProfileScreen() {
  const router = useRouter();
  const { user, logout } = useAuthStore();
  const [notifs, setNotifs] = useState(true);

  const handleLogout = () => {
    Alert.alert('تسجيل الخروج', 'هل أنت متأكد؟', [
      { text: 'إلغاء', style: 'cancel' },
      {
        text: 'خروج', style: 'destructive',
        onPress: async () => {
          await logout();
          router.replace('/login');
        },
      },
    ]);
  };

  const roleLabel: Record<string, string> = {
    admin:       'مشرف النظام',
    manager:     'مدير عقارات',
    accountant:  'محاسب',
    maintenance: 'فريق الصيانة',
    viewer:      'مشاهد',
  };

  const initials = () => {
    const n = user?.first_name || user?.username || 'م';
    return n.substring(0, 2).toUpperCase();
  };

  return (
    <ScrollView style={styles.root} showsVerticalScrollIndicator={false}>

      {/* Avatar block */}
      <View style={styles.hero}>
        <View style={styles.avatar}>
          <Text style={styles.avatarText}>{initials()}</Text>
        </View>
        <Text style={styles.userName}>
          {[user?.first_name, user?.last_name].filter(Boolean).join(' ') || user?.username}
        </Text>
        <Text style={styles.role}>
          {roleLabel[user?.role || ''] || user?.role || '-'}
        </Text>
        {user?.email && (
          <Text style={styles.email}>{user.email}</Text>
        )}
      </View>

      {/* Account info */}
      <Text style={styles.sectionTitle}>معلومات الحساب</Text>
      <Card style={styles.card}>
        <InfoRow label="اسم المستخدم" value={user?.username || '-'} icon="" />
        <InfoRow label="البريد الإلكتروني" value={user?.email || '-'} icon="" />
        <InfoRow label="الصلاحية" value={roleLabel[user?.role || ''] || '-'} icon="" />
        <InfoRow label="الحالة" value={user?.is_active ? 'نشط' : 'غير نشط'} icon="" />
        <InfoRow label="اللغة" value={user?.preferred_language === 'ar' ? 'العربية' : 'English'} icon="" last />
      </Card>

      {/* Connection */}
      <Text style={styles.sectionTitle}>الاتصال</Text>
      <Card style={styles.card}>
        <InfoRow label="عنوان الخادم" value={BASE_URL} icon="" last />
      </Card>

      {/* Preferences */}
      <Text style={styles.sectionTitle}>التفضيلات</Text>
      <Card style={styles.card}>
        <Row style={[styles.infoRow, { justifyContent: 'space-between' }]}>
          <Row style={{ gap: Spacing.sm }}>
            <Text style={styles.infoIcon}></Text>
            <Text style={styles.infoLabel}>الإشعارات</Text>
          </Row>
          <Switch
            value={notifs}
            onValueChange={setNotifs}
            trackColor={{ true: Colors.primary }}
            ios_backgroundColor={Colors.border}
          />
        </Row>
      </Card>

      {/* About */}
      <Text style={styles.sectionTitle}>عن التطبيق</Text>
      <Card style={styles.card}>
        <InfoRow label="الإصدار" value="17.0.0" icon="" />
        <InfoRow label="نظام الإدارة" value="QatariProp" icon="" last />
      </Card>

      {/* Logout */}
      <View style={styles.logoutWrap}>
        <Button
          title="  تسجيل الخروج"
          onPress={handleLogout}
          variant="danger"
        />
      </View>

      <View style={{ height: 40 }} />
    </ScrollView>
  );
}

const InfoRow = ({
  label, value, icon, last,
}: { label: string; value: string; icon?: string; last?: boolean }) => (
  <Row style={[styles.infoRow, !last && styles.infoRowBorder]}>
    {icon ? <Text style={styles.infoIcon}>{icon}</Text> : null}
    <Text style={styles.infoLabel}>{label}</Text>
    <Text style={styles.infoValue} numberOfLines={1}>{value}</Text>
  </Row>
);

const styles = StyleSheet.create({
  root: { flex: 1, backgroundColor: Colors.bg },

  hero: {
    backgroundColor: Colors.primary,
    alignItems: 'center',
    paddingTop: 48,
    paddingBottom: 32,
  },
  avatar: {
    width: 80, height: 80, borderRadius: 40,
    backgroundColor: 'rgba(255,255,255,0.2)',
    alignItems: 'center', justifyContent: 'center',
    borderWidth: 3, borderColor: 'rgba(255,255,255,0.4)',
    marginBottom: 12,
  },
  avatarText: { fontSize: FontSize.xxl, fontWeight: '800', color: Colors.white },
  userName:   { fontSize: FontSize.xl, fontWeight: '700', color: Colors.white },
  role:       { fontSize: FontSize.sm, color: 'rgba(255,255,255,0.7)', marginTop: 4 },
  email:      { fontSize: FontSize.xs, color: 'rgba(255,255,255,0.5)', marginTop: 4 },

  sectionTitle: {
    fontSize: FontSize.sm, fontWeight: '700',
    color: Colors.textMuted, textAlign: 'right',
    paddingHorizontal: Spacing.lg,
    marginTop: Spacing.md, marginBottom: Spacing.xs,
  },
  card: { marginHorizontal: Spacing.md },

  infoRow: {
    paddingVertical: 12,
    gap: Spacing.sm,
  },
  infoRowBorder: {
    borderBottomWidth: 1,
    borderBottomColor: Colors.divider,
  },
  infoIcon:  { fontSize: 18, width: 24, textAlign: 'center' },
  infoLabel: { flex: 1, fontSize: FontSize.sm, color: Colors.textSecondary },
  infoValue: {
    fontSize: FontSize.sm, color: Colors.textPrimary,
    fontWeight: '600', maxWidth: '50%', textAlign: 'right',
  },

  logoutWrap: { marginHorizontal: Spacing.md, marginTop: Spacing.lg },
});

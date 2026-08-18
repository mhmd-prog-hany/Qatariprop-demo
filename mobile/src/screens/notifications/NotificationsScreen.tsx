/**
 * الإشعارات — Notifications Screen
 */
import React, { useEffect, useState, useCallback } from 'react';
import {
  View, Text, StyleSheet, FlatList, TouchableOpacity,
  RefreshControl, Alert,
} from 'react-native';
import { Colors, Spacing, FontSize, Radius, Shadow } from '../../constants/theme';
import { Card, Loader, EmptyState } from '../../components/ui';
import api from '../../services/api';

interface Notification {
  id: number;
  title: string;
  message: string;
  type: 'payment' | 'maintenance' | 'contract' | 'system' | 'whatsapp';
  is_read: boolean;
  created_at: string;
  action_url?: string;
}

const TYPE_CONFIG: Record<string, { icon: string; color: string }> = {
  payment:     { icon: '', color: Colors.success },
  maintenance: { icon: '', color: Colors.warning },
  contract:    { icon: '', color: Colors.info },
  system:      { icon: '', color: Colors.textSecondary },
  whatsapp:    { icon: '', color: '#25D366' },
};

export default function NotificationsScreen() {
  const [items, setItems]         = useState<Notification[]>([]);
  const [loading, setLoading]     = useState(true);
  const [refreshing, setRefreshing] = useState(false);
  const [unreadCount, setUnreadCount] = useState(0);

  const load = useCallback(async () => {
    try {
      const res = await api.get('/notifications', { params: { page_size: 50 } });
      const data = res.data?.items ?? res.data ?? [];
      setItems(data);
      setUnreadCount(data.filter((n: Notification) => !n.is_read).length);
    } catch (e) {
      console.error(e);
    } finally {
      setLoading(false);
      setRefreshing(false);
    }
  }, []);

  useEffect(() => { load(); }, [load]);

  const markRead = async (id: number) => {
    try {
      await api.patch(`/notifications/${id}/read`);
      setItems(prev =>
        prev.map(n => n.id === id ? { ...n, is_read: true } : n));
      setUnreadCount(c => Math.max(0, c - 1));
    } catch (e) { /* silent */ }
  };

  const markAllRead = async () => {
    try {
      await api.post('/notifications/mark-all-read');
      setItems(prev => prev.map(n => ({ ...n, is_read: true })));
      setUnreadCount(0);
    } catch (e) {
      Alert.alert('خطأ', 'فشل تحديد الكل كمقروء');
    }
  };

  const deleteNotification = async (id: number) => {
    try {
      await api.delete(`/notifications/${id}`);
      setItems(prev => prev.filter(n => n.id !== id));
    } catch (e) { /* silent */ }
  };

  const timeAgo = (dateStr: string) => {
    const diff = Date.now() - new Date(dateStr).getTime();
    const m = Math.floor(diff / 60_000);
    const h = Math.floor(m / 60);
    const d = Math.floor(h / 24);
    if (d > 0) return `منذ ${d} ${d === 1 ? 'يوم' : 'أيام'}`;
    if (h > 0) return `منذ ${h} ${h === 1 ? 'ساعة' : 'ساعات'}`;
    if (m > 0) return `منذ ${m} دقيقة`;
    return 'الآن';
  };

  if (loading) return <Loader />;

  return (
    <View style={styles.root}>
      {/* Header */}
      <View style={styles.header}>
        <View>
          <Text style={styles.headerTitle}>الإشعارات</Text>
          {unreadCount > 0 && (
            <Text style={styles.unreadCount}>{unreadCount} غير مقروء</Text>
          )}
        </View>
        {unreadCount > 0 && (
          <TouchableOpacity style={styles.markAllBtn} onPress={markAllRead}>
            <Text style={styles.markAllText}>تحديد الكل كمقروء</Text>
          </TouchableOpacity>
        )}
      </View>

      <FlatList
        data={items}
        keyExtractor={n => String(n.id)}
        refreshControl={
          <RefreshControl refreshing={refreshing}
            onRefresh={() => { setRefreshing(true); load(); }}
            colors={[Colors.primary]} tintColor={Colors.primary} />
        }
        ListEmptyComponent={<EmptyState icon="" title="لا توجد إشعارات" />}
        contentContainerStyle={styles.list}
        renderItem={({ item: notif }) => {
          const cfg = TYPE_CONFIG[notif.type] ?? TYPE_CONFIG.system;
          return (
            <TouchableOpacity
              onPress={() => markRead(notif.id)}
              onLongPress={() =>
                Alert.alert('خيارات', '', [
                  { text: 'حذف', style: 'destructive', onPress: () => deleteNotification(notif.id) },
                  { text: 'إلغاء', style: 'cancel' },
                ])}
              activeOpacity={0.8}
            >
              <Card style={[styles.notifCard, !notif.is_read && styles.unreadCard]}>
                {!notif.is_read && <View style={[styles.unreadDot, { backgroundColor: cfg.color }]} />}
                <View style={[styles.notifIconBg, { backgroundColor: cfg.color + '20' }]}>
                  <Text style={styles.notifIcon}>{cfg.icon}</Text>
                </View>
                <View style={styles.notifBody}>
                  <Text style={[styles.notifTitle, !notif.is_read && styles.unreadTitle]}>
                    {notif.title}
                  </Text>
                  <Text style={styles.notifMsg} numberOfLines={2}>{notif.message}</Text>
                  <Text style={styles.notifTime}>{timeAgo(notif.created_at)}</Text>
                </View>
              </Card>
            </TouchableOpacity>
          );
        }}
      />
    </View>
  );
}

const styles = StyleSheet.create({
  root:         { flex: 1, backgroundColor: Colors.bg },
  header:       {
    flexDirection: 'row', justifyContent: 'space-between', alignItems: 'center',
    paddingHorizontal: Spacing.md, paddingVertical: Spacing.sm,
    backgroundColor: Colors.white, borderBottomWidth: 1, borderBottomColor: Colors.border,
  },
  headerTitle:  { fontSize: FontSize.lg, fontWeight: '700', color: Colors.textPrimary },
  unreadCount:  { fontSize: FontSize.xs, color: Colors.primary, marginTop: 2 },
  markAllBtn:   {
    paddingHorizontal: Spacing.sm, paddingVertical: 6,
    backgroundColor: Colors.primary + '15', borderRadius: Radius.sm,
  },
  markAllText:  { fontSize: FontSize.xs, color: Colors.primary, fontWeight: '600' },
  list:         { padding: Spacing.md, gap: Spacing.sm },
  notifCard:    { flexDirection: 'row', alignItems: 'flex-start', gap: Spacing.sm, position: 'relative' },
  unreadCard:   { backgroundColor: Colors.primary + '08' },
  unreadDot:    {
    position: 'absolute', top: 10, left: 10,
    width: 8, height: 8, borderRadius: 4,
  },
  notifIconBg:  {
    width: 44, height: 44, borderRadius: Radius.md,
    alignItems: 'center', justifyContent: 'center',
  },
  notifIcon:    { fontSize: 22 },
  notifBody:    { flex: 1, gap: 4 },
  notifTitle:   { fontSize: FontSize.sm, color: Colors.textSecondary, fontWeight: '500' },
  unreadTitle:  { color: Colors.textPrimary, fontWeight: '700' },
  notifMsg:     { fontSize: FontSize.sm, color: Colors.textSecondary, lineHeight: 20 },
  notifTime:    { fontSize: FontSize.xs, color: Colors.textMuted },
});

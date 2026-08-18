/**
 * Root Layout — يتحكم في التوجيه بناءً على حالة المصادقة
 */
import React, { useEffect, useState } from 'react';
import { Stack, useRouter, useSegments } from 'expo-router';
import { StatusBar } from 'expo-status-bar';
import { I18nManager, View, Text, StyleSheet } from 'react-native';
import { GestureHandlerRootView } from 'react-native-gesture-handler';
import NetInfo from '@react-native-community/netinfo';
import { useAuthStore } from '../src/services/authStore';
import { getAccessToken } from '../src/services/api';
import { Colors, Spacing, FontSize } from '../src/constants/theme';
import { startOfflineSyncListener, stopOfflineSyncListener, isOnline } from '../src/services/offlineSync';

// تفعيل RTL
I18nManager.allowRTL(true);
I18nManager.forceRTL(true);

const STACK_HEADER_OPTIONS = {
  headerShown: true,
  headerStyle: { backgroundColor: Colors.primary },
  headerTintColor: Colors.white,
  headerTitleStyle: { fontWeight: '700' as const },
  headerBackTitle: 'رجوع',
};

export default function RootLayout() {
  const { isAuthenticated, loadMe } = useAuthStore();
  const router   = useRouter();
  const segments = useSegments();
  const [offline, setOffline] = useState(false);
  const [syncBanner, setSyncBanner] = useState<string | null>(null);

  useEffect(() => {
    // تحقق من التوكن المحفوظ عند تشغيل التطبيق
    const init = async () => {
      const token = await getAccessToken();
      if (token) {
        await loadMe();
      }
    };
    init();
  }, []);

  //  Offline sync: connectivity banner + auto-replay queued mutations 
  useEffect(() => {
    isOnline().then(online => setOffline(!online));

    const unsubscribeNet = NetInfo.addEventListener(state => {
      setOffline(!(state.isConnected && state.isInternetReachable));
    });

    startOfflineSyncListener((result) => {
      setSyncBanner(`تمت مزامنة ${result.succeeded} عملية معلّقة بنجاح`);
      setTimeout(() => setSyncBanner(null), 4000);
    });

    return () => {
      unsubscribeNet();
      stopOfflineSyncListener();
    };
  }, []);

  useEffect(() => {
    const inAuth = segments[0] === '(tabs)';
    if (!isAuthenticated && inAuth) {
      router.replace('/login');
    } else if (isAuthenticated && !inAuth && segments[0] !== 'properties' && segments[0] !== 'tenants' && segments[0] !== 'contracts') {
      router.replace('/(tabs)/dashboard');
    }
  }, [isAuthenticated, segments]);

  return (
    <GestureHandlerRootView style={{ flex: 1 }}>
      <StatusBar style="auto" />
      {offline && (
        <View style={styles.offlineBanner}>
          <Text style={styles.bannerText}> لا يوجد اتصال بالإنترنت — سيتم حفظ التغييرات ومزامنتها تلقائيًا عند الاتصال</Text>
        </View>
      )}
      {!offline && syncBanner && (
        <View style={styles.syncBanner}>
          <Text style={styles.bannerText}> {syncBanner}</Text>
        </View>
      )}
      <Stack screenOptions={{ headerShown: false }}>
        <Stack.Screen name="login" options={{ headerShown: false }} />
        <Stack.Screen name="(tabs)" options={{ headerShown: false }} />
        <Stack.Screen
          name="properties/[id]"
          options={{ ...STACK_HEADER_OPTIONS, title: 'تفاصيل العقار' }}
        />
        <Stack.Screen
          name="tenants/[id]"
          options={{ ...STACK_HEADER_OPTIONS, title: 'تفاصيل المستأجر' }}
        />
        <Stack.Screen
          name="contracts/[id]"
          options={{ ...STACK_HEADER_OPTIONS, title: 'تفاصيل العقد' }}
        />

        {/* الميزات الإضافية — Phase 19 */}
        <Stack.Screen
          name="more/owner-portal"
          options={{ ...STACK_HEADER_OPTIONS, title: 'بوابة الملاك' }}
        />
        <Stack.Screen
          name="more/tenant-portal"
          options={{ ...STACK_HEADER_OPTIONS, title: 'بوابة المستأجر' }}
        />
        <Stack.Screen
          name="more/reports"
          options={{ ...STACK_HEADER_OPTIONS, title: 'التقارير' }}
        />
        <Stack.Screen
          name="more/documents"
          options={{ ...STACK_HEADER_OPTIONS, title: 'المستندات' }}
        />
        <Stack.Screen
          name="more/notifications"
          options={{ ...STACK_HEADER_OPTIONS, title: 'الإشعارات' }}
        />
        <Stack.Screen
          name="more/whatsapp"
          options={{ ...STACK_HEADER_OPTIONS, title: 'واتساب' }}
        />
        <Stack.Screen
          name="more/ai-assistant"
          options={{ ...STACK_HEADER_OPTIONS, title: 'المساعد الذكي' }}
        />
        <Stack.Screen
          name="more/visitors"
          options={{ ...STACK_HEADER_OPTIONS, title: 'إدارة الزوار' }}
        />
        <Stack.Screen
          name="more/iot"
          options={{ ...STACK_HEADER_OPTIONS, title: 'إنترنت الأشياء' }}
        />
        <Stack.Screen
          name="more/bulk-ops"
          options={{ ...STACK_HEADER_OPTIONS, title: 'العمليات الجماعية' }}
        />
      </Stack>
    </GestureHandlerRootView>
  );
}

const styles = StyleSheet.create({
  offlineBanner: {
    backgroundColor: Colors.warning ?? '#F39C12', paddingVertical: 6, paddingHorizontal: Spacing.md,
  },
  syncBanner: {
    backgroundColor: Colors.success ?? '#27AE60', paddingVertical: 6, paddingHorizontal: Spacing.md,
  },
  bannerText: {
    color: '#fff', fontSize: FontSize.xs, textAlign: 'center', fontWeight: '600',
  },
});

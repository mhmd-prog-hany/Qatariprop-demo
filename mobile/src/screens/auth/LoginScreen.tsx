/**
 * شاشة تسجيل الدخول
 */
import React, { useState } from 'react';
import {
  View, Text, StyleSheet, Image, ScrollView,
  KeyboardAvoidingView, Platform, TouchableOpacity, Alert,
} from 'react-native';
import { useRouter } from 'expo-router';
import { StatusBar } from 'expo-status-bar';
import { Colors, Spacing, Radius, FontSize } from '../../constants/theme';
import { Input, Button } from '../../components/ui';
import { useAuthStore } from '../../services/authStore';

export default function LoginScreen() {
  const router = useRouter();
  const { login, isLoading, error, clearError } = useAuthStore();
  const [username, setUsername] = useState('');
  const [password, setPassword] = useState('');

  const handleLogin = async () => {
    if (!username.trim() || !password.trim()) {
      Alert.alert('تنبيه', 'أدخل اسم المستخدم وكلمة المرور');
      return;
    }
    await login(username.trim(), password);
    const state = useAuthStore.getState();
    if (state.isAuthenticated) {
      router.replace('/(tabs)/dashboard');
    }
  };

  return (
    <KeyboardAvoidingView
      style={styles.root}
      behavior={Platform.OS === 'ios' ? 'padding' : 'height'}
    >
      <StatusBar style="light" />
      <ScrollView contentContainerStyle={styles.scroll} keyboardShouldPersistTaps="handled">

        {/* Header */}
        <View style={styles.header}>
          <View style={styles.logoCircle}>
            <Text style={styles.logoText}>QP</Text>
          </View>
          <Text style={styles.appName}>QatariProp</Text>
          <Text style={styles.tagline}>نظام إدارة العقارات القطرية</Text>
        </View>

        {/* Form */}
        <View style={styles.form}>
          <Text style={styles.formTitle}>تسجيل الدخول</Text>

          {error ? (
            <View style={styles.errorBanner}>
              <Text style={styles.errorBannerText}>{error}</Text>
              <TouchableOpacity onPress={clearError}>
                <Text style={styles.errorClose}></Text>
              </TouchableOpacity>
            </View>
          ) : null}

          <Input
            label="اسم المستخدم"
            value={username}
            onChangeText={setUsername}
            placeholder="أدخل اسم المستخدم"
          />

          <Input
            label="كلمة المرور"
            value={password}
            onChangeText={setPassword}
            placeholder="أدخل كلمة المرور"
            secureTextEntry
          />

          <Button
            title="دخول"
            onPress={handleLogin}
            loading={isLoading}
            style={styles.loginBtn}
          />
        </View>

        {/* Footer */}
        <View style={styles.footer}>
          <Text style={styles.footerText}>
              نظام متوافق مع لوائح هيئة التنظيم العقاري القطرية
          </Text>
          <Text style={styles.version}>الإصدار 17.0</Text>
        </View>
      </ScrollView>
    </KeyboardAvoidingView>
  );
}

const styles = StyleSheet.create({
  root: { flex: 1, backgroundColor: Colors.primary },
  scroll: { flexGrow: 1, justifyContent: 'space-between' },

  header: {
    alignItems: 'center',
    paddingTop: 80,
    paddingBottom: 40,
  },
  logoCircle: {
    width: 90,
    height: 90,
    borderRadius: 45,
    backgroundColor: 'rgba(255,255,255,0.15)',
    alignItems: 'center',
    justifyContent: 'center',
    borderWidth: 2,
    borderColor: 'rgba(255,255,255,0.3)',
    marginBottom: 16,
  },
  logoText: {
    fontSize: 32,
    fontWeight: '800',
    color: Colors.white,
    letterSpacing: 2,
  },
  appName: {
    fontSize: FontSize.h1,
    fontWeight: '800',
    color: Colors.white,
    letterSpacing: 1,
  },
  tagline: {
    fontSize: FontSize.sm,
    color: 'rgba(255,255,255,0.7)',
    marginTop: 6,
  },

  form: {
    backgroundColor: Colors.white,
    borderRadius: 24,
    marginHorizontal: Spacing.md,
    padding: Spacing.lg,
    ...{
      shadowColor: '#000',
      shadowOffset: { width: 0, height: 8 },
      shadowOpacity: 0.15,
      shadowRadius: 16,
      elevation: 8,
    },
  },
  formTitle: {
    fontSize: FontSize.xl,
    fontWeight: '700',
    color: Colors.textPrimary,
    textAlign: 'center',
    marginBottom: Spacing.lg,
  },
  loginBtn: { marginTop: Spacing.sm },

  errorBanner: {
    backgroundColor: Colors.overdueBg || '#FDEDEC',
    borderRadius: Radius.md,
    padding: Spacing.md,
    flexDirection: 'row',
    justifyContent: 'space-between',
    alignItems: 'center',
    marginBottom: Spacing.md,
  },
  errorBannerText: { color: Colors.error, flex: 1, textAlign: 'right', fontSize: FontSize.sm },
  errorClose:      { color: Colors.error, fontWeight: '700', marginLeft: 8 },

  footer: { alignItems: 'center', padding: Spacing.lg },
  footerText: { color: 'rgba(255,255,255,0.7)', fontSize: FontSize.xs, textAlign: 'center' },
  version:    { color: 'rgba(255,255,255,0.4)', fontSize: FontSize.xs, marginTop: 4 },
});

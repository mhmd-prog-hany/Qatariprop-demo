/**
 * مكونات واجهة المستخدم المشتركة
 */
import React from 'react';
import {
  View, Text, TouchableOpacity, ActivityIndicator,
  StyleSheet, TextInput, ViewStyle, TextStyle, StyleProp,
} from 'react-native';
import { Colors, Spacing, Radius, FontSize, Shadow } from '../constants/theme';

//  Card 
export const Card = ({
  children, style,
}: { children: React.ReactNode; style?: StyleProp<ViewStyle> }) => (
  <View style={[styles.card, style]}>{children}</View>
);

//  KPI Card 
export const KpiCard = ({
  label, value, sub, color, icon,
}: {
  label: string; value: string | number;
  sub?: string; color?: string; icon?: string;
}) => (
  <View style={[styles.kpiCard, { borderLeftColor: color || Colors.primary }]}>
    {icon ? <Text style={styles.kpiIcon}>{icon}</Text> : null}
    <Text style={[styles.kpiValue, { color: color || Colors.primary }]}>
      {value}
    </Text>
    <Text style={styles.kpiLabel}>{label}</Text>
    {sub ? <Text style={styles.kpiSub}>{sub}</Text> : null}
  </View>
);

//  Button 
export const Button = ({
  title, onPress, loading, variant = 'primary', disabled, style,
}: {
  title: string;
  onPress: () => void;
  loading?: boolean;
  variant?: 'primary' | 'outline' | 'danger' | 'ghost';
  disabled?: boolean;
  style?: StyleProp<ViewStyle>;
}) => {
  const bg = {
    primary: Colors.primary,
    outline: 'transparent',
    danger:  Colors.error,
    ghost:   'transparent',
  }[variant];

  const textColor = variant === 'primary' || variant === 'danger'
    ? Colors.white : Colors.primary;

  return (
    <TouchableOpacity
      style={[
        styles.btn,
        { backgroundColor: bg },
        variant === 'outline' && styles.btnOutline,
        (disabled || loading) && styles.btnDisabled,
        style,
      ]}
      onPress={onPress}
      disabled={disabled || loading}
      activeOpacity={0.8}
    >
      {loading
        ? <ActivityIndicator color={textColor} size="small" />
        : <Text style={[styles.btnText, { color: textColor }]}>{title}</Text>}
    </TouchableOpacity>
  );
};

//  Input 
export const Input = ({
  label, value, onChangeText, placeholder,
  secureTextEntry, error, style,
}: {
  label?: string;
  value: string;
  onChangeText: (t: string) => void;
  placeholder?: string;
  secureTextEntry?: boolean;
  error?: string;
  style?: StyleProp<ViewStyle>;
}) => (
  <View style={[styles.inputWrapper, style]}>
    {label ? <Text style={styles.inputLabel}>{label}</Text> : null}
    <TextInput
      style={[styles.input, error ? styles.inputError : null]}
      value={value}
      onChangeText={onChangeText}
      placeholder={placeholder}
      placeholderTextColor={Colors.textMuted}
      secureTextEntry={secureTextEntry}
      textAlign="right"
    />
    {error ? <Text style={styles.errorText}>{error}</Text> : null}
  </View>
);

//  Badge 
export const Badge = ({ label, color }: { label: string; color: string }) => {
  const bg = color + '20';
  return (
    <View style={[styles.badge, { backgroundColor: bg }]}>
      <Text style={[styles.badgeText, { color }]}>{label}</Text>
    </View>
  );
};

//  Section Header 
export const SectionHeader = ({
  title, action, onAction,
}: { title: string; action?: string; onAction?: () => void }) => (
  <View style={styles.sectionHeader}>
    <Text style={styles.sectionTitle}>{title}</Text>
    {action
      ? <TouchableOpacity onPress={onAction}>
          <Text style={styles.sectionAction}>{action}</Text>
        </TouchableOpacity>
      : null}
  </View>
);

//  Empty State 
export const EmptyState = ({
  icon, title, subtitle,
}: { icon: string; title: string; subtitle?: string }) => (
  <View style={styles.empty}>
    <Text style={styles.emptyIcon}>{icon}</Text>
    <Text style={styles.emptyTitle}>{title}</Text>
    {subtitle ? <Text style={styles.emptySub}>{subtitle}</Text> : null}
  </View>
);

//  Loader 
export const Loader = ({ color }: { color?: string }) => (
  <View style={styles.loaderWrap}>
    <ActivityIndicator size="large" color={color || Colors.primary} />
  </View>
);

//  Separator 
export const Separator = () => <View style={styles.separator} />;

//  Row 
export const Row = ({
  children, style,
}: { children: React.ReactNode; style?: StyleProp<ViewStyle> }) => (
  <View style={[styles.row, style]}>{children}</View>
);

//  Styles 
const styles = StyleSheet.create({
  card: {
    backgroundColor: Colors.bgCard,
    borderRadius: Radius.md,
    padding: Spacing.md,
    marginBottom: Spacing.sm,
    ...Shadow.sm,
  },
  kpiCard: {
    flex: 1,
    backgroundColor: Colors.bgCard,
    borderRadius: Radius.md,
    padding: Spacing.md,
    borderLeftWidth: 4,
    ...Shadow.sm,
    minWidth: 130,
    margin: Spacing.xs,
  },
  kpiIcon:  { fontSize: 20, marginBottom: 4 },
  kpiValue: { fontSize: FontSize.xxl, fontWeight: '700' },
  kpiLabel: { fontSize: FontSize.xs, color: Colors.textSecondary, marginTop: 2 },
  kpiSub:   { fontSize: FontSize.xs, color: Colors.textMuted, marginTop: 2 },

  btn: {
    height: 50,
    borderRadius: Radius.md,
    alignItems: 'center',
    justifyContent: 'center',
    paddingHorizontal: Spacing.lg,
  },
  btnOutline: {
    borderWidth: 1.5,
    borderColor: Colors.primary,
  },
  btnDisabled: { opacity: 0.5 },
  btnText:     { fontSize: FontSize.md, fontWeight: '600' },

  inputWrapper: { marginBottom: Spacing.md },
  inputLabel: {
    fontSize: FontSize.sm,
    color: Colors.textSecondary,
    marginBottom: Spacing.xs,
    fontWeight: '500',
    textAlign: 'right',
  },
  input: {
    height: 50,
    borderWidth: 1.5,
    borderColor: Colors.border,
    borderRadius: Radius.md,
    paddingHorizontal: Spacing.md,
    fontSize: FontSize.md,
    color: Colors.textPrimary,
    backgroundColor: Colors.white,
  },
  inputError: { borderColor: Colors.error },
  errorText: { fontSize: FontSize.xs, color: Colors.error, marginTop: 4 },

  badge: {
    paddingHorizontal: 8,
    paddingVertical: 3,
    borderRadius: Radius.full,
    alignSelf: 'flex-start',
  },
  badgeText: { fontSize: FontSize.xs, fontWeight: '600' },

  sectionHeader: {
    flexDirection: 'row',
    justifyContent: 'space-between',
    alignItems: 'center',
    marginBottom: Spacing.sm,
    paddingHorizontal: Spacing.md,
  },
  sectionTitle:  { fontSize: FontSize.lg, fontWeight: '700', color: Colors.textPrimary },
  sectionAction: { fontSize: FontSize.sm, color: Colors.primary, fontWeight: '600' },

  empty: {
    alignItems: 'center',
    paddingVertical: Spacing.xxl,
    paddingHorizontal: Spacing.xl,
  },
  emptyIcon:  { fontSize: 48, marginBottom: Spacing.md },
  emptyTitle: { fontSize: FontSize.lg, fontWeight: '700', color: Colors.textPrimary, textAlign: 'center' },
  emptySub:   { fontSize: FontSize.sm, color: Colors.textSecondary, textAlign: 'center', marginTop: Spacing.xs },

  loaderWrap: { flex: 1, alignItems: 'center', justifyContent: 'center', padding: Spacing.xl },

  separator: { height: 1, backgroundColor: Colors.divider, marginVertical: Spacing.sm },

  row: { flexDirection: 'row', alignItems: 'center' },
});

/**
 * QatariProp Design System
 * ألوان وخطوط وأبعاد التطبيق
 */

export const Colors = {
  // Brand
  primary:      '#1B4F72',   // أزرق قطري عميق
  primaryLight: '#2980B9',
  primaryDark:  '#154360',
  accent:       '#C0392B',   // أحمر قطري
  accentLight:  '#E74C3C',
  gold:         '#D4AC0D',   // ذهبي

  // Semantic
  success:  '#27AE60',
  warning:  '#E67E22',
  error:    '#E74C3C',
  errorBg:  '#FDEDEC',
  info:     '#2980B9',

  // Neutrals
  white:    '#FFFFFF',
  bg:       '#F5F7FA',
  bgCard:   '#FFFFFF',
  border:   '#E8ECF0',
  divider:  '#ECF0F1',

  // Text
  textPrimary:   '#1A2C42',
  textSecondary: '#5D6D7E',
  textMuted:     '#95A5A6',
  textInverse:   '#FFFFFF',

  // Status chips
  statusVacant:      '#27AE60',
  statusOccupied:    '#2980B9',
  statusMaintenance: '#E67E22',
  statusInactive:    '#95A5A6',

  // Payment status
  paidBg:     '#EAFAF1',
  paidText:   '#1E8449',
  pendingBg:  '#FEF9E7',
  pendingText:'#B7950B',
  overdueBg:  '#FDEDEC',
  overdueText:'#922B21',
};

export const Spacing = {
  xs:  4,
  sm:  8,
  md:  16,
  lg:  24,
  xl:  32,
  xxl: 48,
};

export const Radius = {
  xs:   4,
  sm:   6,
  md:   12,
  lg:   16,
  xl:   24,
  full: 9999,
};

export const FontSize = {
  xs:  11,
  sm:  13,
  md:  15,
  lg:  17,
  xl:  20,
  xxl: 24,
  h1:  30,
};

export const Shadow = {
  sm: {
    shadowColor: '#000',
    shadowOffset: { width: 0, height: 1 },
    shadowOpacity: 0.06,
    shadowRadius: 4,
    elevation: 2,
  },
  md: {
    shadowColor: '#000',
    shadowOffset: { width: 0, height: 3 },
    shadowOpacity: 0.10,
    shadowRadius: 8,
    elevation: 4,
  },
  lg: {
    shadowColor: '#000',
    shadowOffset: { width: 0, height: 6 },
    shadowOpacity: 0.15,
    shadowRadius: 16,
    elevation: 8,
  },
};

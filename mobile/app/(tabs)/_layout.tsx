/**
 * Bottom Tabs Layout
 */
import React from 'react';
import { Tabs } from 'expo-router';
import { Colors, FontSize } from '../../src/constants/theme';

export default function TabsLayout() {
  return (
    <Tabs
      screenOptions={{
        tabBarActiveTintColor:   Colors.primary,
        tabBarInactiveTintColor: Colors.textMuted,
        tabBarStyle: {
          backgroundColor: Colors.white,
          borderTopColor: Colors.border,
          borderTopWidth: 1,
          paddingBottom: 6,
          paddingTop: 6,
          height: 62,
        },
        tabBarLabelStyle: {
          fontSize: 10,
          fontWeight: '600',
          marginTop: 2,
        },
        headerStyle: { backgroundColor: Colors.primary },
        headerTintColor: Colors.white,
        headerTitleStyle: { fontWeight: '700', fontSize: FontSize.lg },
        headerTitleAlign: 'center',
      }}
    >
      <Tabs.Screen
        name="dashboard"
        options={{
          title: 'الرئيسية',
          headerTitle: 'QatariProp',
          tabBarIcon: ({ color, size }) => (
            <TabIcon emoji="" color={color} />
          ),
        }}
      />
      <Tabs.Screen
        name="properties"
        options={{
          title: 'العقارات',
          headerTitle: 'العقارات',
          tabBarIcon: ({ color }) => <TabIcon emoji="" color={color} />,
        }}
      />
      <Tabs.Screen
        name="tenants"
        options={{
          title: 'المستأجرون',
          headerTitle: 'المستأجرون',
          tabBarIcon: ({ color }) => <TabIcon emoji="" color={color} />,
        }}
      />
      <Tabs.Screen
        name="contracts"
        options={{
          title: 'العقود',
          headerTitle: 'العقود',
          tabBarIcon: ({ color }) => <TabIcon emoji="" color={color} />,
        }}
      />
      <Tabs.Screen
        name="payments"
        options={{
          title: 'المدفوعات',
          headerTitle: 'المدفوعات',
          tabBarIcon: ({ color }) => <TabIcon emoji="" color={color} />,
        }}
      />
      <Tabs.Screen
        name="maintenance"
        options={{
          title: 'الصيانة',
          headerTitle: 'الصيانة',
          tabBarIcon: ({ color }) => <TabIcon emoji="" color={color} />,
        }}
      />
      <Tabs.Screen
        name="more"
        options={{
          title: 'المزيد',
          headerTitle: 'المزيد',
          tabBarIcon: ({ color }) => <TabIcon emoji="" color={color} />,
        }}
      />
      <Tabs.Screen
        name="profile"
        options={{
          title: 'حسابي',
          headerTitle: 'الملف الشخصي',
          tabBarIcon: ({ color }) => <TabIcon emoji="" color={color} />,
        }}
      />
    </Tabs>
  );
}

function TabIcon({ emoji, color }: { emoji: string; color: string }) {
  const { Text } = require('react-native');
  return (
    <Text style={{ fontSize: 20, opacity: color === Colors.primary ? 1 : 0.5 }}>
      {emoji}
    </Text>
  );
}

import { Tabs } from 'expo-router';
import { Platform, StyleSheet, Text, View } from 'react-native';
import { colors } from '@/lib/theme';
import Svg, { Path, Rect, Circle } from 'react-native-svg';

// Inline SVG icons matching the Finch sidebar
function IconDashboard({ color }: { color: string }) {
  return (
    <Svg width={17} height={17} viewBox="0 0 16 16" fill="none">
      <Rect x="1" y="1" width="6" height="6" rx="1.5" stroke={color} strokeWidth="1.5" />
      <Rect x="9" y="1" width="6" height="6" rx="1.5" stroke={color} strokeWidth="1.5" />
      <Rect x="1" y="9" width="6" height="6" rx="1.5" stroke={color} strokeWidth="1.5" />
      <Rect x="9" y="9" width="6" height="6" rx="1.5" stroke={color} strokeWidth="1.5" />
    </Svg>
  );
}

function IconTransactions({ color }: { color: string }) {
  return (
    <Svg width={17} height={17} viewBox="0 0 16 16" fill="none">
      <Path d="M2 5h12M2 8h8M2 11h5" stroke={color} strokeWidth="1.6" strokeLinecap="round" />
    </Svg>
  );
}

function IconAgents({ color }: { color: string }) {
  return (
    <Svg width={17} height={17} viewBox="0 0 16 16" fill="none">
      <Rect x="2" y="5" width="12" height="8" rx="2" stroke={color} strokeWidth="1.5" />
      <Path d="M5 5V4a1 1 0 011-1h4a1 1 0 011 1v1" stroke={color} strokeWidth="1.5" />
      <Circle cx="6" cy="9.5" r=".8" fill={color} />
      <Circle cx="10" cy="9.5" r=".8" fill={color} />
      <Path d="M7 9.5h2" stroke={color} strokeWidth="1.5" strokeLinecap="round" />
    </Svg>
  );
}

function IconChat({ color }: { color: string }) {
  return (
    <Svg width={17} height={17} viewBox="0 0 16 16" fill="none">
      <Path d="M2 3h12v8H9l-3 2v-2H2V3z" stroke={color} strokeWidth="1.5" strokeLinejoin="round" />
    </Svg>
  );
}

function IconSettings({ color }: { color: string }) {
  return (
    <Svg width={17} height={17} viewBox="0 0 16 16" fill="none">
      <Circle cx="8" cy="5" r="2.5" stroke={color} strokeWidth="1.5" />
      <Path d="M3 14c0-2.8 2.2-5 5-5s5 2.2 5 5" stroke={color} strokeWidth="1.5" strokeLinecap="round" />
    </Svg>
  );
}

function TabLabel({ label, focused }: { label: string; focused: boolean }) {
  return (
    <Text style={[styles.label, focused && styles.labelActive]}>
      {label}
    </Text>
  );
}

const ICONS = {
  Dashboard: IconDashboard,
  Chat: IconChat,
  Agents: IconAgents,
  Transactions: IconTransactions,
  Settings: IconSettings,
};

function TabIcon({ name, focused }: { name: keyof typeof ICONS; focused: boolean }) {
  const Icon = ICONS[name];
  return <Icon color={focused ? colors.accent : colors.ink3} />;
}

export default function TabLayout() {
  return (
    <Tabs
      screenOptions={{
        headerShown: false,
        tabBarStyle: {
          backgroundColor: colors.paper,
          borderTopColor: colors.paper3,
          borderTopWidth: 1,
          height: Platform.OS === 'ios' ? 84 : 62,
          paddingBottom: Platform.OS === 'ios' ? 26 : 8,
          paddingTop: 8,
        },
        tabBarActiveTintColor: colors.accent,
        tabBarInactiveTintColor: colors.ink3,
        tabBarLabelStyle: { fontSize: 10, fontWeight: '500', marginTop: 3 },
      }}
    >
      <Tabs.Screen
        name="index"
        options={{
          title: 'Dashboard',
          tabBarIcon: ({ focused }) => <TabIcon name="Dashboard" focused={focused} />,
        }}
      />
      <Tabs.Screen
        name="chat"
        options={{
          title: 'Chat',
          tabBarIcon: ({ focused }) => <TabIcon name="Chat" focused={focused} />,
        }}
      />
      <Tabs.Screen
        name="agents"
        options={{
          title: 'Agents',
          tabBarIcon: ({ focused }) => <TabIcon name="Agents" focused={focused} />,
        }}
      />
      <Tabs.Screen
        name="transactions"
        options={{
          title: 'Transactions',
          tabBarIcon: ({ focused }) => <TabIcon name="Transactions" focused={focused} />,
        }}
      />
      <Tabs.Screen
        name="settings"
        options={{
          title: 'Settings',
          tabBarIcon: ({ focused }) => <TabIcon name="Settings" focused={focused} />,
        }}
      />
    </Tabs>
  );
}

const styles = StyleSheet.create({
  label: { fontSize: 10, fontWeight: '500', color: colors.ink3 },
  labelActive: { color: colors.accent },
});

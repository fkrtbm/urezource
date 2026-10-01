import { Tabs } from "expo-router";
import { View, StyleSheet, Pressable, Platform, useWindowDimensions } from "react-native";
import { BlurView } from "expo-blur";
import { Ionicons } from "@expo/vector-icons";
import { useSafeAreaInsets } from "react-native-safe-area-context";
import * as Haptics from "expo-haptics";

import { theme } from "@/src/theme";

const ICONS: Record<string, { active: keyof typeof Ionicons.glyphMap; inactive: keyof typeof Ionicons.glyphMap }> = {
  explore:  { active: "compass",     inactive: "compass-outline" },
  guides:   { active: "book",        inactive: "book-outline" },
  bookings: { active: "calendar",    inactive: "calendar-outline" },
  messages: { active: "chatbubbles", inactive: "chatbubbles-outline" },
  profile:  { active: "person-circle", inactive: "person-circle-outline" },
};

function FloatingTabBar({ state, descriptors, navigation }: any) {
  const insets = useSafeAreaInsets();
  const bottom = Math.max(insets.bottom, 12);
  return (
    <View pointerEvents="box-none" style={[styles.wrap, { bottom }]}>
      <View style={styles.pillShadow}>
        <BlurView intensity={70} tint="dark" style={styles.pill}>
          {state.routes.map((route: any, index: number) => {
            const isFocused = state.index === index;
            const { options } = descriptors[route.key];
            const onPress = () => {
              const event = navigation.emit({ type: "tabPress", target: route.key, canPreventDefault: true });
              if (!isFocused && !event.defaultPrevented) {
                if (Platform.OS !== "web") Haptics.selectionAsync().catch(() => {});
                navigation.navigate(route.name);
              }
            };
            const iconSet = ICONS[route.name] || ICONS.explore;
            const iconName = isFocused ? iconSet.active : iconSet.inactive;
            return (
              <Pressable
                key={route.key}
                testID={`tab-${route.name}`}
                onPress={onPress}
                accessibilityRole="button"
                accessibilityState={isFocused ? { selected: true } : {}}
                accessibilityLabel={options.tabBarAccessibilityLabel}
                style={styles.tab}
              >
                <View style={[styles.tabInner, isFocused && styles.tabInnerActive]}>
                  <Ionicons name={iconName} size={22} color={isFocused ? theme.colors.brandPrimary : theme.colors.onSurfaceSecondary} />
                </View>
              </Pressable>
            );
          })}
        </BlurView>
      </View>
    </View>
  );
}

export default function TabsLayout() {
  return (
    <Tabs
      tabBar={(props) => <FloatingTabBar {...props} />}
      screenOptions={{ headerShown: false, sceneStyle: { backgroundColor: theme.colors.surface } }}
    >
      <Tabs.Screen name="explore"  options={{ title: "Explore" }} />
      <Tabs.Screen name="guides"   options={{ title: "Guides" }} />
      <Tabs.Screen name="bookings" options={{ title: "Bookings" }} />
      <Tabs.Screen name="messages" options={{ title: "Inbox" }} />
      <Tabs.Screen name="profile"  options={{ title: "Profile" }} />
    </Tabs>
  );
}

const styles = StyleSheet.create({
  wrap: { position: "absolute", left: 0, right: 0, alignItems: "center" },
  pillShadow: {
    // Subtle floating shadow
    shadowColor: "#000", shadowOffset: { width: 0, height: 8 },
    shadowOpacity: 0.5, shadowRadius: 16, elevation: 12,
    borderRadius: theme.radius.pill,
  },
  pill: {
    flexDirection: "row",
    alignItems: "center",
    paddingHorizontal: 8,
    paddingVertical: 8,
    borderRadius: theme.radius.pill,
    borderWidth: 1,
    borderColor: theme.colors.glassBorder,
    backgroundColor: Platform.OS === "web" ? theme.colors.glassLight : "rgba(20,20,20,0.55)",
    overflow: "hidden",
  },
  tab: { paddingHorizontal: 4 },
  tabInner: {
    width: 48, height: 48, borderRadius: 24,
    alignItems: "center", justifyContent: "center",
  },
  tabInnerActive: {
    backgroundColor: theme.colors.brandTertiary,
  },
});

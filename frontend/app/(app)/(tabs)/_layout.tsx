import { Tabs, useRouter } from "expo-router";
import { View, Pressable, Platform } from "react-native";
import { BlurView } from "expo-blur";
import Ionicons, { type IoniconsIconName } from "@react-native-vector-icons/ionicons";
import { useSafeAreaInsets } from "react-native-safe-area-context";
import * as Haptics from "expo-haptics";

import { theme, themed } from "@/src/theme";

const ICONS: Record<string, { active: IoniconsIconName; inactive: IoniconsIconName }> = {
  explore:  { active: "compass",       inactive: "compass-outline" },
  guides:   { active: "book",          inactive: "book-outline" },
  bookings: { active: "calendar",      inactive: "calendar-outline" },
  messages: { active: "chatbubbles",   inactive: "chatbubbles-outline" },
  profile:  { active: "person-circle", inactive: "person-circle-outline" },
};

function FloatingTabBar({ state, descriptors, navigation }: any) {
  const insets = useSafeAreaInsets();
  const router = useRouter();
  const bottom = Math.max(insets.bottom, 12);

  return (
    <View pointerEvents="box-none" style={[styles.wrap, { bottom }]}>
      <View style={styles.pillShadow}>
        <BlurView intensity={70} tint={theme.mode} style={styles.pill}>
          {state.routes.map((route: any, index: number) => {
            const isFocused = state.index === index;
            const descriptor = descriptors?.[route.key];
            const options = descriptor?.options ?? {};

            // Prefer the prop, fall back to the per-route navigation object
            const nav = navigation ?? descriptor?.navigation;

            const onPress = () => {
              const event = nav?.emit?.({
                type: "tabPress",
                target: route.key,
                canPreventDefault: true,
              });

              if (!isFocused && !event?.defaultPrevented) {
                if (Platform.OS !== "web") Haptics.selectionAsync().catch(() => {});
                if (nav?.navigate) {
                  nav.navigate(route.name, route.params);
                } else {
                  router.navigate(`/${route.name}` as any);
                }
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
                  <Ionicons
                    name={iconName}
                    size={22}
                    color={isFocused ? theme.colors.brandPrimary : theme.colors.onSurfaceSecondary}
                  />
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

const styles = themed(() => ({
  wrap: { position: "absolute", left: 0, right: 0, alignItems: "center" },
  pillShadow: {
    boxShadow: "0 8px 16px rgba(0,0,0,0.5)",
    elevation: 12,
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
    backgroundColor:
      Platform.OS === "web"
        ? theme.colors.glassLight
        : theme.mode === "dark"
        ? "rgba(20,20,20,0.55)"
        : "rgba(255,255,255,0.6)",
    overflow: "hidden",
  },
  tab: { paddingHorizontal: 4 },
  tabInner: {
    width: 48,
    height: 48,
    borderRadius: 24,
    alignItems: "center",
    justifyContent: "center",
  },
  tabInnerActive: {
    backgroundColor: theme.colors.brandTertiary,
  },
}));
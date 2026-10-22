import { View, Text, FlatList, Pressable, ActivityIndicator, RefreshControl } from "react-native";
import { SafeAreaView } from "react-native-safe-area-context";
import { useFocusEffect, useRouter } from "expo-router";
import { useCallback, useState } from "react";
import Ionicons, { type IoniconsIconName } from "@react-native-vector-icons/ionicons";
import dayjs from "dayjs";
import relativeTime from "dayjs/plugin/relativeTime";

import { theme, themed } from "@/src/theme";
import { api } from "@/src/api";

dayjs.extend(relativeTime);

const ICONS: Record<string, IoniconsIconName> = {
  booking: "calendar",
  message: "chatbubble",
  marketing: "megaphone",
  guide: "people",
};

export default function Notifications() {
  const router = useRouter();
  const [items, setItems] = useState<any[]>([]);
  const [loading, setLoading] = useState(true);
  const [refreshing, setRefreshing] = useState(false);

  const load = useCallback(async () => {
    try {
      const d = await api("/notifications");
      setItems(d);
    } finally { setLoading(false); setRefreshing(false); }
  }, []);

  useFocusEffect(useCallback(() => {
    load();
    // Mark all as read after 500ms of viewing
    const t = setTimeout(() => api("/notifications/read-all", { method: "POST" }).catch(() => {}), 500);
    return () => clearTimeout(t);
  }, [load]));

  const openNotif = async (n: any) => {
    try { await api(`/notifications/${n.id}/read`, { method: "POST" }); } catch {}
    if (n.link) router.push(n.link as any);
  };

  return (
    <SafeAreaView style={styles.safe} edges={["top"]} testID="notifications-screen">
      <View style={styles.header}>
        <Pressable onPress={() => router.back()} testID="notif-back"><Ionicons name="chevron-back" size={24} color={theme.colors.onSurface} /></Pressable>
        <Text style={styles.title}>Notifications</Text>
        <View style={{ width: 24 }} />
      </View>
      {loading ? <ActivityIndicator color={theme.colors.brandPrimary} style={{ marginTop: theme.spacing.xxl }} /> :
        <FlatList
          data={items}
          keyExtractor={(x) => x.id}
          refreshControl={<RefreshControl refreshing={refreshing} onRefresh={() => { setRefreshing(true); load(); }} tintColor={theme.colors.brandPrimary} />}
          contentContainerStyle={{ padding: theme.spacing.lg, gap: theme.spacing.sm, paddingBottom: theme.spacing.xxxl }}
          ListEmptyComponent={
            <View style={styles.empty} testID="notif-empty">
              <Ionicons name="notifications-off-outline" size={60} color={theme.colors.brandPrimary} />
              <Text style={styles.emptyTitle}>All caught up</Text>
              <Text style={styles.emptySub}>New bookings and messages will show up here.</Text>
            </View>
          }
          renderItem={({ item }) => (
            <Pressable testID={`notif-${item.id}`} onPress={() => openNotif(item)} style={[styles.row, !item.read && styles.rowUnread]}>
              <View style={[styles.icon, { backgroundColor: item.kind === "booking" ? theme.colors.warningSoft : theme.colors.brandTertiary }]}>
                <Ionicons name={ICONS[item.kind] || "notifications"} size={18} color={item.kind === "booking" ? theme.colors.warning : theme.colors.brandPrimary} />
              </View>
              <View style={{ flex: 1 }}>
                <Text style={styles.notifTitle} numberOfLines={1}>{item.title}</Text>
                <Text style={styles.notifBody} numberOfLines={2}>{item.body}</Text>
                <Text style={styles.notifTime}>{dayjs(item.created_at).fromNow()}</Text>
              </View>
              {!item.read && <View style={styles.unreadDot} />}
            </Pressable>
          )}
        />
      }
    </SafeAreaView>
  );
}

const styles = themed(() => ({
  safe: { flex: 1, backgroundColor: theme.colors.surface },
  header: { flexDirection: "row", alignItems: "center", justifyContent: "space-between", padding: theme.spacing.lg, borderBottomWidth: 1, borderBottomColor: theme.colors.border },
  title: { fontSize: 18, fontWeight: "800", color: theme.colors.onSurface },
  row: { flexDirection: "row", alignItems: "flex-start", padding: theme.spacing.md, backgroundColor: theme.colors.surface, borderRadius: theme.radius.lg, borderWidth: 1, borderColor: theme.colors.border, gap: theme.spacing.md },
  rowUnread: { backgroundColor: theme.colors.brandTertiary, borderColor: theme.colors.brandPrimary },
  icon: { width: 40, height: 40, borderRadius: 20, alignItems: "center", justifyContent: "center" },
  notifTitle: { fontSize: 15, fontWeight: "700", color: theme.colors.onSurface },
  notifBody: { fontSize: 13, color: theme.colors.onSurfaceSecondary, marginTop: 2 },
  notifTime: { fontSize: 11, color: theme.colors.muted, marginTop: 4 },
  unreadDot: { width: 10, height: 10, borderRadius: 5, backgroundColor: theme.colors.brandPrimary, marginTop: 6 },
  empty: { alignItems: "center", padding: theme.spacing.xl, gap: theme.spacing.md, marginTop: theme.spacing.xxl },
  emptyTitle: { fontSize: 20, fontWeight: "700", color: theme.colors.onSurface },
  emptySub: { fontSize: 14, color: theme.colors.onSurfaceSecondary, textAlign: "center" },
}));

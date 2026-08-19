import { View, Text, StyleSheet, FlatList, Pressable, ActivityIndicator } from "react-native";
import { SafeAreaView } from "react-native-safe-area-context";
import { useFocusEffect, useRouter } from "expo-router";
import { useCallback, useState } from "react";
import { Ionicons } from "@expo/vector-icons";
import dayjs from "dayjs";

import { theme } from "@/src/theme";
import { api, authStore } from "@/src/api";

export default function Messages() {
  const [items, setItems] = useState<any[]>([]);
  const [loading, setLoading] = useState(true);
  const [uid, setUid] = useState("");
  const router = useRouter();

  useFocusEffect(useCallback(() => {
    (async () => {
      const u = await authStore.getUser();
      setUid(u?.id || "");
      const d = await api("/conversations");
      setItems(d);
      setLoading(false);
    })();
  }, []));

  return (
    <SafeAreaView style={styles.safe} edges={["top"]} testID="messages-screen">
      <View style={styles.header}>
        <Text style={styles.h1}>Inbox</Text>
      </View>
      {loading ? <ActivityIndicator color={theme.colors.brandPrimary} style={{ marginTop: theme.spacing.xl }} /> :
        <FlatList
          data={items}
          keyExtractor={(x) => x.id}
          contentContainerStyle={{ padding: theme.spacing.lg, gap: theme.spacing.sm, paddingBottom: theme.spacing.xxxl }}
          ListEmptyComponent={
            <View style={styles.empty} testID="messages-empty">
              <Ionicons name="chatbubbles-outline" size={60} color={theme.colors.brandPrimary} />
              <Text style={styles.emptyTitle}>No messages yet</Text>
              <Text style={styles.emptySub}>Start a conversation by messaging a provider.</Text>
            </View>
          }
          renderItem={({ item }) => {
            const otherId = item.participants.find((p: string) => p !== uid);
            const otherName = item.participant_names?.[otherId] || "User";
            return (
              <Pressable testID={`conv-${item.id}`} onPress={() => router.push(`/(app)/conversation/${item.id}`)} style={styles.row}>
                <View style={styles.avatar}>
                  <Text style={styles.avatarText}>{otherName[0]?.toUpperCase() || "?"}</Text>
                </View>
                <View style={{ flex: 1 }}>
                  <Text style={styles.name}>{otherName}</Text>
                  <Text style={styles.msg} numberOfLines={1}>{item.last_message}</Text>
                </View>
                <Text style={styles.time}>{dayjs(item.last_at).format("MMM D")}</Text>
              </Pressable>
            );
          }}
        />
      }
    </SafeAreaView>
  );
}

const styles = StyleSheet.create({
  safe: { flex: 1, backgroundColor: theme.colors.surface },
  header: { padding: theme.spacing.lg },
  h1: { fontSize: 28, fontWeight: "800", color: theme.colors.onSurface, letterSpacing: -0.5 },
  row: { flexDirection: "row", alignItems: "center", gap: theme.spacing.md, padding: theme.spacing.md, backgroundColor: theme.colors.surface, borderRadius: theme.radius.lg },
  avatar: { width: 48, height: 48, borderRadius: 24, backgroundColor: theme.colors.brandTertiary, alignItems: "center", justifyContent: "center" },
  avatarText: { color: theme.colors.brandPrimary, fontWeight: "800", fontSize: 18 },
  name: { fontSize: 15, fontWeight: "700", color: theme.colors.onSurface },
  msg: { fontSize: 13, color: theme.colors.onSurfaceSecondary, marginTop: 2 },
  time: { fontSize: 12, color: theme.colors.muted },
  empty: { alignItems: "center", padding: theme.spacing.xl, gap: theme.spacing.md, marginTop: theme.spacing.xxl },
  emptyTitle: { fontSize: 20, fontWeight: "700", color: theme.colors.onSurface },
  emptySub: { fontSize: 14, color: theme.colors.onSurfaceSecondary, textAlign: "center" },
});

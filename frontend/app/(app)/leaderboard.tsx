import { View, Text, StyleSheet, FlatList, Pressable, ActivityIndicator, ScrollView } from "react-native";
import { SafeAreaView } from "react-native-safe-area-context";
import { useFocusEffect, useRouter } from "expo-router";
import { useCallback, useEffect, useState } from "react";
import { Image } from "expo-image";
import Ionicons from "@react-native-vector-icons/ionicons";

import { theme } from "@/src/theme";
import { Chip } from "@/src/ui";
import { api, authStore } from "@/src/api";
import { fileUrl } from "@/src/uploads";

export default function Leaderboard() {
  const router = useRouter();
  const [items, setItems] = useState<any[]>([]);
  const [loading, setLoading] = useState(true);
  const [scope, setScope] = useState<"campus" | "all">("campus");
  const [user, setUser] = useState<any>(null);

  useEffect(() => { authStore.getUser().then(setUser); }, []);

  const load = useCallback(async () => {
    setLoading(true);
    try {
      const iid = scope === "campus" && user?.institution_id ? user.institution_id : "";
      const d = await api(`/leaderboard?institution_id=${iid}&limit=30`);
      setItems(d);
    } finally { setLoading(false); }
  }, [scope, user]);

  useFocusEffect(useCallback(() => { if (user) load(); }, [user, load]));

  return (
    <SafeAreaView style={styles.safe} edges={["top"]} testID="leaderboard-screen">
      <View style={styles.header}>
        <Pressable onPress={() => router.back()} testID="lb-back"><Ionicons name="chevron-back" size={24} color={theme.colors.onSurface} /></Pressable>
        <Text style={styles.title}>Top Providers</Text>
        <View style={{ width: 24 }} />
      </View>

      <View style={styles.heroCard}>
        <Ionicons name="trophy" size={30} color={theme.colors.brandSecondary} />
        <Text style={styles.heroTitle}>Campus Leaderboard</Text>
        <Text style={styles.heroSub}>Ranked by rating × experience. Find the most-loved rezourcers on your campus.</Text>
      </View>

      <View style={styles.tabs}>
        <Chip label={user?.institution_name ? `On my campus` : "My campus"} active={scope === "campus"} onPress={() => setScope("campus")} testID="lb-campus" />
        <Chip label="All Canada" active={scope === "all"} onPress={() => setScope("all")} testID="lb-all" />
      </View>

      {loading ? <ActivityIndicator color={theme.colors.brandPrimary} style={{ marginTop: theme.spacing.xxl }} /> :
        <FlatList
          data={items}
          keyExtractor={(x) => x.provider_id}
          contentContainerStyle={{ padding: theme.spacing.lg, gap: theme.spacing.sm, paddingBottom: theme.spacing.xxxl }}
          ListEmptyComponent={
            <View style={styles.empty} testID="lb-empty">
              <Ionicons name="trophy-outline" size={60} color={theme.colors.brandPrimary} />
              <Text style={styles.emptyTitle}>Nobody on the board yet</Text>
              <Text style={styles.emptySub}>Complete a booking to become the first ranked provider!</Text>
            </View>
          }
          renderItem={({ item }) => (
            <Pressable testID={`lb-item-${item.provider_id}`} style={[styles.row, item.rank <= 3 && styles.rowTop]}>
              <View style={[styles.rankBadge, item.rank === 1 && { backgroundColor: "#F5C94A" }, item.rank === 2 && { backgroundColor: "#C7C7C7" }, item.rank === 3 && { backgroundColor: "#CD9A5B" }]}>
                <Text style={[styles.rankText, item.rank <= 3 && { color: "#fff" }]}>#{item.rank}</Text>
              </View>
              <View style={styles.avatar}>
                {item.avatar_url ? (
                  <Image source={{ uri: fileUrl(item.avatar_url) }} style={{ width: 48, height: 48, borderRadius: 24 }} contentFit="cover" />
                ) : (
                  <Text style={styles.avatarText}>{item.provider_name[0]?.toUpperCase()}</Text>
                )}
              </View>
              <View style={{ flex: 1 }}>
                <View style={{ flexDirection: "row", alignItems: "center", gap: 4 }}>
                  <Text style={styles.name} numberOfLines={1}>{item.provider_name}</Text>
                  {item.verified_school && <Ionicons name="shield-checkmark" size={14} color={theme.colors.brandPrimary} />}
                </View>
                <Text style={styles.school} numberOfLines={1}>{item.institution_name || "Independent"}</Text>
                <View style={{ flexDirection: "row", gap: theme.spacing.sm, marginTop: 4 }}>
                  <View style={styles.stat}>
                    <Ionicons name="star" size={12} color={theme.colors.brandSecondary} />
                    <Text style={styles.statText}>{item.avg_rating.toFixed(1)}</Text>
                  </View>
                  <Text style={styles.statText}>· {item.total_reviews} reviews</Text>
                  <Text style={styles.statText}>· {item.listing_count} listings</Text>
                </View>
              </View>
            </Pressable>
          )}
        />
      }
    </SafeAreaView>
  );
}

const styles = StyleSheet.create({
  safe: { flex: 1, backgroundColor: theme.colors.surface },
  header: { flexDirection: "row", alignItems: "center", justifyContent: "space-between", padding: theme.spacing.lg, borderBottomWidth: 1, borderBottomColor: theme.colors.border },
  title: { fontSize: 18, fontWeight: "800", color: theme.colors.onSurface },
  heroCard: { alignItems: "center", padding: theme.spacing.lg, margin: theme.spacing.lg, backgroundColor: theme.colors.brandTertiary, borderRadius: theme.radius.lg, gap: theme.spacing.xs },
  heroTitle: { fontSize: 20, fontWeight: "800", color: theme.colors.onSurface, marginTop: theme.spacing.xs },
  heroSub: { fontSize: 13, color: theme.colors.onSurfaceSecondary, textAlign: "center" },
  tabs: { flexDirection: "row", gap: theme.spacing.sm, paddingHorizontal: theme.spacing.lg, paddingBottom: theme.spacing.sm },
  row: { flexDirection: "row", alignItems: "center", padding: theme.spacing.md, backgroundColor: theme.colors.surface, borderRadius: theme.radius.lg, borderWidth: 1, borderColor: theme.colors.border, gap: theme.spacing.md },
  rowTop: { borderColor: theme.colors.brandSecondary, borderWidth: 2 },
  rankBadge: { width: 40, height: 40, borderRadius: 20, backgroundColor: theme.colors.surfaceSecondary, alignItems: "center", justifyContent: "center" },
  rankText: { fontSize: 13, fontWeight: "800", color: theme.colors.onSurface },
  avatar: { width: 48, height: 48, borderRadius: 24, backgroundColor: theme.colors.brandTertiary, alignItems: "center", justifyContent: "center", overflow: "hidden" },
  avatarText: { color: theme.colors.brandPrimary, fontSize: 20, fontWeight: "800" },
  name: { fontSize: 15, fontWeight: "700", color: theme.colors.onSurface },
  school: { fontSize: 12, color: theme.colors.onSurfaceSecondary },
  stat: { flexDirection: "row", alignItems: "center", gap: 3 },
  statText: { fontSize: 12, color: theme.colors.onSurfaceSecondary },
  empty: { alignItems: "center", padding: theme.spacing.xl, gap: theme.spacing.md, marginTop: theme.spacing.xxl },
  emptyTitle: { fontSize: 20, fontWeight: "700", color: theme.colors.onSurface },
  emptySub: { fontSize: 14, color: theme.colors.onSurfaceSecondary, textAlign: "center" },
});

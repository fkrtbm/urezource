import { View, Text, StyleSheet, ScrollView, Pressable, ActivityIndicator } from "react-native";
import { SafeAreaView } from "react-native-safe-area-context";
import { useRouter } from "expo-router";
import { useEffect, useState } from "react";
import { Ionicons } from "@expo/vector-icons";

import { theme } from "@/src/theme";
import { Card } from "@/src/ui";
import { api } from "@/src/api";

export default function Admin() {
  const router = useRouter();
  const [stats, setStats] = useState<any>(null);
  const [reports, setReports] = useState<any[]>([]);
  const [unmatched, setUnmatched] = useState<any[]>([]);
  const [users, setUsers] = useState<any[]>([]);

  useEffect(() => {
    (async () => {
      try {
        const [s, r, u, m] = await Promise.all([
          api("/admin/stats"),
          api("/admin/reports"),
          api("/admin/users"),
          api("/admin/ai-unmatched"),
        ]);
        setStats(s); setReports(r); setUsers(u); setUnmatched(m);
      } catch (e: any) { alert(e.message); router.back(); }
    })();
  }, []);

  if (!stats) return <SafeAreaView style={styles.safe}><ActivityIndicator color={theme.colors.brandPrimary} style={{ marginTop: 100 }} /></SafeAreaView>;

  return (
    <SafeAreaView style={styles.safe} edges={["top"]} testID="admin-screen">
      <View style={styles.header}>
        <Pressable onPress={() => router.back()}><Ionicons name="chevron-back" size={24} color={theme.colors.onSurface} /></Pressable>
        <Text style={styles.title}>Admin Dashboard</Text>
        <View style={{ width: 24 }} />
      </View>
      <ScrollView contentContainerStyle={{ padding: theme.spacing.lg, gap: theme.spacing.md, paddingBottom: theme.spacing.xxxl }}>
        <View style={styles.grid}>
          {Object.entries(stats).map(([k, v]) => (
            <View key={k} style={styles.statCard}>
              <Text style={styles.statVal}>{String(v)}</Text>
              <Text style={styles.statLabel}>{k.replace(/_/g, " ")}</Text>
            </View>
          ))}
        </View>

        <Card>
          <Text style={styles.section}>Open reports ({reports.length})</Text>
          {reports.length === 0 ? <Text style={styles.empty}>No open reports.</Text> :
            reports.slice(0, 5).map((r) => (
              <View key={r.id} style={styles.item}>
                <Text style={styles.itemTitle}>{r.target_type}: {r.target_id.slice(0, 8)}</Text>
                <Text style={styles.itemMeta}>{r.reason}</Text>
              </View>
            ))
          }
        </Card>

        <Card>
          <Text style={styles.section}>AI Unmatched Demand ({unmatched.length})</Text>
          {unmatched.length === 0 ? <Text style={styles.empty}>All requests matched!</Text> :
            unmatched.slice(0, 5).map((r) => (
              <View key={r.id} style={styles.item}>
                <Text style={styles.itemTitle} numberOfLines={2}>{r.query}</Text>
                <Text style={styles.itemMeta}>{r.parsed?.category_slug || "-"}</Text>
              </View>
            ))
          }
        </Card>

        <Card>
          <Text style={styles.section}>Users ({users.length})</Text>
          {users.slice(0, 8).map((u) => (
            <View key={u.id} style={styles.item}>
              <Text style={styles.itemTitle}>{u.display_name}</Text>
              <Text style={styles.itemMeta}>{u.email} · {u.role_mode}</Text>
            </View>
          ))}
        </Card>
      </ScrollView>
    </SafeAreaView>
  );
}

const styles = StyleSheet.create({
  safe: { flex: 1, backgroundColor: theme.colors.surface },
  header: { flexDirection: "row", alignItems: "center", justifyContent: "space-between", padding: theme.spacing.lg, borderBottomWidth: 1, borderBottomColor: theme.colors.border },
  title: { fontSize: 18, fontWeight: "800", color: theme.colors.onSurface },
  grid: { flexDirection: "row", flexWrap: "wrap", gap: theme.spacing.sm },
  statCard: { flexGrow: 1, minWidth: "30%", padding: theme.spacing.md, backgroundColor: theme.colors.brandTertiary, borderRadius: theme.radius.md },
  statVal: { fontSize: 26, fontWeight: "800", color: theme.colors.brandPrimary },
  statLabel: { fontSize: 11, color: theme.colors.onSurfaceSecondary, textTransform: "capitalize", marginTop: 4 },
  section: { fontSize: 16, fontWeight: "800", marginBottom: theme.spacing.md, color: theme.colors.onSurface },
  item: { paddingVertical: theme.spacing.sm, borderTopWidth: 1, borderTopColor: theme.colors.border },
  itemTitle: { fontSize: 14, fontWeight: "700", color: theme.colors.onSurface },
  itemMeta: { fontSize: 12, color: theme.colors.onSurfaceSecondary, marginTop: 2 },
  empty: { color: theme.colors.muted, fontSize: 13 },
});

import { View, Text, StyleSheet, ScrollView, Pressable, ActivityIndicator } from "react-native";
import { SafeAreaView } from "react-native-safe-area-context";
import { useRouter } from "expo-router";
import { useEffect, useState } from "react";
import Ionicons from "@react-native-vector-icons/ionicons";

import { theme } from "@/src/theme";
import { Card } from "@/src/ui";
import { api } from "@/src/api";
import { toast } from "@/src/toast";

export default function Admin() {
  const router = useRouter();
  const [stats, setStats] = useState<any>(null);
  const [reports, setReports] = useState<any[]>([]);
  const [unmatched, setUnmatched] = useState<any[]>([]);
  const [users, setUsers] = useState<any[]>([]);
  const [queue, setQueue] = useState<any[]>([]);
  const [busy, setBusy] = useState<string | null>(null);

  const load = async () => {
    try {
      const [s, r, u, m, q] = await Promise.all([
        api("/admin/stats"), api("/admin/reports"), api("/admin/users"), api("/admin/ai-unmatched"), api("/admin/moderation"),
      ]);
      setStats(s); setReports(r); setUsers(u); setUnmatched(m); setQueue(q);
    } catch (e: any) { toast.error(e.message); router.back(); }
  };
  useEffect(() => { load(); }, []);

  const decide = async (item: any, action: "approve" | "remove") => {
    setBusy(item.id);
    try {
      await api(`/admin/moderation/${item.kind}/${item.id}`, { method: "POST", body: JSON.stringify({ action }) });
      setQueue((p) => p.filter((x) => x.id !== item.id));
      setStats((s: any) => s ? { ...s, held: Math.max(0, (s.held || 1) - 1) } : s);
      toast.success(action === "approve" ? "Approved — now live" : "Removed");
    } catch (e: any) { toast.error(e.message); }
    finally { setBusy(null); }
  };

  const resolveReport = async (r: any) => {
    setBusy(r.id);
    try { await api(`/admin/reports/${r.id}/resolve`, { method: "POST" }); setReports((p) => p.filter((x) => x.id !== r.id)); }
    catch (e: any) { toast.error(e.message); }
    finally { setBusy(null); }
  };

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
          <View style={{ flexDirection: "row", alignItems: "center", gap: 6, marginBottom: theme.spacing.md }}>
            <Ionicons name="sparkles" size={16} color={theme.colors.brandPrimary} />
            <Text style={[styles.section, { marginBottom: 0 }]}>Safety review queue ({queue.length})</Text>
          </View>
          <Text style={styles.empty}>Items our AI safety check held before publishing. Approve to make live, or remove.</Text>
          {queue.length === 0 ? <Text style={[styles.empty, { marginTop: theme.spacing.sm }]}>Queue is clear 🎉</Text> :
            queue.map((it) => (
              <View key={it.id} style={styles.item} testID={`mod-${it.id}`}>
                <View style={{ flexDirection: "row", alignItems: "center", gap: 6 }}>
                  <Text style={styles.kind}>{it.kind.toUpperCase()}</Text>
                  {it.held_reason ? <Text style={styles.reason}>{String(it.held_reason).replace(/_/g, " ")}</Text> : it.spam_probability != null ? <Text style={styles.reason}>spam {Math.round(it.spam_probability * 100)}%</Text> : null}
                </View>
                <Text style={styles.itemTitle} numberOfLines={2}>{it.title || it.comment}</Text>
                <Text style={styles.itemMeta} numberOfLines={3}>{it.description || it.body || `by ${it.reviewer_name}`}</Text>
                <View style={{ flexDirection: "row", gap: theme.spacing.sm, marginTop: theme.spacing.sm }}>
                  <Pressable onPress={() => decide(it, "approve")} disabled={busy === it.id} style={[styles.modBtn, { backgroundColor: theme.colors.brandPrimary }]} testID={`approve-${it.id}`}>
                    <Text style={[styles.modBtnText, { color: theme.colors.onBrandPrimary }]}>Approve</Text>
                  </Pressable>
                  <Pressable onPress={() => decide(it, "remove")} disabled={busy === it.id} style={[styles.modBtn, { backgroundColor: theme.colors.surfaceTertiary }]} testID={`remove-${it.id}`}>
                    <Text style={[styles.modBtnText, { color: theme.colors.error }]}>Remove</Text>
                  </Pressable>
                </View>
              </View>
            ))
          }
        </Card>

        <Card>
          <Text style={styles.section}>Open reports ({reports.filter((r) => r.status === "open").length})</Text>
          {reports.filter((r) => r.status === "open").length === 0 ? <Text style={styles.empty}>No open reports.</Text> :
            reports.filter((r) => r.status === "open").slice(0, 8).map((r) => (
              <View key={r.id} style={[styles.item, { flexDirection: "row", alignItems: "center", gap: theme.spacing.sm }]}>
                <View style={{ flex: 1 }}>
                  <Text style={styles.itemTitle}>{r.target_type}: {r.target_id.slice(0, 8)}</Text>
                  <Text style={styles.itemMeta}>{r.reason}{r.reporter_name ? ` · by ${r.reporter_name}` : ""}</Text>
                </View>
                <Pressable onPress={() => resolveReport(r)} disabled={busy === r.id} hitSlop={8} testID={`resolve-${r.id}`}>
                  <Ionicons name="checkmark-done-circle" size={26} color={theme.colors.brandPrimary} />
                </Pressable>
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
  kind: { fontSize: 10, fontWeight: "800", letterSpacing: 1, color: theme.colors.brandPrimary },
  reason: { fontSize: 11, fontWeight: "700", color: theme.colors.warning, textTransform: "capitalize" },
  modBtn: { flex: 1, height: 40, borderRadius: theme.radius.pill, alignItems: "center", justifyContent: "center" },
  modBtnText: { fontSize: 13, fontWeight: "700" },
});

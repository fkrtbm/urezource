import { useCallback, useEffect, useState } from "react";
import { View, Text, Pressable, Alert, Platform } from "react-native";
import Ionicons from "@react-native-vector-icons/ionicons";
import { theme, themed } from "./theme";
import { Card } from "./ui";
import { api } from "./api";
import { toast } from "./toast";

type Group = { domain: string; count: number; students: string[]; schools: string[] };

/** Unrecognised school domains waiting for review. Approving one badges everyone on it, now and later. */
export function AdminSchools() {
  const [rows, setRows] = useState<Group[]>([]);
  const [busy, setBusy] = useState<string | null>(null);
  const load = useCallback(() => api("/admin/school-reviews").then(setRows).catch(() => {}), []);
  useEffect(() => { load(); }, [load]);

  const approve = async (g: Group) => {
    setBusy(g.domain);
    try {
      const r = await api(`/admin/school-reviews/${encodeURIComponent(g.domain)}/approve`, { method: "POST" });
      setRows((p) => p.filter((x) => x.domain !== g.domain));
      toast.success(`${g.domain} approved — ${r.approved} student${r.approved === 1 ? "" : "s"} verified`);
    } catch (e: any) { toast.error(e.message); } finally { setBusy(null); }
  };
  const confirmApprove = (g: Group) => {
    const msg = `Everyone with an @${g.domain} email gets the Verified Student badge, now and in future.`;
    if (Platform.OS === "web") { if (confirm(`Approve ${g.domain}?\n\n${msg}`)) approve(g); }
    else Alert.alert(`Approve ${g.domain}?`, msg, [{ text: "Cancel", style: "cancel" }, { text: "Approve", onPress: () => approve(g) }]);
  };

  return (
    <Card testID="admin-schools">
      <View style={styles.head}>
        <Ionicons name="school" size={16} color={theme.colors.brandPrimary} />
        <Text style={styles.section}>School review queue ({rows.length})</Text>
      </View>
      <Text style={styles.meta}>Schools we don&apos;t recognise yet. Approve a school to verify every student on it.</Text>
      {rows.length === 0 ? <Text style={[styles.meta, { marginTop: theme.spacing.sm }]}>No schools waiting 🎉</Text> : rows.map((g) => (
        <View key={g.domain} style={styles.item} testID={`school-review-${g.domain}`}>
          <View style={{ flex: 1, gap: 2 }}>
            <Text style={styles.domain}>@{g.domain}</Text>
            {g.schools.length ? <Text style={styles.meta} numberOfLines={1}>{g.schools.join(", ")}</Text> : null}
            <Text style={styles.meta} numberOfLines={1}>{g.count} waiting · {g.students.join(", ")}{g.count > g.students.length ? "…" : ""}</Text>
          </View>
          <Pressable onPress={() => confirmApprove(g)} disabled={busy === g.domain} style={[styles.btn, busy === g.domain && { opacity: 0.5 }]} testID={`approve-school-${g.domain}`}>
            <Text style={styles.btnText}>Approve</Text>
          </Pressable>
        </View>
      ))}
    </Card>
  );
}

const styles = themed(() => ({
  head: { flexDirection: "row", alignItems: "center", gap: 6 },
  section: { fontSize: 16, fontWeight: "800", color: theme.colors.onSurface },
  meta: { fontSize: 12, color: theme.colors.onSurfaceSecondary, marginTop: 2 },
  item: { flexDirection: "row", alignItems: "center", gap: theme.spacing.sm, paddingVertical: theme.spacing.sm, borderTopWidth: 1, borderTopColor: theme.colors.border, marginTop: theme.spacing.sm },
  domain: { fontWeight: "800", color: theme.colors.onSurface },
  btn: { minHeight: 44, paddingHorizontal: theme.spacing.md, borderRadius: theme.radius.pill, backgroundColor: theme.colors.brandPrimary, alignItems: "center", justifyContent: "center" },
  btnText: { color: theme.colors.onBrandPrimary, fontWeight: "700" },
}));

import { View, Text, StyleSheet, TextInput, FlatList, Pressable, ScrollView, ActivityIndicator } from "react-native";
import { SafeAreaView } from "react-native-safe-area-context";
import { useRouter } from "expo-router";
import { useEffect, useState } from "react";
import Ionicons from "@react-native-vector-icons/ionicons";

import { theme } from "@/src/theme";
import { Button, Chip } from "@/src/ui";
import { api, authStore } from "@/src/api";
import { registerForPush } from "@/src/push";

export default function InstitutionSelect() {
  const router = useRouter();
  const [q, setQ] = useState("");
  const [province, setProvince] = useState("");
  const [provinces, setProvinces] = useState<{ code: string; name: string }[]>([]);
  const [items, setItems] = useState<any[]>([]);
  const [loading, setLoading] = useState(false);
  const [selected, setSelected] = useState<any | null>(null);
  const [manualMode, setManualMode] = useState(false);
  const [manualName, setManualName] = useState("");

  useEffect(() => { api("/provinces").then(setProvinces); }, []);

  useEffect(() => {
    setLoading(true);
    const t = setTimeout(async () => {
      const url = `/institutions?q=${encodeURIComponent(q)}&province=${province}&limit=60`;
      try { setItems(await api(url)); } finally { setLoading(false); }
    }, 250);
    return () => clearTimeout(t);
  }, [q, province]);

  const onSave = async () => {
    let institutionId = selected?.id;
    if (manualMode && manualName) {
      // Manual entry fallback: leave institution_name via bio for now (or backend can add later)
      // For MVP we skip requiring server-side manual create.
      const u = await api("/auth/me", { method: "PATCH", body: JSON.stringify({ bio: `Studies at: ${manualName}` }) });
      await authStore.saveUser(u);
    } else if (institutionId) {
      const u = await api("/auth/me", { method: "PATCH", body: JSON.stringify({ institution_id: institutionId }) });
      await authStore.saveUser(u);
    } else { return; }
    registerForPush();
    router.replace("/(app)/(tabs)/explore");
  };

  return (
    <SafeAreaView style={styles.safe} testID="institution-screen">
      <ScrollView contentContainerStyle={{ padding: theme.spacing.lg, paddingBottom: 120 }} keyboardShouldPersistTaps="handled">
        <Pressable onPress={() => router.back()} style={styles.back}>
          <Ionicons name="chevron-back" size={24} color={theme.colors.onSurface} />
        </Pressable>
        <Text style={styles.title}>Pick your school</Text>
        <Text style={styles.sub}>Your campus badge helps others trust your listings.</Text>

        <View style={styles.searchRow}>
          <Ionicons name="search" size={18} color={theme.colors.muted} />
          <TextInput testID="institution-search" style={styles.searchInput} placeholder="Search Canadian schools" placeholderTextColor={theme.colors.muted} value={q} onChangeText={setQ} />
        </View>

        <ScrollView horizontal showsHorizontalScrollIndicator={false} contentContainerStyle={{ gap: theme.spacing.sm, paddingVertical: theme.spacing.md }}>
          <Chip label="All provinces" active={!province} onPress={() => setProvince("")} testID="prov-all" />
          {provinces.map((p) => (
            <Chip key={p.code} label={p.code} active={province === p.code} onPress={() => setProvince(p.code)} testID={`prov-${p.code}`} />
          ))}
        </ScrollView>

        {loading ? <ActivityIndicator color={theme.colors.brandPrimary} style={{ marginTop: theme.spacing.lg }} /> : (
          <View style={{ gap: theme.spacing.sm, marginTop: theme.spacing.sm }}>
            {items.slice(0, 20).map((it) => (
              <Pressable
                testID={`inst-${it.id}`}
                key={it.id}
                onPress={() => { setSelected(it); setManualMode(false); }}
                style={[styles.instRow, selected?.id === it.id && { borderColor: theme.colors.brandPrimary, backgroundColor: theme.colors.brandTertiary }]}
              >
                <View style={{ flex: 1 }}>
                  <Text style={styles.instName}>{it.name}</Text>
                  <Text style={styles.instMeta}>{it.province} · {it.type}</Text>
                </View>
                {selected?.id === it.id && <Ionicons name="checkmark-circle" size={22} color={theme.colors.brandPrimary} />}
              </Pressable>
            ))}
          </View>
        )}

        <Pressable testID="manual-entry-toggle" onPress={() => setManualMode(!manualMode)} style={{ marginTop: theme.spacing.lg }}>
          <Text style={{ color: theme.colors.brandPrimary, fontWeight: "700", textAlign: "center" }}>
            {manualMode ? "← Back to list" : "Can't find yours? Type it in →"}
          </Text>
        </Pressable>
        {manualMode && (
          <TextInput testID="manual-institution-input" style={[styles.searchInput, { backgroundColor: theme.colors.surfaceSecondary, height: 54, marginTop: theme.spacing.md, paddingHorizontal: theme.spacing.lg }]} placeholder="Your school's name" placeholderTextColor={theme.colors.muted} value={manualName} onChangeText={(v) => { setManualName(v); setSelected(null); }} />
        )}
      </ScrollView>

      <View style={styles.footer}>
        <Button title="Continue" onPress={onSave} disabled={!selected && !manualName} testID="institution-continue-btn" />
      </View>
    </SafeAreaView>
  );
}

const styles = StyleSheet.create({
  safe: { flex: 1, backgroundColor: theme.colors.surface },
  back: { alignSelf: "flex-start", padding: theme.spacing.sm, marginBottom: theme.spacing.sm },
  title: { fontSize: 28, fontWeight: "800", color: theme.colors.onSurface, letterSpacing: -0.5 },
  sub: { fontSize: 14, color: theme.colors.onSurfaceSecondary, marginTop: theme.spacing.xs, marginBottom: theme.spacing.md },
  searchRow: { flexDirection: "row", alignItems: "center", gap: theme.spacing.sm, backgroundColor: theme.colors.surfaceSecondary, borderRadius: theme.radius.md, paddingHorizontal: theme.spacing.md, height: 50, marginTop: theme.spacing.md },
  searchInput: { flex: 1, fontSize: 15, color: theme.colors.onSurface },
  instRow: { flexDirection: "row", alignItems: "center", padding: theme.spacing.md, backgroundColor: theme.colors.surface, borderRadius: theme.radius.md, borderWidth: 1, borderColor: theme.colors.border },
  instName: { fontSize: 15, fontWeight: "600", color: theme.colors.onSurface },
  instMeta: { fontSize: 12, color: theme.colors.onSurfaceSecondary, marginTop: 2 },
  footer: { position: "absolute", bottom: 0, left: 0, right: 0, padding: theme.spacing.lg, backgroundColor: theme.colors.surface, borderTopWidth: 1, borderTopColor: theme.colors.border },
});

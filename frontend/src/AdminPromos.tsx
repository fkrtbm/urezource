import { useCallback, useEffect, useState } from "react";
import { View, Text, TextInput, Pressable } from "react-native";
import { theme, themed } from "./theme";
import { Button, Card, Chip } from "./ui";
import { api } from "./api";
import { toast } from "./toast";
import { money } from "./booking-ui";

export function AdminPromos() {
  const [rows, setRows] = useState<any[]>([]);
  const [code, setCode] = useState("");
  const [kind, setKind] = useState<"percent" | "fixed">("percent");
  const [value, setValue] = useState("");
  const [busy, setBusy] = useState(false);
  const load = useCallback(() => api("/admin/promo-codes").then(setRows).catch(() => {}), []);
  useEffect(() => { load(); }, [load]);

  const create = async () => {
    const n = parseFloat(value);
    if (!code.trim() || !n) return toast.error("Enter a code and an amount");
    setBusy(true);
    try {
      await api("/admin/promo-codes", { method: "POST", body: JSON.stringify({ code: code.trim(), kind, value: kind === "percent" ? Math.round(n) : Math.round(n * 100) }) });
      toast.success("Promo code created"); setCode(""); setValue(""); load();
    } catch (e: any) { toast.error(e.message); } finally { setBusy(false); }
  };
  const toggle = async (p: any) => {
    try { await api(`/admin/promo-codes/${p.id}`, { method: "PATCH", body: JSON.stringify({ active: !p.active }) }); load(); }
    catch (e: any) { toast.error(e.message); }
  };

  return (
    <Card>
      <Text style={styles.section}>Promo codes</Text>
      <Text style={styles.meta}>Paid from uRezource&apos;s fee and capped at it, so providers always get their full share. Every student also gets $5 off their first booking automatically (the bigger discount wins, they don&apos;t stack).</Text>
      <TextInput style={styles.input} value={code} onChangeText={(t) => setCode(t.toUpperCase())} placeholder="CODE (e.g. WELCOME15)" placeholderTextColor={theme.colors.muted}
        autoCapitalize="characters" autoCorrect={false} maxLength={20} testID="promo-code-input" />
      <View style={styles.row}>
        <Chip label="% off" active={kind === "percent"} onPress={() => setKind("percent")} testID="promo-kind-percent" />
        <Chip label="$ off" active={kind === "fixed"} onPress={() => setKind("fixed")} testID="promo-kind-fixed" />
        <TextInput style={[styles.input, { flex: 1, minWidth: 0, marginTop: 0 }]} value={value} onChangeText={setValue} keyboardType="decimal-pad"
          placeholder={kind === "percent" ? "15" : "5.00"} placeholderTextColor={theme.colors.muted} testID="promo-value-input" />
      </View>
      <Button title="Create code" onPress={create} loading={busy} testID="promo-create" style={{ marginTop: theme.spacing.sm }} />
      {rows.map((p) => (
        <View key={p.id} style={styles.item} testID={`promo-${p.code}`}>
          <View style={{ flex: 1 }}>
            <Text style={styles.code}>{p.code}</Text>
            <Text style={styles.meta}>{p.kind === "percent" ? `${p.value}% off` : `${money(p.value)} off`} · used {p.uses || 0}×</Text>
          </View>
          <Pressable onPress={() => toggle(p)} style={styles.toggle} testID={`promo-toggle-${p.code}`}>
            <Text style={[styles.toggleText, { color: p.active ? theme.colors.success : theme.colors.onSurfaceSecondary }]}>{p.active ? "Active" : "Turned off"}</Text>
          </Pressable>
        </View>
      ))}
    </Card>
  );
}

const styles = themed(() => ({
  section: { fontSize: 16, fontWeight: "700", color: theme.colors.onSurface },
  meta: { fontSize: 12, color: theme.colors.onSurfaceSecondary, marginTop: 4 },
  input: { minHeight: 48, borderWidth: 1, borderColor: theme.colors.border, borderRadius: theme.radius.md, paddingHorizontal: theme.spacing.md, marginTop: theme.spacing.sm, color: theme.colors.onSurface, backgroundColor: theme.colors.surfaceTertiary },
  row: { flexDirection: "row", alignItems: "center", gap: theme.spacing.sm, marginTop: theme.spacing.sm },
  item: { flexDirection: "row", alignItems: "center", paddingVertical: theme.spacing.sm, borderTopWidth: 1, borderTopColor: theme.colors.border, marginTop: theme.spacing.sm },
  code: { fontWeight: "800", color: theme.colors.onSurface, letterSpacing: 1 },
  toggle: { minHeight: 44, minWidth: 88, paddingHorizontal: theme.spacing.sm, alignItems: "center", justifyContent: "center", borderRadius: theme.radius.md, backgroundColor: theme.colors.surfaceTertiary, borderWidth: 1, borderColor: theme.colors.border },
  toggleText: { fontWeight: "700" },
}));

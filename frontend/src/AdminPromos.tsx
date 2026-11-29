import { useCallback, useEffect, useState } from "react";
import { View, Text, TextInput, Pressable } from "react-native";
import { theme, themed } from "./theme";
import { Button, Card, Chip } from "./ui";
import { api } from "./api";
import { toast } from "./toast";
import { money } from "./booking-ui";
import { SchoolPicker, School } from "./SchoolPicker";
import { PromoReport } from "./PromoReport";

const EMPTY = { code: "", kind: "percent" as "percent" | "fixed", value: "", expires: "", maxUses: "", minAmount: "", once: false };
const STATUS: Record<string, { label: string; color: () => string }> = {
  active: { label: "Active", color: () => theme.colors.success },
  off: { label: "Turned off", color: () => theme.colors.onSurfaceSecondary },
  expired: { label: "Expired", color: () => theme.colors.warning },
  used_up: { label: "Used up", color: () => theme.colors.warning },
};
const fmtDate = (iso: string) => new Date(`${iso}T12:00:00`).toLocaleDateString("en-CA", { month: "short", day: "numeric", year: "numeric" });

function Tag({ label, testID }: { label: string; testID?: string }) {
  return <View style={styles.tag} testID={testID}><Text style={styles.tagText}>{label}</Text></View>;
}

export function AdminPromos() {
  const [rows, setRows] = useState<any[]>([]);
  const [f, setF] = useState(EMPTY);
  const [editing, setEditing] = useState<any>(null);
  const [busy, setBusy] = useState(false);
  const [schools, setSchools] = useState<School[]>([]);
  const [report, setReport] = useState<string | null>(null);
  const load = useCallback(() => api("/admin/promo-codes").then(setRows).catch(() => {}), []);
  useEffect(() => { load(); }, [load]);
  const set = (k: keyof typeof EMPTY) => (v: any) => setF((p) => ({ ...p, [k]: v }));

  const limits = () => {
    if (f.expires && !/^\d{4}-\d{2}-\d{2}$/.test(f.expires)) throw new Error("Use the date format YYYY-MM-DD");
    return {
      expires_on: f.expires || null,
      max_uses: f.maxUses ? parseInt(f.maxUses, 10) : null,
      min_amount_cents: f.minAmount ? Math.round(parseFloat(f.minAmount) * 100) : null,
      once_per_user: f.once,
    };
  };

  const save = async () => {
    setBusy(true);
    try {
      const l = limits();
      if (editing) {
        const clear = (["expires_on", "max_uses", "min_amount_cents"] as const).filter((k) => l[k] === null);
        const body: any = { once_per_user: l.once_per_user, clear, institution_ids: schools.map((x) => x.id) };
        (["expires_on", "max_uses", "min_amount_cents"] as const).forEach((k) => { if (l[k] !== null) body[k] = l[k]; });
        await api(`/admin/promo-codes/${editing.id}`, { method: "PATCH", body: JSON.stringify(body) });
        toast.success("Limits saved");
      } else {
        const n = parseFloat(f.value);
        if (!f.code.trim() || !n) throw new Error("Enter a code and an amount");
        const body: any = { code: f.code.trim(), kind: f.kind, value: f.kind === "percent" ? Math.round(n) : Math.round(n * 100), once_per_user: l.once_per_user, institution_ids: schools.map((x) => x.id) };
        (["expires_on", "max_uses", "min_amount_cents"] as const).forEach((k) => { if (l[k] !== null) body[k] = l[k]; });
        await api("/admin/promo-codes", { method: "POST", body: JSON.stringify(body) });
        toast.success("Promo code created");
      }
      setF(EMPTY); setEditing(null); setSchools([]); load();
    } catch (e: any) { toast.error(e.message); } finally { setBusy(false); }
  };
  const edit = (p: any) => {
    setEditing(p);
    setSchools((p.institution_ids || []).map((id: string, i: number) => ({ id, name: (p.institution_names || [])[i] || "School" })));
    setF({ code: p.code, kind: p.kind, value: p.kind === "percent" ? String(p.value) : (p.value / 100).toFixed(2), expires: p.expires_on || "",
      maxUses: p.max_uses ? String(p.max_uses) : "", minAmount: p.min_amount_cents ? (p.min_amount_cents / 100).toFixed(2) : "", once: !!p.once_per_user });
  };
  const toggle = async (p: any) => {
    try { await api(`/admin/promo-codes/${p.id}`, { method: "PATCH", body: JSON.stringify({ active: !p.active }) }); load(); }
    catch (e: any) { toast.error(e.message); }
  };

  return (
    <Card>
      <Text style={styles.section}>Promo codes</Text>
      <Text style={styles.meta}>Paid from uRezource&apos;s fee and capped at it, so providers always get their full share. Every student also gets $5 off their first booking automatically (the bigger discount wins, they don&apos;t stack).</Text>
      {editing ? <Text style={styles.editing} testID="promo-editing">Editing limits for {editing.code}</Text> : (
        <>
          <TextInput style={styles.input} value={f.code} onChangeText={(t) => set("code")(t.toUpperCase())} placeholder="CODE (e.g. WELCOME15)" placeholderTextColor={theme.colors.muted}
            autoCapitalize="characters" autoCorrect={false} maxLength={20} testID="promo-code-input" />
          <View style={styles.row}>
            <Chip label="% off" active={f.kind === "percent"} onPress={() => set("kind")("percent")} testID="promo-kind-percent" />
            <Chip label="$ off" active={f.kind === "fixed"} onPress={() => set("kind")("fixed")} testID="promo-kind-fixed" />
            <TextInput style={[styles.input, styles.flexInput]} value={f.value} onChangeText={set("value")} keyboardType="decimal-pad"
              placeholder={f.kind === "percent" ? "15" : "5.00"} placeholderTextColor={theme.colors.muted} testID="promo-value-input" />
          </View>
        </>
      )}
      <Text style={styles.sub}>Limits (optional)</Text>
      <View style={styles.row}>
        <View style={styles.half}><Text style={styles.label}>Expires on</Text>
          <TextInput style={[styles.input, styles.noTop]} value={f.expires} onChangeText={set("expires")} placeholder="YYYY-MM-DD" placeholderTextColor={theme.colors.muted} maxLength={10} testID="promo-expires-input" /></View>
        <View style={styles.half}><Text style={styles.label}>Total uses</Text>
          <TextInput style={[styles.input, styles.noTop]} value={f.maxUses} onChangeText={(t) => set("maxUses")(t.replace(/\D/g, ""))} keyboardType="number-pad" placeholder="No limit" placeholderTextColor={theme.colors.muted} testID="promo-maxuses-input" /></View>
      </View>
      <View style={styles.row}>
        <View style={styles.half}><Text style={styles.label}>Minimum booking ($)</Text>
          <TextInput style={[styles.input, styles.noTop]} value={f.minAmount} onChangeText={set("minAmount")} keyboardType="decimal-pad" placeholder="None" placeholderTextColor={theme.colors.muted} testID="promo-min-input" /></View>
        <View style={[styles.half, { justifyContent: "flex-end", minHeight: 48 }]}>
          <Pressable onPress={() => set("once")(!f.once)} style={[styles.onceBtn, f.once && { backgroundColor: theme.colors.brandPrimary, borderColor: theme.colors.brandPrimary }]} testID="promo-once-toggle">
            <Text style={[styles.toggleText, f.once && { color: theme.colors.onBrandPrimary }]}>{f.once ? "✓ 1 per student" : "1 per student"}</Text>
          </Pressable>
        </View>
      </View>
      <SchoolPicker value={schools} onChange={setSchools} />
      <View style={styles.row}>
        {editing ? <Button title="Cancel" variant="outline" onPress={() => { setEditing(null); setF(EMPTY); setSchools([]); }} style={{ flex: 1 }} testID="promo-edit-cancel" /> : null}
        <Button title={editing ? "Save limits" : "Create code"} onPress={save} loading={busy} style={{ flex: 1 }} testID="promo-create" />
      </View>
      {rows.map((p) => {
        const st = STATUS[p.status] || STATUS.active;
        return (
          <View key={p.id} style={styles.item} testID={`promo-${p.code}`}>
            <View style={{ flex: 1, gap: 4 }}>
              <Text style={styles.code}>{p.code} <Text style={[styles.status, { color: st.color() }]} testID={`promo-status-${p.code}`}>· {st.label}</Text></Text>
              <Text style={styles.meta}>{p.kind === "percent" ? `${p.value}% off` : `${money(p.value)} off`}</Text>
              <View style={styles.tags}>
                <Tag label={p.max_uses ? `${p.uses} / ${p.max_uses} used` : `${p.uses} used`} testID={`promo-uses-${p.code}`} />
                {p.held ? <Tag label={`${p.held} in open checkout`} testID={`promo-held-${p.code}`} /> : null}
                {p.expires_on ? <Tag label={`Expires ${fmtDate(p.expires_on)}`} /> : null}
                {p.once_per_user ? <Tag label="1 per student" /> : null}
                {p.min_amount_cents ? <Tag label={`Min ${money(p.min_amount_cents)}`} /> : null}
                {p.institution_names?.length ? <Tag label={`Only ${p.institution_names.join(", ")}`} testID={`promo-schools-${p.code}`} /> : null}
              </View>
              <Pressable onPress={() => setReport(report === p.id ? null : p.id)} style={styles.reportLink} testID={`promo-report-btn-${p.code}`}>
                <Text style={styles.reportText}>{report === p.id ? "Hide report" : "View report"}</Text>
              </Pressable>
              {report === p.id ? <PromoReport promoId={p.id} /> : null}
            </View>
            <View style={{ gap: 6 }}>
              <Pressable onPress={() => edit(p)} style={styles.toggle} testID={`promo-edit-${p.code}`}><Text style={styles.toggleText}>Edit</Text></Pressable>
              <Pressable onPress={() => toggle(p)} style={styles.toggle} testID={`promo-toggle-${p.code}`}>
                <Text style={[styles.toggleText, { color: p.active ? theme.colors.error : theme.colors.success }]}>{p.active ? "Turn off" : "Turn on"}</Text>
              </Pressable>
            </View>
          </View>
        );
      })}
    </Card>
  );
}

const styles = themed(() => ({
  section: { fontSize: 16, fontWeight: "700", color: theme.colors.onSurface },
  sub: { fontSize: 14, fontWeight: "700", color: theme.colors.onSurface, marginTop: theme.spacing.md },
  label: { fontSize: 12, color: theme.colors.onSurfaceSecondary, marginBottom: 4 },
  editing: { fontWeight: "700", color: theme.colors.brandPrimary, marginTop: theme.spacing.sm },
  meta: { fontSize: 12, color: theme.colors.onSurfaceSecondary, marginTop: 2 },
  input: { minHeight: 48, borderWidth: 1, borderColor: theme.colors.border, borderRadius: theme.radius.md, paddingHorizontal: theme.spacing.md, marginTop: theme.spacing.sm, color: theme.colors.onSurface, backgroundColor: theme.colors.surfaceTertiary },
  flexInput: { flex: 1, minWidth: 0, marginTop: 0 },
  noTop: { marginTop: 0 },
  row: { flexDirection: "row", alignItems: "center", gap: theme.spacing.sm, marginTop: theme.spacing.sm },
  half: { flex: 1, minWidth: 0 },
  item: { flexDirection: "row", alignItems: "center", gap: theme.spacing.sm, paddingVertical: theme.spacing.sm, borderTopWidth: 1, borderTopColor: theme.colors.border, marginTop: theme.spacing.sm },
  code: { fontWeight: "800", color: theme.colors.onSurface, letterSpacing: 1 },
  status: { fontWeight: "700", letterSpacing: 0, fontSize: 12 },
  tags: { flexDirection: "row", flexWrap: "wrap", gap: 6 },
  tag: { paddingHorizontal: 8, paddingVertical: 3, borderRadius: 999, backgroundColor: theme.colors.surfaceTertiary, borderWidth: 1, borderColor: theme.colors.border },
  tagText: { fontSize: 11, fontWeight: "600", color: theme.colors.onSurfaceSecondary },
  toggle: { minHeight: 44, minWidth: 88, paddingHorizontal: theme.spacing.sm, alignItems: "center", justifyContent: "center", borderRadius: theme.radius.md, backgroundColor: theme.colors.surfaceTertiary, borderWidth: 1, borderColor: theme.colors.border },
  toggleText: { fontWeight: "700", color: theme.colors.onSurface },
  reportLink: { minHeight: 44, justifyContent: "center", alignSelf: "flex-start" },
  reportText: { fontWeight: "700", color: theme.colors.brandPrimary, textDecorationLine: "underline" },
  onceBtn: { minHeight: 48, paddingHorizontal: theme.spacing.md, alignItems: "center", justifyContent: "center", borderRadius: 999, borderWidth: 1, borderColor: theme.colors.border, backgroundColor: theme.colors.surfaceTertiary },
}));

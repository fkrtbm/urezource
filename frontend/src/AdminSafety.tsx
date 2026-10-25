import { useCallback, useEffect, useState } from "react";
import { View, Text, Pressable, TextInput, Share, Platform } from "react-native";
import Ionicons from "@react-native-vector-icons/ionicons";
import { theme, themed } from "./theme";
import { Card, Chip } from "./ui";
import { api } from "./api";
import { toast } from "./toast";
import { confirmAction } from "./safety";
import { money, fmtTime, PhotoStrip } from "./booking-ui";

function Btn({ label, onPress, tone = "brand", testID, disabled }: { label: string; onPress: () => void; tone?: "brand" | "danger" | "plain"; testID?: string; disabled?: boolean }) {
  const bg = tone === "brand" ? theme.colors.brandPrimary : theme.colors.surfaceTertiary;
  const fg = tone === "brand" ? theme.colors.onBrandPrimary : tone === "danger" ? theme.colors.error : theme.colors.onSurface;
  return (
    <Pressable onPress={onPress} disabled={disabled} style={[styles.btn, { backgroundColor: bg, opacity: disabled ? 0.5 : 1 }]} testID={testID}>
      <Text style={[styles.btnText, { color: fg }]}>{label}</Text>
    </Pressable>
  );
}

export function AdminRevenue() {
  const [r, setR] = useState<any>(null);
  useEffect(() => { api("/admin/revenue").then(setR).catch(() => {}); }, []);
  const exportCsv = async () => {
    try {
      const d = new Date();
      const month = `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, "0")}`;
      const csv = await api(`/admin/revenue.csv?month=${month}`);
      const text = typeof csv === "string" ? csv : JSON.stringify(csv);
      if (Platform.OS === "web") {
        const g: any = globalThis;
        const url = g.URL.createObjectURL(new g.Blob([text], { type: "text/csv" }));
        const a = g.document.createElement("a");
        a.href = url; a.download = `urezource-revenue-${month}.csv`;
        g.document.body.appendChild(a); a.click(); a.remove();
        setTimeout(() => g.URL.revokeObjectURL(url), 1000);
        return;
      }
      await Share.share({ message: text, title: `uRezource revenue ${month}` });
    } catch (e: any) { toast.error(e.message); }
  };
  if (!r) return null;
  const line = (k: string, v: number, id: string) => (
    <View style={[styles.row, { justifyContent: "space-between" }]} key={id}><Text style={styles.meta}>{k}</Text><Text style={styles.title} testID={`revenue-${id}`}>{v ? money(v) : "$0.00"}</Text></View>
  );
  return (
    <Card>
      <Text style={styles.section}>Revenue</Text>
      {line("Fees earned today", r.today, "today")}
      {line("Fees earned this month", r.month, "month")}
      {line("Fees earned all time", r.all_time, "all")}
      {line("Discounts given (promos + first booking)", r.discounts_cents || 0, "discounts")}
      {line("Your processing share", r.processing_cents, "processing")}
      {line("Net revenue", r.net_cents, "net")}
      {line("Held for providers", r.held_for_providers_cents, "held")}
      <View style={styles.row}><Btn label="Export this month (CSV)" tone="plain" onPress={exportCsv} testID="revenue-export" /></View>
    </Card>
  );
}

export function AdminDisputes({ onChange }: { onChange?: () => void }) {
  const [rows, setRows] = useState<any[]>([]);
  const [partial, setPartial] = useState<Record<string, string>>({});
  const [busy, setBusy] = useState("");
  const load = useCallback(() => api("/admin/disputes").then(setRows).catch(() => {}), []);
  useEffect(() => { load(); }, [load]);
  const resolve = async (d: any, action: string) => {
    const body: any = { action };
    if (action === "refund_partial") {
      const c = Math.round(parseFloat(partial[d.id] || "0") * 100);
      if (!c) return toast.error("Enter a refund amount");
      body.refund_cents = c;
    }
    setBusy(d.id);
    try { const r = await api(`/admin/disputes/${d.id}/resolve`, { method: "POST", body: JSON.stringify(body) }); toast.success(r.outcome); load(); onChange?.(); }
    catch (e: any) { toast.error(e.message); } finally { setBusy(""); }
  };
  return (
    <Card>
      <Text style={styles.section}>Open disputes ({rows.length})</Text>
      {rows.length === 0 ? <Text style={styles.empty}>No open disputes.</Text> : rows.map((d) => (
        <View key={d.id} style={styles.item} testID={`dispute-${d.id}`}>
          <Text style={styles.kind}>{d.reason.replace(/_/g, " ")}</Text>
          <Text style={styles.title}>{d.listing_title} · {money(d.amount_cents)}</Text>
          <Text style={styles.meta}>{d.customer_name} vs {d.provider_name} · {fmtTime(d.created_at)}</Text>
          {d.note ? <Text style={styles.meta}>“{d.note}”</Text> : null}
          <PhotoStrip urls={d.photo_urls} testID={`dispute-photos-${d.id}`} />
          <View style={styles.row}>
            <Btn label="Release" onPress={() => resolve(d, "release")} disabled={busy === d.id} testID={`dispute-release-${d.id}`} />
            <Btn label="Full refund" tone="danger" onPress={() => resolve(d, "refund_full")} disabled={busy === d.id} testID={`dispute-refund-${d.id}`} />
          </View>
          <View style={styles.row}>
            <TextInput style={styles.input} placeholder="Partial $" placeholderTextColor={theme.colors.muted} keyboardType="decimal-pad"
              value={partial[d.id] || ""} onChangeText={(t) => setPartial((p) => ({ ...p, [d.id]: t }))} testID={`dispute-partial-input-${d.id}`} />
            <Btn label="Partial refund" tone="plain" onPress={() => resolve(d, "refund_partial")} disabled={busy === d.id} testID={`dispute-partial-${d.id}`} />
          </View>
        </View>
      ))}
    </Card>
  );
}

export function AdminReports({ onChange }: { onChange?: () => void }) {
  const [rows, setRows] = useState<any[]>([]);
  const [flagged, setFlagged] = useState<any[]>([]);
  const load = useCallback(() => {
    api("/admin/reports").then(setRows).catch(() => {});
    api("/admin/flagged-users").then(setFlagged).catch(() => {});
  }, []);
  useEffect(() => { load(); }, [load]);
  const act = (r: any, action: string) => {
    const go = async () => {
      try { await api(`/admin/reports/${r.id}/resolve`, { method: "POST", body: JSON.stringify({ action }) }); toast.success("Done"); load(); onChange?.(); }
      catch (e: any) { toast.error(e.message); }
    };
    if (action === "dismiss") return go();
    confirmAction(action === "suspend_user" ? "Suspend account?" : "Remove content?", "This takes effect immediately.", "Confirm", go);
  };
  return (
    <>
      {flagged.length > 0 && (
        <Card>
          <Text style={styles.section}>Auto-flagged accounts ({flagged.length})</Text>
          {flagged.map((u) => (
            <View key={u.id} style={styles.item}>
              <Text style={styles.title}>{u.display_name} {u.status === "suspended" ? "· suspended" : ""}</Text>
              <Text style={styles.meta}>3+ reports from different people this week</Text>
              {u.status === "suspended" && <View style={styles.row}><Btn label="Unsuspend" tone="plain" onPress={async () => { await api(`/admin/users/${u.id}/unsuspend`, { method: "POST" }); load(); }} /></View>}
            </View>
          ))}
        </Card>
      )}
      <Card>
        <Text style={styles.section}>Reports queue ({rows.length})</Text>
        {rows.length === 0 ? <Text style={styles.empty}>No open reports.</Text> : rows.map((r) => (
          <View key={r.id} style={styles.item} testID={`report-${r.id}`}>
            <Text style={styles.kind}>{r.target_type} · {String(r.reason).replace(/_/g, " ")}</Text>
            <Text style={styles.title} numberOfLines={2}>{r.target_label || r.target_id}</Text>
            <Text style={styles.meta}>by {r.reporter_name}{r.details ? ` · “${r.details}”` : ""}</Text>
            <View style={styles.row}>
              <Btn label="Dismiss" tone="plain" onPress={() => act(r, "dismiss")} testID={`report-dismiss-${r.id}`} />
              {r.target_type !== "user" && <Btn label="Remove" tone="danger" onPress={() => act(r, "remove_content")} testID={`report-remove-${r.id}`} />}
              <Btn label="Suspend" tone="danger" onPress={() => act(r, "suspend_user")} testID={`report-suspend-${r.id}`} />
            </View>
          </View>
        ))}
      </Card>
    </>
  );
}

export function AdminMeetupSpots() {
  const [insts, setInsts] = useState<any[]>([]);
  const [inst, setInst] = useState("");
  const [spots, setSpots] = useState<any[]>([]);
  const [name, setName] = useState("");
  useEffect(() => { api("/institutions?limit=30").then((r) => { setInsts(r); if (r[0]) setInst(r[0].id); }).catch(() => {}); }, []);
  const load = useCallback(() => { if (inst) api(`/admin/meetup-spots?institution_id=${inst}`).then(setSpots).catch(() => {}); }, [inst]);
  useEffect(() => { load(); }, [load]);
  const add = async () => {
    if (name.trim().length < 2) return;
    try { await api("/admin/meetup-spots", { method: "POST", body: JSON.stringify({ institution_id: inst, name: name.trim(), description: "" }) }); setName(""); load(); }
    catch (e: any) { toast.error(e.message); }
  };
  const del = async (s: any) => {
    if (s.default) return toast.error("Add a custom spot first to edit the defaults");
    await api(`/admin/meetup-spots/${s.id}`, { method: "DELETE" }); load();
  };
  return (
    <Card>
      <Text style={styles.section}>Campus meetup spots</Text>
      <View style={[styles.row, { flexWrap: "wrap" }]}>
        {insts.slice(0, 12).map((i) => <Chip key={i.id} label={i.name.length > 22 ? `${i.name.slice(0, 22)}…` : i.name} active={inst === i.id} onPress={() => setInst(i.id)} />)}
      </View>
      {spots.map((s) => (
        <View key={s.id} style={[styles.item, { flexDirection: "row", alignItems: "center" }]}>
          <Ionicons name="location" size={16} color={theme.colors.brandPrimary} />
          <Text style={[styles.title, { flex: 1, marginLeft: 8 }]}>{s.name}{s.default ? " (default)" : ""}</Text>
          {!s.default && <Pressable onPress={() => del(s)} hitSlop={10}><Ionicons name="trash-outline" size={18} color={theme.colors.error} /></Pressable>}
        </View>
      ))}
      <View style={styles.row}>
        <TextInput style={styles.input} placeholder="New spot name" placeholderTextColor={theme.colors.muted} value={name} onChangeText={setName} testID="spot-name" />
        <Btn label="Add" onPress={add} testID="spot-add" />
      </View>
    </Card>
  );
}

const styles = themed(() => ({
  section: { fontSize: 16, fontWeight: "800", marginBottom: theme.spacing.md, color: theme.colors.onSurface },
  item: { paddingVertical: theme.spacing.sm, borderTopWidth: 1, borderTopColor: theme.colors.border, gap: 2 },
  kind: { fontSize: 10, fontWeight: "800", letterSpacing: 1, color: theme.colors.warning, textTransform: "uppercase" },
  title: { fontSize: 14, fontWeight: "700", color: theme.colors.onSurface },
  meta: { fontSize: 12, color: theme.colors.onSurfaceSecondary },
  empty: { color: theme.colors.muted, fontSize: 13 },
  row: { flexDirection: "row", gap: theme.spacing.sm, marginTop: theme.spacing.sm, alignItems: "center" },
  btn: { flex: 1, height: 40, borderRadius: theme.radius.pill, alignItems: "center", justifyContent: "center", paddingHorizontal: 12 },
  btnText: { fontSize: 13, fontWeight: "700" },
  input: { flex: 1, height: 40, borderRadius: theme.radius.pill, paddingHorizontal: 14, backgroundColor: theme.colors.surfaceTertiary, color: theme.colors.onSurface },
}));

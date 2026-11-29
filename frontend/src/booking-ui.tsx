import { useEffect, useState } from "react";
import { View, Text, Pressable, ScrollView, TextInput, ActivityIndicator } from "react-native";
import Ionicons from "@react-native-vector-icons/ionicons";
import { theme, themed } from "./theme";
import { Sheet } from "./Sheet";
import { Button, Chip } from "./ui";
import { api } from "./api";
import { toast } from "./toast";
import { Image } from "expo-image";
import { fileUrl } from "./uploads";

/** Private dispute photos (signed, short-lived links from the server; only shown to the booking parties and admins). */
export function PhotoStrip({ urls, testID }: { urls?: string[]; testID?: string }) {
  if (!urls?.length) return null;
  return (
    <View style={{ flexDirection: "row", flexWrap: "wrap", gap: 8, marginTop: 8 }} testID={testID}>
      {urls.map((u, i) => (
        <Image key={i} source={{ uri: fileUrl(u) }} style={{ width: 72, height: 72, borderRadius: 10, backgroundColor: theme.colors.surfaceTertiary }} contentFit="cover" testID={`${testID}-${i}`} />
      ))}
    </View>
  );
}
export const money = (c: number) => (c === 0 ? "Free" : `${c < 0 ? "-" : ""}$${(Math.abs(c) / 100).toFixed(2)}`);
const DOW = ["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"];
const fmtDay = (iso: string) => {
  const d = new Date(`${iso}T12:00:00`);
  return { dow: d.toLocaleDateString("en-CA", { weekday: "short" }), day: d.getDate(), mon: d.toLocaleDateString("en-CA", { month: "short" }) };
};
export const fmtDate = (isoDay?: string) => {
  if (!isoDay) return "";
  const d = fmtDay(isoDay);
  return `${d.dow} ${d.mon} ${d.day}`;
};
export const fmtSlot = (s?: string) => {
  if (!s) return "";
  const [date, time] = s.split("T");
  const d = fmtDay(date);
  const [h, m] = (time || "00:00").split(":").map(Number);
  const hh = ((h + 11) % 12) + 1;
  return `${d.dow} ${d.mon} ${d.day} · ${hh}:${String(m).padStart(2, "0")} ${h < 12 ? "AM" : "PM"}`;
};
export const fmtTime = (t?: string) => {
  if (!t) return "";
  const d = new Date(t.endsWith("Z") || t.includes("+") ? t : `${t}Z`);
  return d.toLocaleString("en-CA", { month: "short", day: "numeric", hour: "numeric", minute: "2-digit" });
};

/* ---------------------------------------------------------------- time slots */
export function SlotPicker({ listingId, value, onChange }: { listingId: string; value: string; onChange: (s: string) => void }) {
  const [data, setData] = useState<any>(null);
  const [day, setDay] = useState(0);
  useEffect(() => {
    api(`/listings/${listingId}/slots`).then((d) => {
      setData(d);
      setDay(Math.max(0, (d.days || []).findIndex((x: any) => x.slots.some((s: any) => s.available)))); // open on the first day with a free time
    }).catch(() => setData({ mode: "open", days: [] }));
  }, [listingId]);
  if (!data) return <ActivityIndicator color={theme.colors.brandPrimary} />;
  if (data.mode !== "slots") return null;
  if (!data.days.length) return <Text style={styles.muted}>No open times in the next two weeks. Message the provider to arrange a time.</Text>;
  const cur = data.days[Math.min(day, data.days.length - 1)];
  return (
    <View style={{ gap: theme.spacing.md }} testID="slot-picker">
      <ScrollView horizontal showsHorizontalScrollIndicator={false} contentContainerStyle={{ gap: theme.spacing.sm }}>
        {data.days.map((d: any, i: number) => {
          const f = fmtDay(d.date); const active = i === day;
          const open = d.slots.some((s: any) => s.available);
          return (
            <Pressable key={d.date} onPress={() => setDay(i)} style={[styles.dayChip, active && styles.dayActive, !open && { opacity: 0.4 }]} testID={`slot-day-${d.date}`}>
              <Text style={[styles.dayDow, active && styles.onBrand]}>{f.dow}</Text>
              <Text style={[styles.dayNum, active && styles.onBrand]}>{f.day}</Text>
            </Pressable>
          );
        })}
      </ScrollView>
      <View style={styles.grid}>
        {cur.slots.map((s: any) => {
          const active = value === s.at;
          return (
            <Pressable key={s.at} disabled={!s.available} onPress={() => onChange(s.at)} testID={`slot-${s.at}`}
              style={[styles.timeChip, active && styles.dayActive, !s.available && styles.timeTaken]}>
              <Text style={[styles.timeText, active && styles.onBrand, !s.available && { textDecorationLine: "line-through", color: theme.colors.muted }]}>
                {fmtSlot(s.at).split(" · ")[1]}
              </Text>
            </Pressable>
          );
        })}
      </View>
    </View>
  );
}

/* ---------------------------------------------------------------- rental dates */
const iso = (d: Date) => `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, "0")}-${String(d.getDate()).padStart(2, "0")}`;
export function RentalDatePicker({ listingId, start, end, onChange }: { listingId: string; start: string; end: string; onChange: (s: string, e: string) => void }) {
  const [booked, setBooked] = useState<{ start: string; end: string }[]>([]);
  useEffect(() => { api(`/listings/${listingId}/slots`).then((r) => setBooked(r.booked_ranges || [])).catch(() => {}); }, [listingId]);
  const days = Array.from({ length: 30 }, (_, i) => { const d = new Date(); d.setDate(d.getDate() + i); return iso(d); });
  const isBooked = (d: string) => booked.some((r) => r.start <= d && r.end >= d);
  const tap = (d: string) => {
    if (!start || (start && end) || d < start) return onChange(d, "");
    if (days.some((x) => x > start && x <= d && isBooked(x))) return toast.error("Those dates overlap an existing rental");
    onChange(start, d);
  };
  return (
    <View style={{ gap: theme.spacing.sm }} testID="rental-picker">
      <Text style={styles.muted}>{!start ? "Tap a start date" : !end ? "Now tap an end date" : `${fmtDay(start).mon} ${fmtDay(start).day} → ${fmtDay(end).mon} ${fmtDay(end).day}`}</Text>
      <View style={styles.grid}>
        {days.map((d) => {
          const f = fmtDay(d); const taken = isBooked(d);
          const inRange = start && (d === start || (end && d >= start && d <= end));
          return (
            <Pressable key={d} disabled={taken} onPress={() => tap(d)} testID={`rental-day-${d}`}
              style={[styles.dateCell, inRange && styles.dayActive, taken && styles.timeTaken]}>
              <Text style={[styles.dayDow, inRange && styles.onBrand]}>{f.dow}</Text>
              <Text style={[styles.dayNum, inRange && styles.onBrand, taken && { color: theme.colors.muted }]}>{f.day}</Text>
            </Pressable>
          );
        })}
      </View>
    </View>
  );
}

/* ---------------------------------------------------------------- tips */
export function TipPicker({ base, value, onChange }: { base: number; value: number; onChange: (c: number) => void }) {
  const [custom, setCustom] = useState("");
  const pcts = [0, 10, 15, 20];
  return (
    <View style={{ gap: theme.spacing.sm }} testID="tip-picker">
      <View style={styles.chips}>
        {pcts.map((p) => {
          const c = Math.round((base * p) / 100);
          return <Chip key={p} label={p === 0 ? "No tip" : `${p}% · ${money(c)}`} active={!custom && value === c} onPress={() => { setCustom(""); onChange(c); }} testID={`tip-${p}`} />;
        })}
      </View>
      <TextInput style={styles.input} placeholder="Custom tip ($)" placeholderTextColor={theme.colors.muted} keyboardType="decimal-pad"
        value={custom} testID="tip-custom"
        onChangeText={(t) => { setCustom(t); const n = Math.round(parseFloat(t || "0") * 100); onChange(Number.isFinite(n) && n > 0 ? Math.min(n, 50000) : 0); }} />
      <Text style={styles.muted}>100% of your tip goes to the provider.</Text>
    </View>
  );
}

/* ---------------------------------------------------------------- protection badge */
export function ProtectionBadge({ b }: { b: any }) {
  const map: Record<string, { icon: any; text: string; color: string }> = {
    none: { icon: "shield-outline", text: "Protected — you'll only pay through uRezource", color: theme.colors.brandPrimary },
    held: { icon: "shield-checkmark", text: b.release_at ? `Held by uRezource · releasing ${fmtTime(b.release_at)}` : "Held by uRezource until the booking is complete", color: theme.colors.brandPrimary },
    releasing: { icon: "time", text: "Releasing to the provider…", color: theme.colors.brandPrimary },
    disputed: { icon: "alert-circle", text: "On hold — a problem was reported and is being reviewed", color: theme.colors.warning },
    paid_out: { icon: "checkmark-circle", text: `Paid out to ${b.provider_name}`, color: theme.colors.success },
    refunded: { icon: "return-down-back", text: "Refunded to the customer", color: theme.colors.onSurfaceSecondary },
  };
  const m = map[b.payout_status || "none"] || map.none;
  return (
    <View style={[styles.badge, { borderColor: m.color }]} testID="protection-badge">
      <Ionicons name={m.icon} size={20} color={m.color} />
      <View style={{ flex: 1 }}>
        <Text style={[styles.badgeTitle, { color: m.color }]}>uRezource Payment Protection</Text>
        <Text style={styles.badgeText} testID="protection-status">{m.text}</Text>
      </View>
    </View>
  );
}

/* ---------------------------------------------------------------- timeline */
const STEP_LABEL: Record<string, string> = {
  requested: "Requested", accepted: "Accepted", paid: "Paid · held by uRezource", on_my_way: "On the way", started: "In progress",
  picked_up: "Picked up", completed: "Completed", confirmed_by_customer: "Confirmed by customer", paid_out: "Paid out",
  declined: "Declined", cancelled: "Cancelled", refunded: "Refunded", disputed: "Problem reported", dispute_resolved: "Dispute resolved",
  tip: "Tip added", card_dispute: "Card dispute opened",
};
const STEP_ICON: Record<string, any> = {
  requested: "paper-plane", accepted: "thumbs-up", paid: "card", on_my_way: "walk", started: "play", picked_up: "cube",
  completed: "flag", confirmed_by_customer: "checkmark-done", paid_out: "cash", declined: "close-circle", cancelled: "close-circle",
  refunded: "return-down-back", disputed: "alert-circle", dispute_resolved: "hammer", tip: "heart", card_dispute: "alert-circle",
};

export function Timeline({ b }: { b: any }) {
  const done: any[] = b.timeline || [{ step: "requested", at: b.created_at }];
  const doneSteps = new Set(done.map((s) => s.step));
  const ended = ["cancelled", "declined"].includes(b.status) || b.payout_status === "paid_out" || b.payout_status === "refunded";
  const noCharge = doneSteps.has("paid") && b.payout_status === "none"; // free or sample booking: nothing held, nothing to pay out
  const pending = ended ? [] : ["accepted", "paid", b.listing_type === "rental" ? "picked_up" : "started", "completed", "paid_out"].filter((s) => !doneSteps.has(s) && !(noCharge && s === "paid_out"));
  const rows = [...done.map((s) => ({ ...s, done: true })), ...pending.map((s) => ({ step: s, done: false }))];
  return (
    <View testID="booking-timeline">
      {rows.map((s, i) => {
        const current = s.done && i === done.length - 1;
        const color = !s.done ? theme.colors.muted : ["disputed", "card_dispute", "declined", "cancelled"].includes(s.step) ? theme.colors.warning : theme.colors.brandPrimary;
        return (
          <View key={`${s.step}-${i}`} style={styles.tlRow} testID={`timeline-${s.step}`}>
            <View style={{ alignItems: "center" }}>
              <View style={[styles.tlDot, { borderColor: color, backgroundColor: current ? color : "transparent" }]}>
                <Ionicons name={STEP_ICON[s.step] || "ellipse"} size={14} color={current ? theme.colors.onBrandPrimary : color} />
              </View>
              {i < rows.length - 1 && <View style={[styles.tlLine, { backgroundColor: s.done ? theme.colors.brandPrimary : theme.colors.border }]} />}
            </View>
            <View style={{ flex: 1, paddingBottom: theme.spacing.md }}>
              <Text style={[styles.tlLabel, !s.done && { color: theme.colors.muted, fontWeight: "500" }]}>{s.step === "paid" && noCharge ? (b.reviewer_demo ? "Paid" : "Confirmed") : STEP_LABEL[s.step] || s.step}{s.step === "tip" && s.amount_cents ? ` · ${money(s.amount_cents)}` : ""}</Text>
              {s.done && s.at ? <Text style={styles.tlTime}>{fmtTime(s.at)}</Text> : null}
            </View>
          </View>
        );
      })}
    </View>
  );
}

/* ---------------------------------------------------------------- dispute */
const DISPUTE_REASONS = [
  { key: "no_show", label: "Didn't show up" }, { key: "not_as_described", label: "Not as described" },
  { key: "poor_quality", label: "Poor quality" }, { key: "safety", label: "Safety concern" }, { key: "other", label: "Other" },
];
export function DisputeSheet({ visible, onClose, bookingId, onDone }: { visible: boolean; onClose: () => void; bookingId: string; onDone: () => void }) {
  const [reason, setReason] = useState("");
  const [note, setNote] = useState("");
  const [busy, setBusy] = useState(false);
  const submit = async () => {
    if (!reason) return toast.error("Pick a reason");
    setBusy(true);
    try {
      await api(`/bookings/${bookingId}/dispute`, { method: "POST", body: JSON.stringify({ reason, note }) });
      toast.success("Problem reported — payment is on hold while we review"); onClose(); onDone();
    } catch (e: any) { toast.error(e.message); } finally { setBusy(false); }
  };
  return (
    <Sheet visible={visible} onClose={onClose} title="Report a problem" testID="dispute-sheet">
      <Text style={styles.muted}>The payment stays on hold until our team reviews it. We&apos;ll update you both.</Text>
      <View style={styles.chips}>
        {DISPUTE_REASONS.map((r) => <Chip key={r.key} label={r.label} active={reason === r.key} onPress={() => setReason(r.key)} testID={`dispute-reason-${r.key}`} />)}
      </View>
      <TextInput style={[styles.input, { minHeight: 90, textAlignVertical: "top" }]} multiline placeholder="What happened?" placeholderTextColor={theme.colors.muted}
        value={note} onChangeText={setNote} maxLength={2000} testID="dispute-note" />
      <Button title="Submit & hold payment" onPress={submit} loading={busy} testID="dispute-submit" />
    </Sheet>
  );
}

/* ---------------------------------------------------------------- meetup spots */
export function MeetupSpotsSheet({ visible, onClose, onPick }: { visible: boolean; onClose: () => void; onPick: (s: any) => void }) {
  const [spots, setSpots] = useState<any[] | null>(null);
  useEffect(() => { if (visible && !spots) api("/meetup-spots").then(setSpots).catch(() => setSpots([])); }, [visible, spots]);
  return (
    <Sheet visible={visible} onClose={onClose} title="Suggest a safe spot" testID="meetup-sheet">
      <Text style={styles.muted}>Busy, public places on your campus.</Text>
      {!spots ? <ActivityIndicator color={theme.colors.brandPrimary} /> : spots.map((s) => (
        <Pressable key={s.id} onPress={() => onPick(s)} style={styles.spot} testID={`meetup-spot-${s.id}`}>
          <Ionicons name="location" size={20} color={theme.colors.brandPrimary} />
          <View style={{ flex: 1 }}>
            <Text style={styles.spotName}>{s.name}</Text>
            {s.description ? <Text style={styles.muted}>{s.description}</Text> : null}
          </View>
          <Ionicons name="send" size={16} color={theme.colors.muted} />
        </Pressable>
      ))}
    </Sheet>
  );
}

/* ---------------------------------------------------------------- weekly availability editor */
export function AvailabilityEditor({ value, onChange }: { value: any; onChange: (v: any) => void }) {
  const v = value || { days: [], start: "10:00", end: "18:00", slot_minutes: 60 };
  const toggle = (d: number) => onChange({ ...v, days: v.days.includes(d) ? v.days.filter((x: number) => x !== d) : [...v.days, d].sort() });
  const hours = ["08:00", "09:00", "10:00", "11:00", "12:00", "13:00", "14:00", "15:00", "16:00", "17:00", "18:00", "19:00", "20:00", "21:00"];
  return (
    <View style={{ gap: theme.spacing.sm }} testID="availability-editor">
      <View style={styles.chips}>{DOW.map((d, i) => <Chip key={d} label={d} active={v.days.includes(i)} onPress={() => toggle(i)} testID={`avail-day-${i}`} />)}</View>
      <Text style={styles.muted}>From</Text>
      <ScrollView horizontal showsHorizontalScrollIndicator={false} contentContainerStyle={{ gap: 6 }}>
        {hours.map((h) => <Chip key={h} label={h} active={v.start === h} onPress={() => onChange({ ...v, start: h })} testID={`avail-start-${h}`} />)}
      </ScrollView>
      <Text style={styles.muted}>Until</Text>
      <ScrollView horizontal showsHorizontalScrollIndicator={false} contentContainerStyle={{ gap: 6 }}>
        {hours.filter((h) => h > v.start).map((h) => <Chip key={h} label={h} active={v.end === h} onPress={() => onChange({ ...v, end: h })} testID={`avail-end-${h}`} />)}
      </ScrollView>
      <Text style={styles.muted}>Session length</Text>
      <View style={styles.chips}>{[30, 60, 90, 120].map((m) => <Chip key={m} label={`${m} min`} active={v.slot_minutes === m} onPress={() => onChange({ ...v, slot_minutes: m })} testID={`avail-len-${m}`} />)}</View>
    </View>
  );
}

const styles = themed(() => ({
  muted: { color: theme.colors.onSurfaceSecondary, fontSize: 13 },
  chips: { flexDirection: "row", flexWrap: "wrap", gap: theme.spacing.sm },
  grid: { flexDirection: "row", flexWrap: "wrap", gap: theme.spacing.sm },
  dayChip: { width: 56, height: 64, borderRadius: theme.radius.md, alignItems: "center", justifyContent: "center", backgroundColor: theme.colors.surfaceTertiary, borderWidth: 1, borderColor: theme.colors.border },
  dateCell: { width: 48, height: 54, borderRadius: theme.radius.sm, alignItems: "center", justifyContent: "center", backgroundColor: theme.colors.surfaceTertiary, borderWidth: 1, borderColor: theme.colors.border },
  dayActive: { backgroundColor: theme.colors.brandPrimary, borderColor: theme.colors.brandPrimary },
  dayDow: { fontSize: 11, color: theme.colors.onSurfaceSecondary, fontWeight: "600" },
  dayNum: { fontSize: 18, color: theme.colors.onSurface, fontWeight: "800" },
  onBrand: { color: theme.colors.onBrandPrimary },
  timeChip: { minWidth: 92, height: 44, borderRadius: theme.radius.pill, alignItems: "center", justifyContent: "center", backgroundColor: theme.colors.surfaceTertiary, borderWidth: 1, borderColor: theme.colors.border, paddingHorizontal: 12 },
  timeTaken: { opacity: 0.45 },
  timeText: { fontWeight: "700", color: theme.colors.onSurface },
  input: { borderWidth: 1, borderColor: theme.colors.border, borderRadius: theme.radius.md, padding: theme.spacing.md, color: theme.colors.onSurface, backgroundColor: theme.colors.surfaceTertiary },
  badge: { flexDirection: "row", gap: theme.spacing.md, alignItems: "center", padding: theme.spacing.md, borderRadius: theme.radius.md, borderWidth: 1, backgroundColor: theme.colors.brandTertiary },
  badgeTitle: { fontWeight: "800", fontSize: 13 },
  badgeText: { color: theme.colors.onSurface, fontSize: 13, marginTop: 2 },
  tlRow: { flexDirection: "row", gap: theme.spacing.md },
  tlDot: { width: 28, height: 28, borderRadius: 14, borderWidth: 2, alignItems: "center", justifyContent: "center" },
  tlLine: { width: 2, flex: 1, minHeight: 14 },
  tlLabel: { fontWeight: "700", color: theme.colors.onSurface, fontSize: 14, marginTop: 4 },
  tlTime: { color: theme.colors.onSurfaceSecondary, fontSize: 12 },
  spot: { flexDirection: "row", gap: theme.spacing.md, alignItems: "center", padding: theme.spacing.md, borderRadius: theme.radius.md, backgroundColor: theme.colors.surfaceTertiary, minHeight: 56 },
  spotName: { fontWeight: "700", color: theme.colors.onSurface },
}));

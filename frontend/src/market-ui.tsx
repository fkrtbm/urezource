import { useEffect, useState } from "react";
import { View, Text, Pressable, TextInput, ScrollView } from "react-native";
import { useRouter } from "expo-router";
import { Image } from "expo-image";
import Ionicons from "@react-native-vector-icons/ionicons";
import { theme, themed } from "./theme";
import { api } from "./api";
import { fileUrl } from "./uploads";
import { money } from "./booking-ui";
import { Chip } from "./ui";

/* ---------------------------------------------------------------- reply-time badge */
export function replyLabel(min?: number | null): string | null {
  if (min === null || min === undefined) return null;
  if (min < 60) return "Usually replies within an hour";
  if (min < 24 * 60) { const h = Math.ceil(min / 60); return `Usually replies within ${h} hour${h > 1 ? "s" : ""}`; }
  const d = Math.ceil(min / (24 * 60));
  return `Usually replies within ${d} day${d > 1 ? "s" : ""}`;
}

export function ReplyBadge({ minutes }: { minutes?: number | null }) {
  const label = replyLabel(minutes);
  if (!label) return null;
  const fast = (minutes as number) < 180;
  return (
    <View style={[styles.reply, fast && { backgroundColor: theme.colors.brandTertiary }]} testID="reply-badge">
      <Ionicons name={fast ? "flash" : "time-outline"} size={14} color={fast ? theme.colors.brandPrimary : theme.colors.onSurfaceSecondary} />
      <Text style={[styles.replyText, fast && { color: theme.colors.onBrandTertiary }]}>{label}</Text>
    </View>
  );
}

/* ---------------------------------------------------------------- earnings preview (mirrors backend fees.py) */
/** What the buyer pays on top of the price (mirrors backend fees.v4_fees). */
export function buyerFees(price: number, ltype?: string) {
  const service = price > 0 ? Math.round((price * 300) / 10000) : 0;
  const protection = ltype === "rental" && price > 0 ? 150 : 0;
  return { service, protection, total: price + service + protection };
}
const RATE_BPS: Record<string, number> = { guide: 2000, service: 1800, rental: 1500 };
export function estimateNet(price: number, ltype = "service", pro = false) {
  const bps = pro ? 800 : RATE_BPS[ltype] ?? 1800;
  const buyer = Math.round((price * Math.min(300, bps)) / 10000);
  const seller = Math.round((price * bps) / 10000) - buyer;
  return { pct: (bps - Math.min(300, bps)) / 100, buyerPays: price + buyer, net: Math.max(0, price - seller) };
}
export function EarnPreview({ cents, ltype = "service" }: { cents: number; ltype?: string }) {
  const router = useRouter();
  if (!cents) return null;
  const e = estimateNet(cents, ltype);
  return (
    <Pressable onPress={() => router.push("/(app)/fees" as any)} testID="earn-preview">
      <Text style={styles.earn}>Buyers pay {money(e.buyerPays)} (incl. 3% service fee) · you&apos;ll earn <Text style={{ color: theme.colors.success, fontWeight: "800" }}>{money(e.net)}</Text> after the {e.pct}% uRezource seller fee. <Text style={{ textDecorationLine: "underline" }}>How fees work</Text></Text>
    </Pressable>
  );
}

/* ---------------------------------------------------------------- packages */
const TIER_LABEL: Record<string, string> = { basic: "Basic", standard: "Standard", premium: "Premium" };

export function PackagePicker({ packages, value, onChange }: { packages: any[]; value: string; onChange: (t: string) => void }) {
  return (
    <View style={{ gap: theme.spacing.sm }} testID="package-picker">
      {packages.map((p) => {
        const active = value === p.tier;
        return (
          <Pressable key={p.tier} onPress={() => onChange(p.tier)} style={[styles.pkg, active && styles.pkgActive]} testID={`package-${p.tier}`}>
            <View style={{ flex: 1, gap: 2 }}>
              <Text style={styles.pkgTier}>{TIER_LABEL[p.tier]}</Text>
              <Text style={styles.pkgName}>{p.name}</Text>
              {p.description ? <Text style={styles.pkgDesc}>{p.description}</Text> : null}
            </View>
            <View style={{ alignItems: "flex-end", gap: 6 }}>
              <Text style={styles.pkgPrice}>{money(p.price_cents)}</Text>
              <Ionicons name={active ? "radio-button-on" : "radio-button-off"} size={20} color={active ? theme.colors.brandPrimary : theme.colors.muted} />
            </View>
          </Pressable>
        );
      })}
    </View>
  );
}

export function PackagesEditor({ value, onChange }: { value: any[]; onChange: (v: any[]) => void }) {
  const tiers = ["basic", "standard", "premium"];
  const get = (t: string) => value.find((p) => p.tier === t);
  const set = (t: string, patch: any) => {
    const cur = get(t) || { tier: t, name: "", price_cents: 0, description: "" };
    const next = { ...cur, ...patch };
    onChange(tiers.map((x) => (x === t ? next : get(x))).filter(Boolean));
  };
  const remove = (t: string) => onChange(value.filter((p) => p.tier !== t));
  return (
    <View style={{ gap: theme.spacing.sm }} testID="packages-editor">
      {tiers.map((t) => {
        const p = get(t);
        if (!p) return <Chip key={t} label={`+ Add ${TIER_LABEL[t]} package`} onPress={() => set(t, {})} testID={`add-package-${t}`} />;
        return (
          <View key={t} style={styles.pkgEdit}>
            <View style={{ flexDirection: "row", justifyContent: "space-between", alignItems: "center" }}>
              <Text style={styles.pkgTier}>{TIER_LABEL[t]}</Text>
              <Pressable onPress={() => remove(t)} hitSlop={10} testID={`remove-package-${t}`}><Ionicons name="close-circle" size={20} color={theme.colors.muted} /></Pressable>
            </View>
            <TextInput style={styles.input} placeholder="Package name (e.g. 1-hour session)" placeholderTextColor={theme.colors.muted} value={p.name}
              onChangeText={(v) => set(t, { name: v })} maxLength={40} testID={`package-name-${t}`} />
            <TextInput style={styles.input} placeholder="Price ($)" placeholderTextColor={theme.colors.muted} keyboardType="decimal-pad"
              defaultValue={p.price_cents ? String(p.price_cents / 100) : ""} onChangeText={(v) => set(t, { price_cents: Math.round(parseFloat(v || "0") * 100) || 0 })} testID={`package-price-${t}`} />
            <EarnPreview cents={p.price_cents} />
            <TextInput style={styles.input} placeholder="What's included" placeholderTextColor={theme.colors.muted} value={p.description}
              onChangeText={(v) => set(t, { description: v })} maxLength={300} testID={`package-desc-${t}`} />
          </View>
        );
      })}
    </View>
  );
}

/* ---------------------------------------------------------------- questionnaire */
export function QuestionsEditor({ value, onChange }: { value: string[]; onChange: (v: string[]) => void }) {
  return (
    <View style={{ gap: theme.spacing.sm }} testID="questions-editor">
      {value.map((q, i) => (
        <View key={i} style={{ flexDirection: "row", gap: 8, alignItems: "center" }}>
          <TextInput style={[styles.input, { flex: 1 }]} placeholder={`Question ${i + 1}`} placeholderTextColor={theme.colors.muted} value={q}
            onChangeText={(v) => onChange(value.map((x, j) => (j === i ? v : x)))} maxLength={150} testID={`question-input-${i}`} />
          <Pressable onPress={() => onChange(value.filter((_, j) => j !== i))} hitSlop={10} testID={`question-remove-${i}`}><Ionicons name="close-circle" size={20} color={theme.colors.muted} /></Pressable>
        </View>
      ))}
      {value.length < 5 && <Chip label="+ Add a question" onPress={() => onChange([...value, ""])} testID="add-question" />}
    </View>
  );
}

export function QuestionsForm({ questions, answers, onChange }: { questions: string[]; answers: string[]; onChange: (a: string[]) => void }) {
  return (
    <View style={{ gap: theme.spacing.sm }} testID="questions-form">
      <Text style={styles.qHead}>A few questions from the provider</Text>
      {questions.map((q, i) => (
        <View key={i} style={{ gap: 4 }}>
          <Text style={styles.qText}>{q}</Text>
          <TextInput style={styles.input} placeholder="Your answer" placeholderTextColor={theme.colors.muted} value={answers[i] || ""}
            onChangeText={(v) => { const n = [...answers]; n[i] = v; onChange(n); }} maxLength={500} testID={`answer-input-${i}`} />
        </View>
      ))}
    </View>
  );
}

/* ---------------------------------------------------------------- similar listings */
export function SimilarListings({ listingId }: { listingId: string }) {
  const router = useRouter();
  const [rows, setRows] = useState<any[]>([]);
  useEffect(() => { api(`/listings/${listingId}/similar`).then(setRows).catch(() => setRows([])); }, [listingId]);
  if (!rows.length) return null;
  return (
    <View style={{ gap: theme.spacing.sm }} testID="similar-listings">
      <Text style={styles.section}>Similar listings</Text>
      <ScrollView horizontal showsHorizontalScrollIndicator={false} contentContainerStyle={{ gap: theme.spacing.md }}>
        {rows.map((l) => (
          <Pressable key={l.id} style={styles.card} onPress={() => router.push(`/listing/${l.id}`)} testID={`similar-${l.id}`}>
            <View style={styles.thumb}>
              {l.photos?.[0] ? <Image source={{ uri: fileUrl(l.photos[0]) }} style={{ width: "100%", height: "100%" }} contentFit="cover" />
                : <Ionicons name={l.listing_type === "service" ? "briefcase" : l.listing_type === "rental" ? "cube" : "book"} size={32} color={theme.colors.brandPrimary} />}
            </View>
            <Text style={styles.cardTitle} numberOfLines={2}>{l.title}</Text>
            <Text style={styles.cardPrice}>{money(l.price_cents)}</Text>
            <Text style={styles.cardMeta} numberOfLines={1}>{l.provider_name}{l.provider_verified ? " ✓" : ""}</Text>
          </Pressable>
        ))}
      </ScrollView>
    </View>
  );
}

const styles = themed(() => ({
  reply: { flexDirection: "row", alignItems: "center", gap: 6, alignSelf: "flex-start", paddingHorizontal: 10, paddingVertical: 6, borderRadius: theme.radius.pill, backgroundColor: theme.colors.surfaceTertiary },
  replyText: { fontSize: 12, fontWeight: "700", color: theme.colors.onSurfaceSecondary },
  pkg: { flexDirection: "row", gap: theme.spacing.md, padding: theme.spacing.md, borderRadius: theme.radius.md, borderWidth: 1, borderColor: theme.colors.border, backgroundColor: theme.colors.surfaceSecondary, minHeight: 64 },
  pkgActive: { borderColor: theme.colors.brandPrimary, backgroundColor: theme.colors.brandTertiary },
  pkgTier: { fontSize: 11, fontWeight: "800", letterSpacing: 1, color: theme.colors.brandPrimary, textTransform: "uppercase" },
  pkgName: { fontSize: 15, fontWeight: "700", color: theme.colors.onSurface },
  pkgDesc: { fontSize: 13, color: theme.colors.onSurfaceSecondary },
  pkgPrice: { fontSize: 16, fontWeight: "800", color: theme.colors.onSurface },
  earn: { fontSize: 12, color: theme.colors.onSurfaceSecondary, lineHeight: 18 },
  pkgEdit: { gap: 8, padding: theme.spacing.md, borderRadius: theme.radius.md, borderWidth: 1, borderColor: theme.colors.border },
  input: { borderWidth: 1, borderColor: theme.colors.border, borderRadius: theme.radius.md, paddingHorizontal: theme.spacing.md, paddingVertical: 10, color: theme.colors.onSurface, backgroundColor: theme.colors.surfaceTertiary },
  qHead: { fontWeight: "800", color: theme.colors.onSurface, fontSize: 15 },
  qText: { color: theme.colors.onSurface, fontWeight: "600", fontSize: 14 },
  section: { fontSize: 18, fontWeight: "800", color: theme.colors.onSurface },
  card: { width: 160, gap: 4 },
  thumb: { width: 160, height: 110, borderRadius: theme.radius.md, overflow: "hidden", backgroundColor: theme.colors.surfaceTertiary, alignItems: "center", justifyContent: "center" },
  cardTitle: { fontSize: 14, fontWeight: "700", color: theme.colors.onSurface },
  cardPrice: { fontSize: 14, fontWeight: "800", color: theme.colors.brandPrimary },
  cardMeta: { fontSize: 12, color: theme.colors.onSurfaceSecondary },
}));

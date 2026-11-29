import { useEffect, useState } from "react";
import { View, Text, ActivityIndicator } from "react-native";
import { theme, themed } from "./theme";
import { api } from "./api";
const money = (c: number) => `$${(c / 100).toLocaleString("en-CA", { minimumFractionDigits: 2, maximumFractionDigits: 2 })}`;

function Stat({ label, value, testID }: { label: string; value: string; testID?: string }) {
  return (
    <View style={styles.stat}>
      <Text style={styles.statValue} testID={testID}>{value}</Text>
      <Text style={styles.statLabel}>{label}</Text>
    </View>
  );
}

/** Admin: how one promo code performed (paid bookings only). */
export function PromoReport({ promoId }: { promoId: string }) {
  const [r, setR] = useState<any>(null);
  const [err, setErr] = useState("");
  useEffect(() => { api(`/admin/promo-codes/${promoId}/report`).then(setR).catch((e) => setErr(e.message)); }, [promoId]);
  if (err) return <Text style={styles.empty}>{err}</Text>;
  if (!r) return <ActivityIndicator color={theme.colors.brandPrimary} style={{ marginVertical: theme.spacing.sm }} />;
  return (
    <View style={styles.box} testID={`promo-report-${promoId}`}>
      <View style={styles.grid}>
        <Stat label="Uses" value={String(r.uses)} testID="report-uses" />
        <Stat label="Students" value={String(r.students)} testID="report-students" />
        <Stat label="Discount given" value={money(r.discount_cents)} testID="report-discount" />
        <Stat label="Booking value" value={money(r.booking_cents)} testID="report-value" />
      </View>
      {r.uses ? <Text style={styles.meta}>Average booking {money(r.avg_booking_cents)}{r.refunded_uses ? ` · ${r.refunded_uses} later refunded` : ""}</Text> : null}
      {r.by_school.length ? <Text style={styles.sub}>By school</Text> : null}
      {r.by_school.map((s: any) => (
        <View key={s.school} style={styles.row}>
          <Text style={styles.rowText} numberOfLines={1}>{s.school}</Text>
          <Text style={styles.rowMeta}>{s.uses} · −{money(s.discount_cents)}</Text>
        </View>
      ))}
      {r.recent.length ? <Text style={styles.sub}>Recent</Text> : null}
      {r.recent.map((x: any) => (
        <View key={x.booking_id} style={styles.row}>
          <Text style={styles.rowText} numberOfLines={1}>{x.listing_title}</Text>
          <Text style={styles.rowMeta}>{x.paid_at ? new Date(x.paid_at).toLocaleDateString("en-CA", { month: "short", day: "numeric" }) : ""} · −{money(x.discount_cents)}</Text>
        </View>
      ))}
      {!r.uses ? <Text style={styles.empty} testID="report-empty">No paid bookings with this code yet.</Text> : null}
    </View>
  );
}

const styles = themed(() => ({
  box: { marginTop: theme.spacing.sm, padding: theme.spacing.md, borderRadius: theme.radius.md, backgroundColor: theme.colors.surfaceTertiary, gap: 6 },
  grid: { flexDirection: "row", flexWrap: "wrap", gap: theme.spacing.sm },
  stat: { flexBasis: "46%", flexGrow: 1 },
  statValue: { fontSize: 18, fontWeight: "800", color: theme.colors.onSurface },
  statLabel: { fontSize: 12, color: theme.colors.onSurfaceSecondary },
  sub: { fontSize: 13, fontWeight: "700", color: theme.colors.onSurface, marginTop: theme.spacing.sm },
  meta: { fontSize: 12, color: theme.colors.onSurfaceSecondary },
  row: { flexDirection: "row", justifyContent: "space-between", gap: theme.spacing.sm },
  rowText: { fontSize: 13, color: theme.colors.onSurface, flex: 1 },
  rowMeta: { fontSize: 13, color: theme.colors.onSurfaceSecondary },
  empty: { fontSize: 13, color: theme.colors.onSurfaceSecondary },
}));

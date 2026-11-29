import { useEffect, useState } from "react";
import { View, Text, ActivityIndicator } from "react-native";
import Ionicons from "@react-native-vector-icons/ionicons";
import { theme, themed } from "./theme";
import { api } from "./api";

const date = (d: string) => new Date(d).toLocaleDateString("en-CA", { month: "short", day: "numeric" });

function Metric({ label, during, before, testID }: { label: string; during: number; before: number; testID?: string }) {
  const up = during - before;
  return (
    <View style={styles.metric}>
      <Text style={styles.value} testID={testID}>{during}</Text>
      <Text style={styles.label}>{label}</Text>
      <Text style={[styles.delta, { color: up > 0 ? theme.colors.success : theme.colors.onSurfaceSecondary }]}>
        {up > 0 ? `+${up}` : up === 0 ? "same" : String(up)} vs before
      </Text>
    </View>
  );
}

/** Seller: what each boost did for this listing (during the boost vs the same number of days before). */
export function BoostResults({ listingId }: { listingId: string }) {
  const [r, setR] = useState<any>(null);
  useEffect(() => { api(`/listings/${listingId}/boost-results`).then(setR).catch(() => setR({ boosts: [] })); }, [listingId]);
  if (!r) return <ActivityIndicator color={theme.colors.brandPrimary} />;
  if (!r.boosts.length) return <Text style={styles.empty} testID={`boost-results-empty-${listingId}`}>No boosts yet. Boost this listing to see how many more students find it.</Text>;
  return (
    <View style={{ gap: theme.spacing.sm }} testID={`boost-results-${listingId}`}>
      {r.boosts.map((b: any) => (
        <View key={b.id} style={styles.box}>
          <View style={styles.head}>
            <Ionicons name="flash" size={14} color={theme.colors.onSurface} />
            <Text style={styles.title}>{date(b.started_at)} – {date(b.ends_at)}{b.active ? " · running now" : ""}</Text>
          </View>
          <View style={styles.row}>
            <Metric label="Views" during={b.during.views} before={b.before.views} testID="boost-views" />
            <Metric label="Saves" during={b.during.saves} before={b.before.saves} testID="boost-saves" />
            <Metric label="Requests" during={b.during.requests} before={b.before.requests} testID="boost-requests" />
          </View>
          <Text style={styles.note}>Compared with the {b.days} day{b.days === 1 ? "" : "s"} before the boost.{b.during.paid ? ` ${b.during.paid} paid booking${b.during.paid === 1 ? "" : "s"} during the boost.` : ""}</Text>
        </View>
      ))}
    </View>
  );
}

const styles = themed(() => ({
  box: { padding: theme.spacing.md, borderRadius: theme.radius.md, backgroundColor: theme.colors.surfaceTertiary, gap: theme.spacing.sm },
  head: { flexDirection: "row", alignItems: "center", gap: 6 },
  title: { fontSize: 13, fontWeight: "700", color: theme.colors.onSurface },
  row: { flexDirection: "row", gap: theme.spacing.sm },
  metric: { flex: 1 },
  value: { fontSize: 20, fontWeight: "800", color: theme.colors.onSurface },
  label: { fontSize: 12, color: theme.colors.onSurfaceSecondary },
  delta: { fontSize: 11, fontWeight: "700", marginTop: 2 },
  note: { fontSize: 12, color: theme.colors.onSurfaceSecondary },
  empty: { fontSize: 13, color: theme.colors.onSurfaceSecondary },
}));

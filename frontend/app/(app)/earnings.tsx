import { useCallback, useState } from "react";
import { View, Text, ScrollView, Pressable, RefreshControl, ActivityIndicator } from "react-native";
import { SafeAreaView } from "react-native-safe-area-context";
import { useFocusEffect, useRouter } from "expo-router";
import Ionicons from "@react-native-vector-icons/ionicons";

import { theme, themed } from "@/src/theme";
import { api } from "@/src/api";
import { money, fmtTime } from "@/src/booking-ui";

const STATUS: Record<string, { label: string; color: () => string }> = {
  held: { label: "Held", color: () => theme.colors.brandSecondary },
  releasing: { label: "Releasing", color: () => theme.colors.brandPrimary },
  disputed: { label: "On hold — dispute", color: () => theme.colors.warning },
  paid_out: { label: "Paid out", color: () => theme.colors.success },
  refunded: { label: "Refunded", color: () => theme.colors.muted },
};

function Tile({ icon, label, value, hint, testID, accent }: { icon: any; label: string; value: number; hint: string; testID: string; accent: string }) {
  return (
    <View style={styles.tile} testID={testID}>
      <View style={[styles.tileIcon, { backgroundColor: theme.colors.surfaceTertiary }]}><Ionicons name={icon} size={18} color={accent} /></View>
      <Text style={styles.tileLabel}>{label}</Text>
      <Text style={styles.tileValue} testID={`${testID}-value`}>{money(value).replace("Free", "$0.00")}</Text>
      <Text style={styles.tileHint}>{hint}</Text>
    </View>
  );
}

export default function Earnings() {
  const router = useRouter();
  const [data, setData] = useState<any>(null);
  const [refreshing, setRefreshing] = useState(false);
  const load = useCallback(() => { api("/earnings").then(setData).catch(() => setData({ error: true })).finally(() => setRefreshing(false)); }, []);
  useFocusEffect(useCallback(() => { load(); }, [load]));

  return (
    <SafeAreaView style={styles.safe} edges={["top"]} testID="earnings-screen">
      <View style={styles.header}>
        <Pressable onPress={() => router.back()} hitSlop={10} testID="earnings-back"><Ionicons name="chevron-back" size={24} color={theme.colors.onSurface} /></Pressable>
        <Text style={styles.title}>Earnings</Text>
        <View style={{ width: 24 }} />
      </View>
      {!data ? <ActivityIndicator color={theme.colors.brandPrimary} style={{ marginTop: 80 }} /> : (
        <ScrollView contentContainerStyle={{ padding: theme.spacing.lg, gap: theme.spacing.lg, paddingBottom: theme.spacing.xxxl }}
          refreshControl={<RefreshControl refreshing={refreshing} onRefresh={() => { setRefreshing(true); load(); }} tintColor={theme.colors.brandPrimary} />}>
          <View style={styles.hero}>
            <Text style={styles.heroLabel}>Lifetime earnings</Text>
            <Text style={styles.heroValue} testID="earnings-lifetime">{money(data.lifetime_cents || 0).replace("Free", "$0.00")}</Text>
            <Text style={styles.heroSub}>Your share after the platform fee, including tips. Payments are held by uRezource until each booking is complete.</Text>
          </View>

          <View style={styles.grid}>
            <Tile icon="lock-closed" label="Held" value={data.held_cents || 0} hint="Paid, waiting for completion" testID="earnings-held" accent={theme.colors.brandSecondary} />
            <Tile icon="calendar" label="Upcoming" value={data.upcoming_cents || 0} hint="Releasing within 3 days" testID="earnings-upcoming" accent={theme.colors.brandPrimary} />
            <Tile icon="checkmark-circle" label="Paid out" value={data.paid_out_cents || 0} hint="Sent to your payout account" testID="earnings-paid" accent={theme.colors.success} />
            <Tile icon="heart" label="Tips" value={data.tips_cents || 0} hint="100% yours" testID="earnings-tips" accent={theme.colors.error} />
          </View>

          {!data.stripe_connected && data.stripe_configured && (
            <Pressable style={styles.notice} onPress={() => router.push("/(app)/(tabs)/profile")} testID="earnings-connect">
              <Ionicons name="card" size={18} color={theme.colors.warning} />
              <Text style={styles.noticeText}>Set up payouts in your profile to receive your earnings.</Text>
            </Pressable>
          )}

          {data.upcoming?.length > 0 && (
            <View style={{ gap: theme.spacing.sm }}>
              <Text style={styles.section}>Upcoming payouts</Text>
              {data.upcoming.map((b: any) => (
                <Pressable key={b.id} style={styles.row} onPress={() => router.push(`/(app)/booking/${b.id}`)} testID={`earnings-upcoming-${b.id}`}>
                  <View style={{ flex: 1 }}>
                    <Text style={styles.rowTitle} numberOfLines={1}>{b.listing_title}</Text>
                    <Text style={styles.rowMeta}>Releases {fmtTime(b.release_at)}</Text>
                  </View>
                  <Text style={styles.rowAmount}>{money(b.share_cents)}</Text>
                </Pressable>
              ))}
            </View>
          )}

          <View style={{ gap: theme.spacing.sm }}>
            <Text style={styles.section}>Recent activity</Text>
            {!data.recent?.length ? <Text style={styles.empty}>No paid bookings yet. Your earnings will show up here.</Text> : data.recent.map((b: any) => {
              const st = STATUS[b.payout_status] || STATUS.held;
              return (
                <Pressable key={b.id} style={styles.row} onPress={() => router.push(`/(app)/booking/${b.id}`)} testID={`earnings-row-${b.id}`}>
                  <View style={{ flex: 1 }}>
                    <Text style={styles.rowTitle} numberOfLines={1}>{b.listing_title}</Text>
                    <Text style={styles.rowMeta}>{b.customer_name} · {fmtTime(b.paid_out_at || b.paid_at)}{b.tip_cents ? ` · tip ${money(b.tip_cents)}` : ""}</Text>
                  </View>
                  <View style={{ alignItems: "flex-end" }}>
                    <Text style={styles.rowAmount}>{money(b.payout_status === "paid_out" ? b.payout_cents ?? b.share_cents : b.share_cents)}</Text>
                    <Text style={[styles.rowStatus, { color: st.color() }]}>{st.label}</Text>
                  </View>
                </Pressable>
              );
            })}
          </View>
        </ScrollView>
      )}
    </SafeAreaView>
  );
}

const styles = themed(() => ({
  safe: { flex: 1, backgroundColor: theme.colors.surface },
  header: { flexDirection: "row", alignItems: "center", justifyContent: "space-between", padding: theme.spacing.lg, borderBottomWidth: 1, borderBottomColor: theme.colors.border },
  title: { fontSize: 18, fontWeight: "800", color: theme.colors.onSurface },
  hero: { padding: theme.spacing.xl, borderRadius: theme.radius.xl, backgroundColor: theme.colors.brandTertiary, gap: 4 },
  heroLabel: { color: theme.colors.onBrandTertiary, fontWeight: "700", fontSize: 13 },
  heroValue: { color: theme.colors.onSurface, fontWeight: "800", fontSize: 36, letterSpacing: -1 },
  heroSub: { color: theme.colors.onSurfaceSecondary, fontSize: 12, marginTop: 4 },
  grid: { flexDirection: "row", flexWrap: "wrap", gap: theme.spacing.md },
  tile: { flexBasis: "47%", flexGrow: 1, padding: theme.spacing.lg, borderRadius: theme.radius.lg, backgroundColor: theme.colors.surfaceSecondary, borderWidth: 1, borderColor: theme.colors.border, gap: 4 },
  tileIcon: { width: 34, height: 34, borderRadius: 17, alignItems: "center", justifyContent: "center", marginBottom: 4 },
  tileLabel: { color: theme.colors.onSurfaceSecondary, fontWeight: "700", fontSize: 13 },
  tileValue: { color: theme.colors.onSurface, fontWeight: "800", fontSize: 22 },
  tileHint: { color: theme.colors.muted, fontSize: 11 },
  notice: { flexDirection: "row", gap: theme.spacing.sm, alignItems: "center", padding: theme.spacing.md, borderRadius: theme.radius.md, backgroundColor: theme.colors.warningSoft, minHeight: 48 },
  noticeText: { flex: 1, color: theme.colors.onSurface, fontWeight: "600", fontSize: 13 },
  section: { fontSize: 17, fontWeight: "800", color: theme.colors.onSurface },
  empty: { color: theme.colors.onSurfaceSecondary },
  row: { flexDirection: "row", alignItems: "center", gap: theme.spacing.md, padding: theme.spacing.md, borderRadius: theme.radius.md, backgroundColor: theme.colors.surfaceSecondary, minHeight: 60 },
  rowTitle: { color: theme.colors.onSurface, fontWeight: "700" },
  rowMeta: { color: theme.colors.onSurfaceSecondary, fontSize: 12, marginTop: 2 },
  rowAmount: { color: theme.colors.onSurface, fontWeight: "800" },
  rowStatus: { fontSize: 11, fontWeight: "700", marginTop: 2 },
}));

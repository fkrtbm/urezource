import { View, Text, StyleSheet, FlatList, Pressable, ActivityIndicator, RefreshControl, Alert, Platform } from "react-native";
import { SafeAreaView } from "react-native-safe-area-context";
import { useFocusEffect, useRouter } from "expo-router";
import { useCallback, useState } from "react";
import Ionicons, { type IoniconsIconName } from "@react-native-vector-icons/ionicons";
import { Image } from "expo-image";

import { theme, themed } from "@/src/theme";
import { Button } from "@/src/ui";
import { api } from "@/src/api";
import { fileUrl } from "@/src/uploads";
import { toast } from "@/src/toast";
import { payInApp } from "@/src/stripePay";
import { BoostResults } from "@/src/BoostResults";

const money = (c: number) => c === 0 ? "Free" : `$${(c / 100).toFixed(0)}`;

const STATUS: Record<string, { label: string; color: string; icon: IoniconsIconName }> = {
  active: { label: "Live", color: theme.colors.success, icon: "checkmark-circle" },
  paused: { label: "Paused", color: theme.colors.warning, icon: "pause-circle" },
  held: { label: "In review", color: theme.colors.brandSecondary, icon: "time" },
  removed: { label: "Removed", color: theme.colors.error, icon: "close-circle" },
  pending_payouts: { label: "Waiting for payout setup", color: theme.colors.onSurface, icon: "card" },
};

export default function MyListings() {
  const router = useRouter();
  const [items, setItems] = useState<any[]>([]);
  const [loading, setLoading] = useState(true);
  const [refreshing, setRefreshing] = useState(false);
  const [busy, setBusy] = useState<string | null>(null);
  const [results, setResults] = useState<string | null>(null);

  const load = useCallback(async () => {
    try { setItems(await api("/my/listings")); }
    catch (e: any) { toast.error(e.message); }
    finally { setLoading(false); setRefreshing(false); }
  }, []);
  useFocusEffect(useCallback(() => { load(); }, [load]));

  const togglePause = async (l: any) => {
    setBusy(l.id);
    try {
      const u = await api(`/listings/${l.id}`, { method: "PATCH", body: JSON.stringify({ status: l.status === "paused" ? "active" : "paused" }) });
      setItems((p) => p.map((x) => x.id === l.id ? u : x));
      toast.success(u.status === "paused" ? "Listing paused — hidden from Explore" : "Listing is live again");
    } catch (e: any) { toast.error(e.message); }
    finally { setBusy(null); }
  };

  const boost = async (l: any) => {
    setBusy(l.id);
    try {
      const { status, data } = await payInApp({ sheetPath: `/listings/${l.id}/boost`, checkoutPath: `/listings/${l.id}/boost` });
      if (status === "cancelled") return;
      const s = await api(`/boosts/${data.boost_id}/sync`, { method: "POST" });
      if (s.status === "paid") { toast.success("Boosted for 7 days ⚡"); load(); }
      else if (status === "paid") toast.show("Payment received — your boost starts in a moment.");
      else toast.show("Finish paying on Stripe's secure page. Your boost starts as soon as it's paid.");
    } catch (e: any) { toast.error(e.message); }
    finally { setBusy(null); }
  };

  const remove = (l: any) => {
    const doIt = async () => {
      setBusy(l.id);
      try { await api(`/listings/${l.id}`, { method: "DELETE" }); setItems((p) => p.filter((x) => x.id !== l.id)); toast.success("Listing deleted"); }
      catch (e: any) { toast.error(e.message); }
      finally { setBusy(null); }
    };
    const msg = `Delete "${l.title}"? This can't be undone.`;
    if (Platform.OS === "web") { if (confirm(msg)) doIt(); return; }
    Alert.alert("Delete listing", msg, [{ text: "Cancel", style: "cancel" }, { text: "Delete", style: "destructive", onPress: doIt }]);
  };

  return (
    <SafeAreaView style={styles.safe} edges={["top"]} testID="my-listings-screen">
      <View style={styles.header}>
        <Pressable onPress={() => router.back()} hitSlop={10} testID="my-listings-back"><Ionicons name="chevron-back" size={24} color={theme.colors.onSurface} /></Pressable>
        <Text style={styles.title}>My Listings</Text>
        <Pressable onPress={() => router.push("/(app)/create-listing")} hitSlop={10} testID="my-listings-add"><Ionicons name="add-circle" size={26} color={theme.colors.brandPrimary} /></Pressable>
      </View>
      {loading ? <ActivityIndicator color={theme.colors.brandPrimary} style={{ marginTop: theme.spacing.xl }} /> : (
        <FlatList
          data={items}
          keyExtractor={(x) => x.id}
          contentContainerStyle={{ padding: theme.spacing.lg, gap: theme.spacing.md, paddingBottom: 60 }}
          refreshControl={<RefreshControl refreshing={refreshing} onRefresh={() => { setRefreshing(true); load(); }} tintColor={theme.colors.brandPrimary} />}
          ListEmptyComponent={
            <View style={styles.empty}>
              <Ionicons name="storefront-outline" size={56} color={theme.colors.brandPrimary} />
              <Text style={styles.emptyTitle}>Nothing listed yet</Text>
              <Text style={styles.emptySub}>Offer a service, rent out gear or share notes — it takes a minute.</Text>
              <Button title="Create a listing" onPress={() => router.push("/(app)/create-listing")} style={{ marginTop: theme.spacing.sm }} />
            </View>
          }
          renderItem={({ item }) => {
            const st = STATUS[item.status] || STATUS.active;
            return (
              <View style={styles.card} testID={`my-listing-${item.id}`}>
                <Pressable onPress={() => router.push(`/listing/${item.id}`)} style={{ flexDirection: "row", gap: theme.spacing.md }}>
                  <View style={styles.thumb}>
                    {item.photos?.[0] ? <Image source={{ uri: fileUrl(item.photos[0]) }} style={StyleSheet.absoluteFill} contentFit="cover" />
                      : <Ionicons name={item.listing_type === "service" ? "briefcase" : item.listing_type === "rental" ? "cube" : "book"} size={26} color={theme.colors.brandPrimary} />}
                  </View>
                  <View style={{ flex: 1, gap: 2 }}>
                    <Text style={styles.name} numberOfLines={2}>{item.title}</Text>
                    <Text style={styles.meta}>{money(item.price_cents)} · {item.rating_count} reviews</Text>
                    <View style={{ flexDirection: "row", alignItems: "center", gap: 4, marginTop: 2 }}>
                      <Ionicons name={st.icon} size={14} color={st.color} />
                      <Text style={[styles.status, { color: st.color }]}>{st.label}</Text>
                    </View>
                  </View>
                </Pressable>
                {item.status === "held" && <Text style={styles.heldNote}>Our safety check flagged this for a quick human review. It&apos;ll go live once approved.</Text>}
                {item.status === "pending_payouts" && (
                  <Pressable onPress={() => router.push("/(app)/(tabs)/profile")} testID={`setup-payouts-${item.id}`}>
                    <Text style={styles.heldNote}>Only you can see this. It goes live once you add your bank details in Profile → Get paid.</Text>
                  </Pressable>
                )}
                {(item.status === "active" || item.boosted_until) && (
                  <Pressable onPress={() => setResults(results === item.id ? null : item.id)} style={styles.resultsBtn} testID={`boost-results-btn-${item.id}`}>
                    <Ionicons name="stats-chart" size={14} color={theme.colors.onSurface} />
                    <Text style={styles.resultsText}>{results === item.id ? "Hide boost results" : "Boost results"}</Text>
                  </Pressable>
                )}
                {results === item.id ? <BoostResults listingId={item.id} /> : null}
                {item.status === "active" && (
                  <Pressable onPress={() => boost(item)} disabled={busy === item.id} style={styles.boostBtn} testID={`boost-${item.id}`}>
                    <Ionicons name="flash" size={16} color={theme.colors.brandSecondary} />
                    <Text style={styles.boostText}>
                      {item.boosted_until && new Date(item.boosted_until) > new Date()
                        ? `Boosted until ${new Date(item.boosted_until).toLocaleDateString("en-CA", { month: "short", day: "numeric" })} · add 7 days for $2.99`
                        : "Boost to the top for 7 days · $2.99"}
                    </Text>
                  </Pressable>
                )}
                <View style={styles.actions}>
                  <Pressable onPress={() => router.push({ pathname: "/(app)/create-listing", params: { id: item.id } } as any)} style={styles.actionBtn} testID={`edit-${item.id}`}>
                    <Ionicons name="create-outline" size={18} color={theme.colors.onSurface} /><Text style={styles.actionText}>Edit</Text>
                  </Pressable>
                  {item.status !== "held" && item.status !== "removed" && item.status !== "pending_payouts" && (
                    <Pressable onPress={() => togglePause(item)} disabled={busy === item.id} style={styles.actionBtn} testID={`pause-${item.id}`}>
                      <Ionicons name={item.status === "paused" ? "play-outline" : "pause-outline"} size={18} color={theme.colors.onSurface} />
                      <Text style={styles.actionText}>{item.status === "paused" ? "Resume" : "Pause"}</Text>
                    </Pressable>
                  )}
                  <Pressable onPress={() => remove(item)} disabled={busy === item.id} style={styles.actionBtn} testID={`delete-${item.id}`}>
                    <Ionicons name="trash-outline" size={18} color={theme.colors.error} /><Text style={[styles.actionText, { color: theme.colors.error }]}>Delete</Text>
                  </Pressable>
                </View>
              </View>
            );
          }}
        />
      )}
    </SafeAreaView>
  );
}

const styles = themed(() => ({
  safe: { flex: 1, backgroundColor: theme.colors.surface },
  header: { flexDirection: "row", alignItems: "center", justifyContent: "space-between", padding: theme.spacing.lg, borderBottomWidth: 1, borderBottomColor: theme.colors.border },
  title: { fontSize: 18, fontWeight: "800", color: theme.colors.onSurface },
  card: { backgroundColor: theme.colors.surfaceSecondary, borderRadius: theme.radius.lg, borderWidth: 1, borderColor: theme.colors.border, padding: theme.spacing.md, gap: theme.spacing.md },
  thumb: { width: 72, height: 72, borderRadius: theme.radius.md, backgroundColor: theme.colors.brandTertiary, alignItems: "center", justifyContent: "center", overflow: "hidden" },
  name: { fontSize: 15, fontWeight: "700", color: theme.colors.onSurface },
  meta: { fontSize: 12, color: theme.colors.onSurfaceSecondary },
  status: { fontSize: 12, fontWeight: "700" },
  heldNote: { fontSize: 12, color: theme.colors.brandSecondary, lineHeight: 17 },
  resultsBtn: { flexDirection: "row", alignItems: "center", gap: 6, minHeight: 44, alignSelf: "flex-start" },
  resultsText: { fontSize: 13, fontWeight: "700", color: theme.colors.onSurface, textDecorationLine: "underline" },
  boostBtn: { flexDirection: "row", alignItems: "center", gap: 6, minHeight: 44, paddingHorizontal: theme.spacing.md, borderRadius: theme.radius.pill, borderWidth: 1, borderColor: theme.colors.brandSecondary },
  boostText: { fontSize: 13, fontWeight: "700", color: theme.colors.onSurface, flex: 1 },
  actions: { flexDirection: "row", gap: theme.spacing.sm, borderTopWidth: 1, borderTopColor: theme.colors.border, paddingTop: theme.spacing.md },
  actionBtn: { flex: 1, height: 40, borderRadius: theme.radius.pill, backgroundColor: theme.colors.surfaceTertiary, flexDirection: "row", alignItems: "center", justifyContent: "center", gap: 6 },
  actionText: { fontSize: 13, fontWeight: "700", color: theme.colors.onSurface },
  empty: { alignItems: "center", padding: theme.spacing.xl, gap: theme.spacing.sm, marginTop: theme.spacing.xxl },
  emptyTitle: { fontSize: 20, fontWeight: "700", color: theme.colors.onSurface },
  emptySub: { fontSize: 14, color: theme.colors.onSurfaceSecondary, textAlign: "center", lineHeight: 20 },
}));

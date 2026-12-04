import { View, Text, FlatList, Pressable, ActivityIndicator, RefreshControl } from "react-native";
import { SafeAreaView } from "react-native-safe-area-context";
import { useCallback, useState } from "react";
import { useFocusEffect, useRouter } from "expo-router";
import Ionicons from "@react-native-vector-icons/ionicons";

import { theme, themed } from "@/src/theme";
import { Chip } from "@/src/ui";
import { api } from "@/src/api";
import { toast } from "@/src/toast";

const money = (c: number) => !c ? "Free" : `$${(c / 100).toFixed(2)}`;
// What the customer pays on top of the price (older bookings used one platform fee).
const fee = (b: any) => (b.fee_model === "v4" ? (b.buyer_fee_cents || 0) + (b.protection_cents || 0) : b.fee_model === "v2" ? 0 : b.platform_fee_cents || 0);

export default function Bookings() {
  const [role, setRole] = useState<"customer" | "provider">("customer");
  const [items, setItems] = useState<any[]>([]);
  const [loading, setLoading] = useState(true);
  const [refreshing, setRefreshing] = useState(false);
  const router = useRouter();

  const load = useCallback(async () => {
    try { setItems(await api(`/bookings?role=${role}`)); }
    catch (e: any) { toast.error(e.message); }
    finally { setLoading(false); setRefreshing(false); }
  }, [role]);
  useFocusEffect(useCallback(() => { setLoading(true); load(); }, [load]));

  return (
    <SafeAreaView style={styles.safe} edges={["top"]} testID="bookings-screen">
      <View style={styles.header}>
        <Text style={styles.h1}>Bookings</Text>
        <View style={{ flexDirection: "row", gap: theme.spacing.sm, marginTop: theme.spacing.md }}>
          <Chip label="As Customer" active={role === "customer"} onPress={() => setRole("customer")} testID="role-customer" />
          <Chip label="As Provider" active={role === "provider"} onPress={() => setRole("provider")} testID="role-provider" />
        </View>
      </View>

      {loading ? <ActivityIndicator color={theme.colors.brandPrimary} style={{ marginTop: theme.spacing.xl }} /> :
        <FlatList
          data={items}
          keyExtractor={(x) => x.id}
          contentContainerStyle={{ padding: theme.spacing.lg, gap: theme.spacing.md, paddingBottom: 180 }}
          refreshControl={<RefreshControl refreshing={refreshing} onRefresh={() => { setRefreshing(true); load(); }} tintColor={theme.colors.brandPrimary} />}
          ListEmptyComponent={
            <View style={styles.empty} testID="bookings-empty">
              <Ionicons name="calendar-outline" size={60} color={theme.colors.brandPrimary} />
              <Text style={styles.emptyTitle}>No bookings yet</Text>
              <Text style={styles.emptySub}>{role === "customer" ? "Browse listings to book a service." : "Your provider bookings will show here."}</Text>
            </View>
          }
          renderItem={({ item }) => (
            <Pressable testID={`booking-${item.id}`} onPress={() => router.push(`/(app)/booking/${item.id}`)} style={styles.card}>
              <View style={{ flex: 1, gap: 4 }}>
                <Text style={styles.title}>{item.listing_title}</Text>
                <Text style={styles.meta}>{role === "customer" ? item.provider_name : item.customer_name}</Text>
                <View style={{ flexDirection: "row", gap: theme.spacing.sm, marginTop: 6 }}>
                  <View style={[styles.pill, { backgroundColor: statusColor(item.status).bg }]}>
                    <Text style={[styles.pillText, { color: statusColor(item.status).fg }]}>{item.status.toUpperCase()}</Text>
                  </View>
                  <View style={[styles.pill, { backgroundColor: item.payment_status === "paid" ? theme.colors.brandTertiary : theme.colors.surfaceTertiary }]}>
                    <Text style={[styles.pillText, { color: item.payment_status === "paid" ? theme.colors.brandPrimary : item.payment_status === "refunded" ? theme.colors.warning : theme.colors.onSurfaceSecondary }]}>{item.payment_status.toUpperCase()}</Text>
                  </View>
                </View>
              </View>
              <View style={{ alignItems: "flex-end" }}>
                <Text style={styles.price}>{money(item.amount_cents)}</Text>
                {role === "customer" && fee(item) > 0 ? <Text style={styles.fee}>fee {money(fee(item))}</Text> : null}
              </View>
            </Pressable>
          )}
        />
      }
    </SafeAreaView>
  );
}

function statusColor(s: string) {
  switch (s) {
    case "pending": return { bg: theme.colors.warningSoft, fg: theme.colors.warning };
    case "accepted": case "confirmed": case "in_progress": case "completed": case "reviewed": return { bg: theme.colors.brandTertiary, fg: theme.colors.brandPrimary };
    case "cancelled": case "declined": return { bg: theme.colors.errorSoft, fg: theme.colors.error };
    default: return { bg: theme.colors.surfaceTertiary, fg: theme.colors.onSurfaceSecondary };
  }
}

const styles = themed(() => ({
  safe: { flex: 1, backgroundColor: theme.colors.surface },
  header: { padding: theme.spacing.lg },
  h1: { fontSize: 28, fontWeight: "800", color: theme.colors.onSurface, letterSpacing: -0.5 },
  card: { flexDirection: "row", padding: theme.spacing.lg, backgroundColor: theme.colors.surfaceSecondary, borderRadius: theme.radius.lg, borderWidth: 1, borderColor: theme.colors.border, gap: theme.spacing.md },
  title: { fontSize: 15, fontWeight: "700", color: theme.colors.onSurface },
  meta: { fontSize: 13, color: theme.colors.onSurfaceSecondary },
  pill: { paddingHorizontal: 10, paddingVertical: 3, borderRadius: theme.radius.pill },
  pillText: { fontSize: 10, fontWeight: "700" },
  price: { fontSize: 17, fontWeight: "800", color: theme.colors.onSurface },
  fee: { fontSize: 11, color: theme.colors.muted, marginTop: 2 },
  empty: { alignItems: "center", padding: theme.spacing.xl, gap: theme.spacing.md, marginTop: theme.spacing.xxl },
  emptyTitle: { fontSize: 20, fontWeight: "700", color: theme.colors.onSurface },
  emptySub: { fontSize: 14, color: theme.colors.onSurfaceSecondary, textAlign: "center" },
}));

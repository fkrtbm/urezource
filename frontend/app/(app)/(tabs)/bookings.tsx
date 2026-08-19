import { View, Text, StyleSheet, FlatList, Pressable, ActivityIndicator } from "react-native";
import { SafeAreaView } from "react-native-safe-area-context";
import { useCallback, useState } from "react";
import { useFocusEffect, useRouter } from "expo-router";
import { Ionicons } from "@expo/vector-icons";

import { theme } from "@/src/theme";
import { Chip } from "@/src/ui";
import { api } from "@/src/api";

const money = (c: number) => c === 0 ? "Free" : `$${(c / 100).toFixed(2)}`;

export default function Bookings() {
  const [role, setRole] = useState<"customer" | "provider">("customer");
  const [items, setItems] = useState<any[]>([]);
  const [loading, setLoading] = useState(true);
  const router = useRouter();

  useFocusEffect(useCallback(() => {
    setLoading(true);
    api(`/bookings?role=${role}`).then((d) => { setItems(d); setLoading(false); });
  }, [role]));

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
          contentContainerStyle={{ padding: theme.spacing.lg, gap: theme.spacing.md, paddingBottom: theme.spacing.xxxl }}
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
                  <View style={[styles.pill, { backgroundColor: item.payment_status === "paid" ? "#DEE8DD" : theme.colors.surfaceSecondary }]}>
                    <Text style={[styles.pillText, { color: item.payment_status === "paid" ? theme.colors.brand : theme.colors.onSurfaceSecondary }]}>{item.payment_status.toUpperCase()}</Text>
                  </View>
                </View>
              </View>
              <View style={{ alignItems: "flex-end" }}>
                <Text style={styles.price}>{money(item.amount_cents)}</Text>
                <Text style={styles.fee}>fee {money(item.platform_fee_cents)}</Text>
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
    case "pending": return { bg: "#FFF1D6", fg: "#8B6A1F" };
    case "confirmed": return { bg: "#DEE8DD", fg: theme.colors.brand };
    case "completed": case "reviewed": return { bg: "#DEE8DD", fg: theme.colors.brand };
    case "cancelled": return { bg: "#FADCDC", fg: theme.colors.error };
    default: return { bg: theme.colors.surfaceSecondary, fg: theme.colors.onSurfaceSecondary };
  }
}

const styles = StyleSheet.create({
  safe: { flex: 1, backgroundColor: theme.colors.surface },
  header: { padding: theme.spacing.lg },
  h1: { fontSize: 28, fontWeight: "800", color: theme.colors.onSurface, letterSpacing: -0.5 },
  card: { flexDirection: "row", padding: theme.spacing.lg, backgroundColor: theme.colors.surface, borderRadius: theme.radius.lg, borderWidth: 1, borderColor: theme.colors.border, gap: theme.spacing.md },
  title: { fontSize: 15, fontWeight: "700", color: theme.colors.onSurface },
  meta: { fontSize: 13, color: theme.colors.onSurfaceSecondary },
  pill: { paddingHorizontal: 10, paddingVertical: 3, borderRadius: theme.radius.pill },
  pillText: { fontSize: 10, fontWeight: "700" },
  price: { fontSize: 17, fontWeight: "800", color: theme.colors.onSurface },
  fee: { fontSize: 11, color: theme.colors.muted, marginTop: 2 },
  empty: { alignItems: "center", padding: theme.spacing.xl, gap: theme.spacing.md, marginTop: theme.spacing.xxl },
  emptyTitle: { fontSize: 20, fontWeight: "700", color: theme.colors.onSurface },
  emptySub: { fontSize: 14, color: theme.colors.onSurfaceSecondary, textAlign: "center" },
});

import { useCallback, useState } from "react";
import { View, Text, FlatList, Pressable, RefreshControl } from "react-native";
import { SafeAreaView } from "react-native-safe-area-context";
import { useFocusEffect, useRouter } from "expo-router";
import Ionicons from "@react-native-vector-icons/ionicons";

import { theme, themed } from "@/src/theme";
import { Chip } from "@/src/ui";
import { api, authStore } from "@/src/api";
import { OfferCard } from "@/src/offers";

export default function Offers() {
  const router = useRouter();
  const [role, setRole] = useState<"buyer" | "seller">("buyer");
  const [rows, setRows] = useState<any[]>([]);
  const [uid, setUid] = useState("");
  const [refreshing, setRefreshing] = useState(false);

  const load = useCallback(async () => {
    const me = await authStore.getUser(); setUid(me?.id || "");
    try { setRows(await api(`/offers?role=${role}`)); } finally { setRefreshing(false); }
  }, [role]);
  useFocusEffect(useCallback(() => { load(); }, [load]));

  return (
    <SafeAreaView style={styles.safe} edges={["top"]} testID="offers-screen">
      <View style={styles.header}>
        <Pressable onPress={() => router.back()} hitSlop={10} testID="offers-back"><Ionicons name="chevron-back" size={24} color={theme.colors.onSurface} /></Pressable>
        <Text style={styles.title}>Offers</Text>
        <View style={{ width: 24 }} />
      </View>
      <View style={styles.tabs}>
        <Chip label="Sent" active={role === "buyer"} onPress={() => setRole("buyer")} testID="offers-tab-sent" />
        <Chip label="Received" active={role === "seller"} onPress={() => setRole("seller")} testID="offers-tab-received" />
      </View>
      <FlatList
        data={rows}
        keyExtractor={(o) => o.id}
        contentContainerStyle={{ padding: theme.spacing.lg, gap: theme.spacing.md, paddingBottom: theme.spacing.xxxl }}
        refreshControl={<RefreshControl refreshing={refreshing} onRefresh={() => { setRefreshing(true); load(); }} tintColor={theme.colors.brandPrimary} />}
        ListEmptyComponent={<Text style={styles.empty}>{role === "buyer" ? "No offers sent yet. Tap “Make an offer” on any paid listing." : "No offers received yet."}</Text>}
        renderItem={({ item }) => (
          <OfferCard o={item} uid={uid} onChange={load} onBook={(o) => router.push(`/listing/${o.listing_id}`)} />
        )}
      />
    </SafeAreaView>
  );
}

const styles = themed(() => ({
  safe: { flex: 1, backgroundColor: theme.colors.surface },
  header: { flexDirection: "row", alignItems: "center", justifyContent: "space-between", padding: theme.spacing.lg, borderBottomWidth: 1, borderBottomColor: theme.colors.border },
  title: { fontSize: 18, fontWeight: "800", color: theme.colors.onSurface },
  tabs: { flexDirection: "row", gap: theme.spacing.sm, paddingHorizontal: theme.spacing.lg, paddingTop: theme.spacing.md },
  empty: { textAlign: "center", color: theme.colors.onSurfaceSecondary, marginTop: theme.spacing.xxl },
}));

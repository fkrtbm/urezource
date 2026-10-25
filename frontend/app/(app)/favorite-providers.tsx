import { useCallback, useState } from "react";
import { View, Text, FlatList, Pressable, ActivityIndicator } from "react-native";
import { SafeAreaView } from "react-native-safe-area-context";
import { useFocusEffect, useRouter } from "expo-router";
import Ionicons from "@react-native-vector-icons/ionicons";

import { theme, themed } from "@/src/theme";
import { api } from "@/src/api";
import { money } from "@/src/booking-ui";
import { Button } from "@/src/ui";

export default function FavoriteProviders() {
  const router = useRouter();
  const [rows, setRows] = useState<any[] | null>(null);
  const [failed, setFailed] = useState(false);
  const load = useCallback(() => { setFailed(false); setRows(null); api("/favorites/providers").then(setRows).catch(() => setFailed(true)); }, []);
  useFocusEffect(load);
  return (
    <SafeAreaView style={styles.safe} edges={["top"]} testID="favorite-providers-screen">
      <View style={styles.header}>
        <Pressable onPress={() => router.back()} hitSlop={10} testID="favorites-back"><Ionicons name="chevron-back" size={24} color={theme.colors.onSurface} /></Pressable>
        <Text style={styles.title}>My favourite Rezourcers</Text>
        <View style={{ width: 24 }} />
      </View>
      {failed ? (
        <View style={{ alignItems: "center", gap: theme.spacing.md }}>
          <Text style={styles.empty} testID="favorites-error">Couldn&apos;t load your favourites. Check your connection and try again.</Text>
          <Button title="Retry" onPress={load} variant="secondary" testID="favorites-retry" />
        </View>
      )
        : !rows ? <ActivityIndicator color={theme.colors.brandPrimary} style={{ marginTop: 80 }} /> : (
      <FlatList data={rows} keyExtractor={(r) => r.provider.id} contentContainerStyle={{ padding: theme.spacing.lg, gap: theme.spacing.md }}
        ListEmptyComponent={<Text style={styles.empty}>Tap the heart on a provider&apos;s profile to save them here.</Text>}
        renderItem={({ item }) => (
          <Pressable style={styles.card} onPress={() => router.push(`/(app)/user/${item.provider.id}`)} testID={`fav-provider-${item.provider.id}`}>
            <View style={styles.row}>
              <View style={styles.avatar}><Text style={styles.avatarText}>{item.provider.display_name[0]}</Text></View>
              <View style={{ flex: 1 }}>
                <Text style={styles.name}>{item.provider.display_name}{item.provider.verified_school ? " ✓" : ""}</Text>
                {item.provider.offer ? <Text style={styles.meta} numberOfLines={1}>{item.provider.offer}</Text> : null}
              </View>
              <Ionicons name="heart" size={18} color={theme.colors.error} />
            </View>
            {item.latest.map((l: any) => (
              <Pressable key={l.id} onPress={() => router.push(`/listing/${l.id}`)} style={styles.listing} testID={`fav-listing-${l.id}`}>
                <Text style={styles.lTitle} numberOfLines={1}>{l.title}</Text><Text style={styles.lPrice}>{money(l.price_cents)}</Text>
              </Pressable>
            ))}
          </Pressable>
        )} />)}
    </SafeAreaView>
  );
}

const styles = themed(() => ({
  safe: { flex: 1, backgroundColor: theme.colors.surface },
  header: { flexDirection: "row", alignItems: "center", justifyContent: "space-between", padding: theme.spacing.lg, borderBottomWidth: 1, borderBottomColor: theme.colors.border },
  title: { fontSize: 18, fontWeight: "800", color: theme.colors.onSurface },
  empty: { textAlign: "center", color: theme.colors.onSurfaceSecondary, marginTop: theme.spacing.xxl },
  card: { padding: theme.spacing.md, borderRadius: theme.radius.lg, backgroundColor: theme.colors.surfaceSecondary, gap: theme.spacing.sm },
  row: { flexDirection: "row", alignItems: "center", gap: theme.spacing.md },
  avatar: { width: 44, height: 44, borderRadius: 22, backgroundColor: theme.colors.brandTertiary, alignItems: "center", justifyContent: "center" },
  avatarText: { color: theme.colors.onBrandTertiary, fontWeight: "800", fontSize: 18 },
  name: { fontWeight: "800", color: theme.colors.onSurface },
  meta: { color: theme.colors.onSurfaceSecondary, fontSize: 12 },
  listing: { flexDirection: "row", justifyContent: "space-between", alignItems: "center", minHeight: 44, borderTopWidth: 1, borderTopColor: theme.colors.border },
  lTitle: { flex: 1, color: theme.colors.onSurface },
  lPrice: { color: theme.colors.brandPrimary, fontWeight: "700" },
}));

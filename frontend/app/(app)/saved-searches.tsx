import { useCallback, useState } from "react";
import { View, Text, FlatList, Pressable } from "react-native";
import { SafeAreaView } from "react-native-safe-area-context";
import { useFocusEffect, useRouter } from "expo-router";
import Ionicons from "@react-native-vector-icons/ionicons";

import { theme, themed } from "@/src/theme";
import { api } from "@/src/api";
import { toast } from "@/src/toast";

const label = (s: any) => [s.q && `“${s.q}”`, s.listing_type && `${s.listing_type}s`, s.category_slug && s.category_slug.replace(/-/g, " ")].filter(Boolean).join(" · ");

export default function SavedSearches() {
  const router = useRouter();
  const [rows, setRows] = useState<any[]>([]);
  const load = useCallback(() => { api("/saved-searches").then(setRows).catch(() => {}); }, []);
  useFocusEffect(useCallback(() => { load(); }, [load]));
  const remove = async (id: string) => {
    setRows((p) => p.filter((x) => x.id !== id));
    try { await api(`/saved-searches/${id}`, { method: "DELETE" }); toast.success("Alert removed"); } catch (e: any) { toast.error(e.message); load(); }
  };
  return (
    <SafeAreaView style={styles.safe} edges={["top"]} testID="saved-searches-screen">
      <View style={styles.header}>
        <Pressable onPress={() => router.back()} hitSlop={10} testID="saved-searches-back"><Ionicons name="chevron-back" size={24} color={theme.colors.onSurface} /></Pressable>
        <Text style={styles.title}>Search alerts</Text>
        <View style={{ width: 24 }} />
      </View>
      <FlatList
        data={rows}
        keyExtractor={(s) => s.id}
        contentContainerStyle={{ padding: theme.spacing.lg, gap: theme.spacing.sm }}
        ListHeaderComponent={<Text style={styles.sub}>We&apos;ll notify you when a new listing matches one of these.</Text>}
        ListEmptyComponent={<Text style={styles.empty}>No saved searches yet. Search on Explore and tap the bell to save it.</Text>}
        renderItem={({ item }) => (
          <View style={styles.row} testID={`saved-search-${item.id}`}>
            <Ionicons name="notifications" size={18} color={theme.colors.brandPrimary} />
            <Text style={styles.label} numberOfLines={2}>{label(item) || "All listings"}</Text>
            <Pressable onPress={() => remove(item.id)} hitSlop={12} style={styles.del} testID={`saved-search-delete-${item.id}`}>
              <Ionicons name="trash-outline" size={18} color={theme.colors.error} />
            </Pressable>
          </View>
        )}
      />
    </SafeAreaView>
  );
}

const styles = themed(() => ({
  safe: { flex: 1, backgroundColor: theme.colors.surface },
  header: { flexDirection: "row", alignItems: "center", justifyContent: "space-between", padding: theme.spacing.lg, borderBottomWidth: 1, borderBottomColor: theme.colors.border },
  title: { fontSize: 18, fontWeight: "800", color: theme.colors.onSurface },
  sub: { color: theme.colors.onSurfaceSecondary, marginBottom: theme.spacing.sm },
  empty: { textAlign: "center", color: theme.colors.onSurfaceSecondary, marginTop: theme.spacing.xl },
  row: { flexDirection: "row", alignItems: "center", gap: theme.spacing.md, padding: theme.spacing.md, borderRadius: theme.radius.md, backgroundColor: theme.colors.surfaceSecondary, minHeight: 56 },
  label: { flex: 1, color: theme.colors.onSurface, fontWeight: "600", textTransform: "capitalize" },
  del: { width: 44, height: 44, alignItems: "center", justifyContent: "center" },
}));

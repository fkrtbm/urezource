import { View, Text, StyleSheet, FlatList, Pressable, ActivityIndicator, RefreshControl } from "react-native";
import { SafeAreaView } from "react-native-safe-area-context";
import { useFocusEffect, useRouter } from "expo-router";
import { useCallback, useState } from "react";
import Ionicons from "@react-native-vector-icons/ionicons";
import { Image } from "expo-image";

import { theme, themed } from "@/src/theme";
import { Chip } from "@/src/ui";
import { api } from "@/src/api";
import { fileUrl } from "@/src/uploads";
import { toast } from "@/src/toast";

const money = (c: number) => c === 0 ? "Free" : `$${(c / 100).toFixed(0)}`;

export default function Saved() {
  const router = useRouter();
  const [tab, setTab] = useState<"listings" | "guides">("listings");
  const [listings, setListings] = useState<any[]>([]);
  const [guides, setGuides] = useState<any[]>([]);
  const [loading, setLoading] = useState(true);
  const [refreshing, setRefreshing] = useState(false);

  const load = useCallback(async () => {
    try {
      const [f, b] = await Promise.all([api("/favorites"), api("/guides/bookmarks")]);
      setListings(f); setGuides(b.guides);
    } catch (e: any) { toast.error(e.message); }
    finally { setLoading(false); setRefreshing(false); }
  }, []);
  useFocusEffect(useCallback(() => { load(); }, [load]));

  const unsave = async (item: any) => {
    try {
      if (tab === "listings") { await api(`/favorites/${item.id}`, { method: "POST" }); setListings((p) => p.filter((x) => x.id !== item.id)); }
      else { await api(`/guides/${item.id}/bookmark`, { method: "POST" }); setGuides((p) => p.filter((x) => x.id !== item.id)); }
    } catch (e: any) { toast.error(e.message); }
  };

  const data = tab === "listings" ? listings : guides;
  return (
    <SafeAreaView style={styles.safe} edges={["top"]} testID="saved-screen">
      <View style={styles.header}>
        <Pressable onPress={() => router.back()} hitSlop={10} testID="saved-back"><Ionicons name="chevron-back" size={24} color={theme.colors.onSurface} /></Pressable>
        <Text style={styles.title}>Saved</Text>
        <View style={{ width: 24 }} />
      </View>
      <View style={{ flexDirection: "row", gap: theme.spacing.sm, paddingHorizontal: theme.spacing.lg, paddingVertical: theme.spacing.md }}>
        <Chip label={`Listings (${listings.length})`} active={tab === "listings"} onPress={() => setTab("listings")} testID="saved-tab-listings" />
        <Chip label={`Guides (${guides.length})`} active={tab === "guides"} onPress={() => setTab("guides")} testID="saved-tab-guides" />
      </View>
      {loading ? <ActivityIndicator color={theme.colors.brandPrimary} style={{ marginTop: theme.spacing.xl }} /> : (
        <FlatList
          data={data}
          keyExtractor={(x) => x.id}
          contentContainerStyle={{ padding: theme.spacing.lg, paddingTop: 0, gap: theme.spacing.sm, paddingBottom: 60 }}
          refreshControl={<RefreshControl refreshing={refreshing} onRefresh={() => { setRefreshing(true); load(); }} tintColor={theme.colors.brandPrimary} />}
          ListEmptyComponent={
            <View style={styles.empty}>
              <Ionicons name={tab === "listings" ? "heart-outline" : "bookmark-outline"} size={56} color={theme.colors.brandPrimary} />
              <Text style={styles.emptyTitle}>{tab === "listings" ? "No saved listings" : "No saved guides"}</Text>
              <Text style={styles.emptySub}>{tab === "listings" ? "Tap the heart on any listing to keep it here." : "Tap the bookmark on any guide to keep it here."}</Text>
            </View>
          }
          renderItem={({ item }) => (
            <Pressable onPress={() => router.push(tab === "listings" ? `/listing/${item.id}` : `/(app)/guide/${item.id}` as any)} style={styles.row} testID={`saved-${item.id}`}>
              <View style={styles.thumb}>
                {tab === "listings" && item.photos?.[0] ? <Image source={{ uri: fileUrl(item.photos[0]) }} style={StyleSheet.absoluteFill} contentFit="cover" />
                  : <Ionicons name={tab === "listings" ? "briefcase" : "book"} size={22} color={theme.colors.brandPrimary} />}
              </View>
              <View style={{ flex: 1, gap: 2 }}>
                <Text style={styles.name} numberOfLines={2}>{item.title}</Text>
                <Text style={styles.meta} numberOfLines={1}>
                  {tab === "listings" ? `${money(item.price_cents)} · ${item.provider_name}` : `${item.author_name}${item.co_authors?.length ? ` +${item.co_authors.length}` : ""} · ${item.views} views`}
                </Text>
              </View>
              <Pressable onPress={() => unsave(item)} hitSlop={10} testID={`unsave-${item.id}`}>
                <Ionicons name={tab === "listings" ? "heart" : "bookmark"} size={22} color={theme.colors.brandPrimary} />
              </Pressable>
            </Pressable>
          )}
        />
      )}
    </SafeAreaView>
  );
}

const styles = themed(() => ({
  safe: { flex: 1, backgroundColor: theme.colors.surface },
  header: { flexDirection: "row", alignItems: "center", justifyContent: "space-between", padding: theme.spacing.lg, borderBottomWidth: 1, borderBottomColor: theme.colors.border },
  title: { fontSize: 18, fontWeight: "800", color: theme.colors.onSurface },
  row: { flexDirection: "row", alignItems: "center", gap: theme.spacing.md, padding: theme.spacing.md, backgroundColor: theme.colors.surfaceSecondary, borderRadius: theme.radius.lg, borderWidth: 1, borderColor: theme.colors.border },
  thumb: { width: 56, height: 56, borderRadius: theme.radius.md, backgroundColor: theme.colors.brandTertiary, alignItems: "center", justifyContent: "center", overflow: "hidden" },
  name: { fontSize: 15, fontWeight: "700", color: theme.colors.onSurface },
  meta: { fontSize: 12, color: theme.colors.onSurfaceSecondary },
  empty: { alignItems: "center", padding: theme.spacing.xl, gap: theme.spacing.sm, marginTop: theme.spacing.xxl },
  emptyTitle: { fontSize: 20, fontWeight: "700", color: theme.colors.onSurface },
  emptySub: { fontSize: 14, color: theme.colors.onSurfaceSecondary, textAlign: "center", lineHeight: 20 },
}));

import { View, Text, StyleSheet, ScrollView, FlatList, Pressable, TextInput, ActivityIndicator, RefreshControl } from "react-native";
import { SafeAreaView } from "react-native-safe-area-context";
import { useRouter, useFocusEffect } from "expo-router";
import { useCallback, useEffect, useState } from "react";
import { Image } from "expo-image";
import Ionicons from "@react-native-vector-icons/ionicons";

import { theme, themed } from "@/src/theme";
import { Chip, Wordmark } from "@/src/ui";
import { toast } from "@/src/toast";
import { promptForPushAfterAction } from "@/src/push";
import { api, authStore } from "@/src/api";
import { fileUrl } from "@/src/uploads";
import { fmtSlot, fmtDate } from "@/src/booking-ui";
import { ProBadge, BoostedTag } from "@/src/pro";

const money = (cents: number, cur = "cad") => cents === 0 ? "Free" : `$${(cents / 100).toFixed(0)} ${cur.toUpperCase()}`;

export default function Explore() {
  const router = useRouter();
  const [q, setQ] = useState("");
  const [cat, setCat] = useState("");
  const [ltype, setLtype] = useState("");
  const [cats, setCats] = useState<any[]>([]);
  const [listings, setListings] = useState<any[]>([]);
  const [loading, setLoading] = useState(true);
  const [refreshing, setRefreshing] = useState(false);
  const [user, setUser] = useState<any>(null);
  const [unread, setUnread] = useState(0);
  const [rebook, setRebook] = useState<any[]>([]);
  const [reminders, setReminders] = useState<any[]>([]);

  useEffect(() => {
    authStore.getUser().then(setUser);
    api("/categories").then(setCats);
  }, []);

  // Poll unread notif count every 15s while screen is active
  useFocusEffect(useCallback(() => {
    let alive = true;
    const tick = async () => {
      try { const r = await api("/notifications/unread-count"); if (alive) setUnread(r.count || 0); } catch {}
    };
    tick();
    api("/rebook-suggestions").then((r) => { if (alive) setRebook(r); }).catch(() => {});
    api("/booking-reminders").then((r) => { if (alive) setReminders(r); }).catch(() => {});
    const t = setInterval(tick, 15000);
    return () => { alive = false; clearInterval(t); };
  }, []));

  const load = useCallback(async () => {
    try {
      const url = `/listings?q=${encodeURIComponent(q)}&category_slug=${cat}&listing_type=${ltype}&limit=60`;
      const data = await api(url);
      setListings(data);
    } finally { setLoading(false); setRefreshing(false); }
  }, [q, cat, ltype]);

  // Debounced while typing; also refreshes when coming back to the tab (e.g. after favouriting a seller).
  useFocusEffect(useCallback(() => { const t = setTimeout(load, 250); return () => clearTimeout(t); }, [load]));

  const saveSearch = async () => {
    try {
      await api("/saved-searches", { method: "POST", body: JSON.stringify({ q: q.trim(), category_slug: cat, listing_type: ltype }) });
      toast.success("Search saved — we'll alert you about new matches");
      promptForPushAfterAction("message");
    } catch (e: any) { toast.error(e.message); }
  };

  return (
    <SafeAreaView style={styles.safe} edges={["top"]} testID="explore-screen">
      <View style={styles.header}>
        <View style={{ flexDirection: "row", alignItems: "center", justifyContent: "space-between" }}>
          <Wordmark size={24} />
          <View style={{ flexDirection: "row", gap: theme.spacing.sm }}>
            <Pressable testID="leaderboard-btn" onPress={() => router.push("/(app)/leaderboard")} style={styles.iconBtn}>
              <Ionicons name="trophy" size={18} color={theme.colors.brandSecondary} />
            </Pressable>
            <Pressable testID="notifications-btn" onPress={() => router.push("/(app)/notifications")} style={styles.iconBtn}>
              <Ionicons name="notifications" size={18} color={theme.colors.onSurface} />
              {unread > 0 && (
                <View style={styles.notifBadge} testID="notif-badge">
                  <Text style={styles.badgeCount}>{unread > 9 ? "9+" : unread}</Text>
                </View>
              )}
            </Pressable>
            <Pressable testID="ai-search-btn" onPress={() => router.push("/(app)/ai-search")} style={styles.iconBtn}>
              <Ionicons name="sparkles" size={20} color={theme.colors.onSurface} />
            </Pressable>
          </View>
        </View>
        {user?.institution_name && (
          <View style={styles.badge}>
            <Ionicons name="school" size={12} color={theme.colors.onBrandTertiary} />
            <Text style={styles.badgeText}>{user.institution_name}</Text>
          </View>
        )}
        <View style={styles.searchRow}>
          <Ionicons name="search" size={18} color={theme.colors.muted} />
          <TextInput testID="explore-search" style={styles.searchInput} placeholder="What do you need today?" placeholderTextColor={theme.colors.muted} value={q} onChangeText={setQ} />
          {(q.trim() || cat || ltype) ? (
            <Pressable onPress={saveSearch} hitSlop={10} testID="save-search-btn" style={styles.saveSearch}>
              <Ionicons name="notifications-outline" size={18} color={theme.colors.brandPrimary} />
            </Pressable>
          ) : null}
        </View>
        <ScrollView horizontal showsHorizontalScrollIndicator={false} contentContainerStyle={styles.chipRow} style={{ flexGrow: 0 }}>
          <Chip label="All" active={!ltype && !cat} onPress={() => { setLtype(""); setCat(""); }} testID="chip-all" />
          <Chip label="Services" active={ltype === "service"} onPress={() => setLtype(ltype === "service" ? "" : "service")} testID="chip-service" />
          <Chip label="Rentals" active={ltype === "rental"} onPress={() => setLtype(ltype === "rental" ? "" : "rental")} testID="chip-rental" />
          {cats.map((c) => (
            <Chip key={c.slug} label={c.name} active={cat === c.slug} onPress={() => setCat(cat === c.slug ? "" : c.slug)} testID={`chip-${c.slug}`} />
          ))}
        </ScrollView>
      </View>

      {loading ? (
        <ActivityIndicator color={theme.colors.brandPrimary} style={{ marginTop: theme.spacing.xl }} />
      ) : listings.length === 0 ? (
        <View style={styles.emptyState} testID="explore-empty">
          <Ionicons name="leaf-outline" size={60} color={theme.colors.brandPrimary} />
          <Text style={styles.emptyTitle}>Nothing here yet</Text>
          <Text style={styles.emptySub}>Try clearing filters or check out guides.</Text>
        </View>
      ) : (
        <FlatList
          data={listings}
          keyExtractor={(x) => x.id}
          numColumns={2}
          columnWrapperStyle={{ gap: theme.spacing.md, paddingHorizontal: theme.spacing.lg }}
          contentContainerStyle={{ gap: theme.spacing.md, paddingTop: theme.spacing.md, paddingBottom: 180 }}
          refreshControl={<RefreshControl refreshing={refreshing} onRefresh={() => { setRefreshing(true); load(); }} tintColor={theme.colors.brandPrimary} />}
          ListHeaderComponent={<View style={{ gap: theme.spacing.md }}>
            {reminders.map((r) => (
              <Pressable key={r.id} style={styles.reminder} onPress={() => router.push(`/(app)/booking/${r.id}` as any)} testID={`reminder-${r.id}`}>
                <Ionicons name="alarm" size={22} color={theme.colors.brandPrimary} />
                <View style={{ flex: 1 }}>
                  <Text style={styles.cardTitle} numberOfLines={1}>{r.is_today ? "Today" : "Tomorrow"}: {r.title}</Text>
                  <Text style={styles.cardMeta} numberOfLines={2}>{r.scheduled_at ? fmtSlot(r.scheduled_at) : `Starts ${fmtDate(r.start_date)}`} · with {r.with_name}{r.location ? ` · ${r.location}` : ""}</Text>
                </View>
                <Ionicons name="chevron-forward" size={18} color={theme.colors.muted} />
              </Pressable>
            ))}
            {rebook.length && !q.trim() && !cat && !ltype ? (
            <View testID="rebook-row">
              <Text style={styles.rebookTitle}>Book again</Text>
              <ScrollView horizontal showsHorizontalScrollIndicator={false} contentContainerStyle={styles.rebookList}>
                {rebook.map((r) => (
                  <Pressable key={r.provider_id} style={styles.rebookCard} onPress={() => router.push(`/listing/${r.id}`)} testID={`rebook-${r.provider_id}`}>
                    <View style={styles.rebookImg}>
                      {r.photos?.[0] ? <Image source={{ uri: fileUrl(r.photos[0]) }} style={StyleSheet.absoluteFill} contentFit="cover" />
                        : <Ionicons name={r.listing_type === "service" ? "briefcase" : r.listing_type === "rental" ? "cube" : "book"} size={22} color={theme.colors.brandPrimary} />}
                    </View>
                    <View style={{ flex: 1 }}>
                      <Text style={styles.cardMeta} numberOfLines={1}>{r.provider_name}</Text>
                      <Text style={styles.cardTitle} numberOfLines={1}>{r.title}</Text>
                      <Text style={styles.cardMeta}>{money(r.price_cents, r.currency)}</Text>
                    </View>
                  </Pressable>
                ))}
              </ScrollView>
            </View>
            ) : null}
          </View>}
          renderItem={({ item, index }) => (
            <Pressable testID={`listing-card-${item.id}`} onPress={() => router.push(`/listing/${item.id}`)} style={[styles.card, { minHeight: 200 + (index % 3) * 40 }]}>
              <View style={styles.cardImg}>
                {item.photos?.[0] ? (
                  <Image source={{ uri: fileUrl(item.photos[0]) }} style={StyleSheet.absoluteFill} contentFit="cover" />
                ) : (
                  <Ionicons name={item.listing_type === "service" ? "briefcase" : item.listing_type === "rental" ? "cube" : "book"} size={40} color={theme.colors.brandPrimary} />
                )}
              </View>
              <View style={{ padding: theme.spacing.md, gap: 4 }}>
                <Text style={styles.cardTitle} numberOfLines={2}>{item.title}</Text>
                {item.is_boosted || item.provider_pro || item.from_favorite ? (
                  <View style={{ flexDirection: "row", gap: 4, flexWrap: "wrap" }}>
                    {item.is_boosted ? <BoostedTag testID={`boosted-${item.id}`} /> : null}
                    {item.provider_pro ? <ProBadge compact testID={`pro-${item.id}`} /> : null}
                    {item.from_favorite ? <Text style={styles.favTag} testID={`fav-seller-${item.id}`}>♥ Favourite seller</Text> : null}
                  </View>
                ) : null}
                <Text style={styles.cardMeta} numberOfLines={1}>{item.provider_name}</Text>
                {user?.institution_id && item.institution_id && item.institution_id !== user.institution_id ? (
                  <View style={styles.otherPill} testID={`other-campus-${item.id}`}>
                    <Text style={styles.otherPillText} numberOfLines={1}>Other campus{item.institution_name ? ` · ${item.institution_name}` : ""}</Text>
                  </View>
                ) : null}
                <Text style={styles.cardPrice}>{money(item.price_cents, item.currency)}</Text>
                {item.rating_count > 0 && (
                  <View style={{ flexDirection: "row", alignItems: "center", gap: 4 }}>
                    <Ionicons name="star" size={11} color={theme.colors.brandSecondary} />
                    <Text style={styles.cardRating}>{item.rating_avg.toFixed(1)} · {item.rating_count} reviews</Text>
                  </View>
                )}
              </View>
            </Pressable>
          )}
        />
      )}
    </SafeAreaView>
  );
}

const styles = themed(() => ({
  reminder: { flexDirection: "row", alignItems: "center", gap: theme.spacing.sm, minHeight: 56, marginHorizontal: theme.spacing.lg, padding: theme.spacing.md, borderRadius: theme.radius.md, backgroundColor: theme.colors.brandTertiary },
  favTag: { fontSize: 11, fontWeight: "700", color: theme.colors.error },
  rebookTitle: { fontSize: 16, fontWeight: "800", color: theme.colors.onSurface, paddingHorizontal: theme.spacing.lg },
  rebookList: { gap: theme.spacing.sm, paddingHorizontal: theme.spacing.lg, paddingTop: theme.spacing.sm },
  rebookCard: { flexDirection: "row", alignItems: "center", gap: theme.spacing.sm, width: 220, minHeight: 64, padding: theme.spacing.sm, borderRadius: theme.radius.md, backgroundColor: theme.colors.surfaceSecondary, borderWidth: 1, borderColor: theme.colors.border },
  rebookImg: { width: 48, height: 48, borderRadius: theme.radius.sm, backgroundColor: theme.colors.brandTertiary, alignItems: "center", justifyContent: "center", overflow: "hidden" },
  otherPill: { alignSelf: "flex-start", paddingHorizontal: 8, paddingVertical: 2, borderRadius: 999, backgroundColor: theme.colors.surfaceTertiary, borderWidth: 1, borderColor: theme.colors.border, maxWidth: "100%" },
  otherPillText: { fontSize: 10, fontWeight: "700", color: theme.colors.onSurfaceSecondary },
  safe: { flex: 1, backgroundColor: theme.colors.surface },
  header: { paddingHorizontal: theme.spacing.lg, paddingBottom: theme.spacing.sm, backgroundColor: theme.colors.surface, gap: theme.spacing.sm },
  iconBtn: { width: 40, height: 40, borderRadius: 20, backgroundColor: theme.colors.surfaceSecondary, alignItems: "center", justifyContent: "center", position: "relative" },
  notifBadge: { position: "absolute", top: -2, right: -2, minWidth: 18, height: 18, borderRadius: 9, backgroundColor: theme.colors.error, alignItems: "center", justifyContent: "center", paddingHorizontal: 4, borderWidth: 2, borderColor: theme.colors.surface },
  badgeCount: { color: "#fff", fontSize: 10, fontWeight: "800" },
  badge: { flexDirection: "row", alignItems: "center", alignSelf: "flex-start", gap: 4, backgroundColor: theme.colors.brandTertiary, paddingHorizontal: 10, paddingVertical: 4, borderRadius: theme.radius.pill },
  badgeText: { fontSize: 11, fontWeight: "600", color: theme.colors.onBrandTertiary },
  searchRow: { flexDirection: "row", alignItems: "center", gap: theme.spacing.sm, backgroundColor: theme.colors.surfaceSecondary, borderRadius: theme.radius.md, paddingHorizontal: theme.spacing.md, height: 50, marginTop: theme.spacing.sm },
  saveSearch: { width: 36, height: 36, alignItems: "center", justifyContent: "center" },
  searchInput: { flex: 1, fontSize: 15, color: theme.colors.onSurface },
  chipRow: { gap: theme.spacing.sm, paddingVertical: theme.spacing.sm, paddingRight: theme.spacing.lg },
  card: { flex: 1, backgroundColor: theme.colors.surfaceSecondary, borderRadius: theme.radius.lg, overflow: "hidden", borderWidth: 1, borderColor: theme.colors.border },
  cardImg: { height: 100, backgroundColor: theme.colors.brandTertiary, alignItems: "center", justifyContent: "center" },
  cardTitle: { fontSize: 14, fontWeight: "700", color: theme.colors.onSurface, lineHeight: 18 },
  cardMeta: { fontSize: 11, color: theme.colors.onSurfaceSecondary },
  cardPrice: { fontSize: 15, fontWeight: "800", color: theme.colors.brandPrimary, marginTop: 4 },
  cardRating: { fontSize: 11, color: theme.colors.onSurfaceSecondary },
  emptyState: { flex: 1, alignItems: "center", justifyContent: "center", padding: theme.spacing.xl, gap: theme.spacing.md },
  emptyTitle: { fontSize: 20, fontWeight: "700", color: theme.colors.onSurface },
  emptySub: { fontSize: 14, color: theme.colors.onSurfaceSecondary, textAlign: "center" },
}));

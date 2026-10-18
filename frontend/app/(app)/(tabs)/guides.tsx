import { View, Text, StyleSheet, FlatList, Pressable, ActivityIndicator, TextInput, ScrollView, RefreshControl } from "react-native";
import { SafeAreaView } from "react-native-safe-area-context";
import { useRouter } from "expo-router";
import { useFocusEffect } from "expo-router";
import { useCallback, useEffect, useState } from "react";
import Ionicons from "@react-native-vector-icons/ionicons";

import { theme } from "@/src/theme";
import { api } from "@/src/api";
import { AvatarStack, Person } from "@/src/Avatars";
import { Chip } from "@/src/ui";
import { toast } from "@/src/toast";

export default function Guides() {
  const router = useRouter();
  const [guides, setGuides] = useState<any[]>([]);
  const [tags, setTags] = useState<{ tag: string; count: number }[]>([]);
  const [saved, setSaved] = useState<Set<string>>(new Set());
  const [q, setQ] = useState("");
  const [tag, setTag] = useState("");
  const [loading, setLoading] = useState(true);
  const [refreshing, setRefreshing] = useState(false);

  const load = useCallback(async () => {
    try {
      const [g, t, b] = await Promise.all([
        api(`/guides?q=${encodeURIComponent(q)}&tag=${encodeURIComponent(tag)}`),
        api("/guides/tags"),
        api("/guides/bookmarks").catch(() => ({ ids: [] })),
      ]);
      setGuides(g); setTags(t); setSaved(new Set(b.ids));
    } catch (e: any) { toast.error(e.message); }
    finally { setLoading(false); setRefreshing(false); }
  }, [q, tag]);

  useFocusEffect(useCallback(() => { load(); }, [load]));
  useEffect(() => { const t = setTimeout(load, 250); return () => clearTimeout(t); }, [q, tag]);

  const toggleSave = async (id: string) => {
    const next = new Set(saved); next.has(id) ? next.delete(id) : next.add(id); setSaved(next);
    try { await api(`/guides/${id}/bookmark`, { method: "POST" }); }
    catch (e: any) { setSaved(saved); toast.error(e.message); }
  };

  return (
    <SafeAreaView style={styles.safe} edges={["top"]} testID="guides-screen">
      <View style={styles.header}>
        <View style={{ flex: 1 }}>
          <Text style={styles.h1}>Guides</Text>
          <Text style={styles.h2}>Student-made tutorials, tips & tricks — always free.</Text>
        </View>
        <Pressable onPress={() => router.push("/(app)/create-guide" as any)} style={styles.addBtn} testID="new-guide-btn" accessibilityLabel="New guide">
          <Ionicons name="add" size={26} color={theme.colors.onBrandPrimary} />
        </Pressable>
      </View>
      <View style={{ paddingHorizontal: theme.spacing.lg, gap: theme.spacing.sm }}>
        <View style={styles.searchRow}>
          <Ionicons name="search" size={18} color={theme.colors.muted} />
          <TextInput testID="guides-search" style={styles.searchInput} placeholder="Search guides" placeholderTextColor={theme.colors.muted} value={q} onChangeText={setQ} returnKeyType="search" />
          {q ? <Pressable onPress={() => setQ("")} hitSlop={8}><Ionicons name="close-circle" size={18} color={theme.colors.muted} /></Pressable> : null}
        </View>
        {tags.length > 0 && (
          <ScrollView horizontal showsHorizontalScrollIndicator={false} contentContainerStyle={{ gap: theme.spacing.sm, paddingVertical: 4 }} style={{ flexGrow: 0 }}>
            <Chip label="All" active={!tag} onPress={() => setTag("")} testID="guide-tag-all" />
            {tags.map((t) => <Chip key={t.tag} label={`#${t.tag}`} active={tag === t.tag} onPress={() => setTag(tag === t.tag ? "" : t.tag)} testID={`guide-tag-${t.tag}`} />)}
          </ScrollView>
        )}
      </View>
      {loading ? <ActivityIndicator color={theme.colors.brandPrimary} style={{ marginTop: theme.spacing.xl }} /> :
        <FlatList
          data={guides}
          keyExtractor={(x) => x.id}
          contentContainerStyle={{ padding: theme.spacing.lg, gap: theme.spacing.md, paddingBottom: 120 }}
          refreshControl={<RefreshControl refreshing={refreshing} onRefresh={() => { setRefreshing(true); load(); }} tintColor={theme.colors.brandPrimary} />}
          ListEmptyComponent={
            <View style={styles.emptyBox} testID="guides-empty">
              <Ionicons name="book-outline" size={56} color={theme.colors.brandPrimary} />
              <Text style={styles.emptyTitle}>{q || tag ? "No guides match" : "No guides yet"}</Text>
              <Text style={styles.empty}>{q || tag ? "Try a different search or tag." : "Tap + to write the first one."}</Text>
            </View>
          }
          renderItem={({ item }) => {
            const people: Person[] = [
              { id: item.author_id, display_name: item.author_name, avatar_url: item.author_avatar_url },
              ...((item.co_authors || []) as Person[]),
            ];
            const isGroup = people.length > 1;
            return (
              <Pressable testID={`guide-${item.id}`} style={styles.card} onPress={() => router.push(`/(app)/guide/${item.id}` as any)}>
                <View style={styles.cover}>
                  <Ionicons name={isGroup ? "people" : "book"} size={30} color={theme.colors.brandPrimary} />
                  {isGroup && <View style={styles.groupPill}><Text style={styles.groupPillText}>GROUP</Text></View>}
                  <Pressable onPress={() => toggleSave(item.id)} style={styles.saveBtn} hitSlop={8} testID={`bookmark-${item.id}`}>
                    <Ionicons name={saved.has(item.id) ? "bookmark" : "bookmark-outline"} size={20} color={theme.colors.brandPrimary} />
                  </Pressable>
                </View>
                <View style={{ padding: theme.spacing.lg, gap: 6 }}>
                  <Text style={styles.title}>{item.title}</Text>
                  <Text style={styles.body} numberOfLines={3}>{item.body}</Text>
                  <View style={{ flexDirection: "row", gap: theme.spacing.xs, marginTop: theme.spacing.sm, flexWrap: "wrap" }}>
                    {(item.tags || []).map((t: string) => <Pressable key={t} onPress={() => setTag(t)}><Text style={styles.tag}>#{t}</Text></Pressable>)}
                  </View>
                  <View style={styles.metaRow}>
                    <AvatarStack people={people} size={24} />
                    <Text style={styles.meta} numberOfLines={1}>
                      {isGroup ? `${item.author_name} +${people.length - 1}` : item.author_name} · {item.views} views
                    </Text>
                  </View>
                </View>
              </Pressable>
            );
          }}
        />
      }
    </SafeAreaView>
  );
}

const styles = StyleSheet.create({
  safe: { flex: 1, backgroundColor: theme.colors.surface },
  header: { padding: theme.spacing.lg, flexDirection: "row", alignItems: "center", gap: theme.spacing.md },
  addBtn: { width: 44, height: 44, borderRadius: 22, backgroundColor: theme.colors.brandPrimary, alignItems: "center", justifyContent: "center" },
  h1: { fontSize: 28, fontWeight: "800", color: theme.colors.onSurface, letterSpacing: -0.5 },
  h2: { fontSize: 14, color: theme.colors.onSurfaceSecondary, marginTop: 4 },
  card: { backgroundColor: theme.colors.surfaceSecondary, borderRadius: theme.radius.lg, borderWidth: 1, borderColor: theme.colors.border, overflow: "hidden" },
  cover: { height: 120, backgroundColor: theme.colors.brandTertiary, alignItems: "center", justifyContent: "center" },
  groupPill: { position: "absolute", top: 10, right: 10, paddingHorizontal: 10, height: 22, borderRadius: 11, backgroundColor: theme.colors.brandPrimary, justifyContent: "center" },
  groupPillText: { fontSize: 10, fontWeight: "800", letterSpacing: 1, color: theme.colors.onBrandPrimary },
  title: { fontSize: 18, fontWeight: "700", color: theme.colors.onSurface },
  body: { fontSize: 14, color: theme.colors.onSurfaceSecondary, lineHeight: 20 },
  tag: { fontSize: 12, color: theme.colors.brandPrimary, fontWeight: "600" },
  metaRow: { flexDirection: "row", alignItems: "center", gap: theme.spacing.sm, marginTop: theme.spacing.sm },
  meta: { fontSize: 12, color: theme.colors.muted, flex: 1 },
  searchRow: { flexDirection: "row", alignItems: "center", gap: theme.spacing.sm, backgroundColor: theme.colors.surfaceSecondary, borderRadius: theme.radius.md, paddingHorizontal: theme.spacing.md, height: 48 },
  searchInput: { flex: 1, fontSize: 15, color: theme.colors.onSurface },
  saveBtn: { position: "absolute", top: 8, left: 8, width: 36, height: 36, borderRadius: 18, backgroundColor: theme.colors.surface, alignItems: "center", justifyContent: "center" },
  emptyBox: { alignItems: "center", padding: theme.spacing.xl, gap: theme.spacing.sm, marginTop: theme.spacing.xl },
  emptyTitle: { fontSize: 20, fontWeight: "700", color: theme.colors.onSurface },
  empty: { textAlign: "center", color: theme.colors.muted },
});

import { View, Text, StyleSheet, FlatList, Pressable, ActivityIndicator } from "react-native";
import { SafeAreaView } from "react-native-safe-area-context";
import { useRouter } from "expo-router";
import { useFocusEffect } from "expo-router";
import { useCallback, useState } from "react";
import { Ionicons } from "@expo/vector-icons";

import { theme } from "@/src/theme";
import { api } from "@/src/api";
import { AvatarStack, Person } from "@/src/Avatars";

export default function Guides() {
  const router = useRouter();
  const [guides, setGuides] = useState<any[]>([]);
  const [loading, setLoading] = useState(true);

  useFocusEffect(useCallback(() => {
    api("/guides").then((d) => { setGuides(d); setLoading(false); });
  }, []));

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
      {loading ? <ActivityIndicator color={theme.colors.brandPrimary} style={{ marginTop: theme.spacing.xl }} /> :
        <FlatList
          data={guides}
          keyExtractor={(x) => x.id}
          contentContainerStyle={{ padding: theme.spacing.lg, gap: theme.spacing.md, paddingBottom: 120 }}
          ListEmptyComponent={<Text style={styles.empty}>No guides yet. Tap + to write the first one.</Text>}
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
                </View>
                <View style={{ padding: theme.spacing.lg, gap: 6 }}>
                  <Text style={styles.title}>{item.title}</Text>
                  <Text style={styles.body} numberOfLines={3}>{item.body}</Text>
                  <View style={{ flexDirection: "row", gap: theme.spacing.xs, marginTop: theme.spacing.sm, flexWrap: "wrap" }}>
                    {(item.tags || []).map((t: string) => <Text key={t} style={styles.tag}>#{t}</Text>)}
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
  empty: { textAlign: "center", color: theme.colors.muted, marginTop: theme.spacing.xxl },
});

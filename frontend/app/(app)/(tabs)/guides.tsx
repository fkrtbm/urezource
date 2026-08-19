import { View, Text, StyleSheet, FlatList, Pressable, ActivityIndicator } from "react-native";
import { SafeAreaView } from "react-native-safe-area-context";
import { useRouter } from "expo-router";
import { useFocusEffect } from "expo-router";
import { useCallback, useState } from "react";
import { Ionicons } from "@expo/vector-icons";

import { theme } from "@/src/theme";
import { api } from "@/src/api";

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
        <Text style={styles.h1}>Guides</Text>
        <Text style={styles.h2}>Student-made tutorials, tips & tricks — always free.</Text>
      </View>
      {loading ? <ActivityIndicator color={theme.colors.brandPrimary} style={{ marginTop: theme.spacing.xl }} /> :
        <FlatList
          data={guides}
          keyExtractor={(x) => x.id}
          contentContainerStyle={{ padding: theme.spacing.lg, gap: theme.spacing.md, paddingBottom: theme.spacing.xxxl }}
          ListEmptyComponent={<Text style={styles.empty}>No guides yet.</Text>}
          renderItem={({ item }) => (
            <Pressable testID={`guide-${item.id}`} style={styles.card}>
              <View style={styles.cover}>
                <Ionicons name="book" size={30} color={theme.colors.brandPrimary} />
              </View>
              <View style={{ padding: theme.spacing.lg, gap: 6 }}>
                <Text style={styles.title}>{item.title}</Text>
                <Text style={styles.body} numberOfLines={3}>{item.body}</Text>
                <View style={{ flexDirection: "row", gap: theme.spacing.xs, marginTop: theme.spacing.sm, flexWrap: "wrap" }}>
                  {item.tags.map((t: string) => <Text key={t} style={styles.tag}>#{t}</Text>)}
                </View>
                <Text style={styles.meta}>{item.author_name} · {item.views} views</Text>
              </View>
            </Pressable>
          )}
        />
      }
    </SafeAreaView>
  );
}

const styles = StyleSheet.create({
  safe: { flex: 1, backgroundColor: theme.colors.surface },
  header: { padding: theme.spacing.lg },
  h1: { fontSize: 28, fontWeight: "800", color: theme.colors.onSurface, letterSpacing: -0.5 },
  h2: { fontSize: 14, color: theme.colors.onSurfaceSecondary, marginTop: 4 },
  card: { backgroundColor: theme.colors.surface, borderRadius: theme.radius.lg, borderWidth: 1, borderColor: theme.colors.border, overflow: "hidden" },
  cover: { height: 120, backgroundColor: theme.colors.brandTertiary, alignItems: "center", justifyContent: "center" },
  title: { fontSize: 18, fontWeight: "700", color: theme.colors.onSurface },
  body: { fontSize: 14, color: theme.colors.onSurfaceSecondary, lineHeight: 20 },
  tag: { fontSize: 12, color: theme.colors.brandPrimary, fontWeight: "600" },
  meta: { fontSize: 12, color: theme.colors.muted, marginTop: theme.spacing.sm },
  empty: { textAlign: "center", color: theme.colors.muted, marginTop: theme.spacing.xxl },
});

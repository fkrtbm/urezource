import { View, Text, ScrollView, TextInput, Pressable, ActivityIndicator, KeyboardAvoidingView, Platform } from "react-native";
import { SafeAreaView } from "react-native-safe-area-context";
import { useRouter } from "expo-router";
import { useState } from "react";
import Ionicons from "@react-native-vector-icons/ionicons";

import { theme, themed } from "@/src/theme";
import { Button } from "@/src/ui";
import { api } from "@/src/api";

const SUGGESTIONS = [
  "I need affordable grad photos near U of T next weekend",
  "Looking for MCAT tutoring under $60/hr",
  "Short-term storage near McGill for August",
  "Someone to help me move dorms in September",
];

export default function AISearch() {
  const router = useRouter();
  const [q, setQ] = useState("");
  const [loading, setLoading] = useState(false);
  const [result, setResult] = useState<any>(null);

  const run = async (query?: string) => {
    const text = (query ?? q).trim();
    if (!text) return;
    setQ(text);
    setLoading(true);
    try { setResult(await api("/ai/match", { method: "POST", body: JSON.stringify({ query: text }) })); }
    finally { setLoading(false); }
  };

  return (
    <SafeAreaView style={styles.safe} edges={["top"]} testID="ai-search-screen">
      <KeyboardAvoidingView style={{ flex: 1 }} behavior={Platform.OS === "ios" ? "padding" : undefined}>
        <View style={styles.header}>
          <Pressable onPress={() => router.back()}><Ionicons name="close" size={26} color={theme.colors.onSurface} /></Pressable>
          <Text style={styles.title}>AI Match</Text>
          <View style={{ width: 26 }} />
        </View>
        <ScrollView contentContainerStyle={{ padding: theme.spacing.lg, gap: theme.spacing.md, paddingBottom: 120 }}>
          <View style={styles.hero}>
            <Ionicons name="sparkles" size={30} color={theme.colors.brandPrimary} />
            <Text style={styles.heroTitle}>Tell us what you need</Text>
            <Text style={styles.heroSub}>Ask in plain language. We&apos;ll match you with providers.</Text>
          </View>
          <TextInput testID="ai-query-input" style={styles.input} value={q} onChangeText={setQ} placeholder="e.g. affordable grad photos this weekend" placeholderTextColor={theme.colors.muted} multiline />
          <Button title="Match me" onPress={() => run()} loading={loading} testID="ai-submit-btn" />

          {!result && !loading && (
            <View style={{ gap: theme.spacing.sm, marginTop: theme.spacing.lg }}>
              <Text style={styles.label}>Try one of these:</Text>
              {SUGGESTIONS.map((s) => (
                <Pressable key={s} onPress={() => run(s)} style={styles.sugg} testID={`sugg-${s.slice(0, 10)}`}>
                  <Text style={{ color: theme.colors.onSurface, fontSize: 14 }}>{s}</Text>
                </Pressable>
              ))}
            </View>
          )}

          {loading && <ActivityIndicator color={theme.colors.brandPrimary} style={{ marginTop: theme.spacing.xl }} />}

          {result && (
            <View style={{ gap: theme.spacing.md, marginTop: theme.spacing.md }}>
              <View style={styles.parsedCard}>
                <Text style={styles.parsedTitle}>Parsed intent</Text>
                <Text style={styles.parsedText}>Type: {result.parsed?.listing_type || "any"}</Text>
                <Text style={styles.parsedText}>Category: {result.parsed?.category_slug || "any"}</Text>
                <Text style={styles.parsedText}>Keywords: {(result.parsed?.keywords || []).join(", ")}</Text>
                {result.parsed?.location && <Text style={styles.parsedText}>Location: {result.parsed.location}</Text>}
                {result.parsed?.timing && <Text style={styles.parsedText}>Timing: {result.parsed.timing}</Text>}
              </View>

              {result.unmatched ? (
                <View style={styles.noMatch} testID="ai-no-match">
                  <Ionicons name="search-outline" size={40} color={theme.colors.warning} />
                  <Text style={styles.noMatchTitle}>No matches yet</Text>
                  <Text style={styles.noMatchSub}>We&apos;ve saved your request. Providers may reach out.</Text>
                </View>
              ) : (
                <>
                  <Text style={styles.label}>{result.matches.length} match{result.matches.length === 1 ? "" : "es"} found</Text>
                  {result.matches.map((m: any) => (
                    <Pressable key={m.id} onPress={() => router.push(`/listing/${m.id}`)} style={styles.match} testID={`ai-match-${m.id}`}>
                      <View style={{ flex: 1 }}>
                        <Text style={styles.matchTitle}>{m.title}</Text>
                        <Text style={styles.matchMeta}>{m.provider_name} · ${(m.price_cents / 100).toFixed(0)}</Text>
                      </View>
                      <Ionicons name="chevron-forward" size={18} color={theme.colors.muted} />
                    </Pressable>
                  ))}
                </>
              )}
            </View>
          )}
        </ScrollView>
      </KeyboardAvoidingView>
    </SafeAreaView>
  );
}

const styles = themed(() => ({
  safe: { flex: 1, backgroundColor: theme.colors.surface },
  header: { flexDirection: "row", alignItems: "center", justifyContent: "space-between", padding: theme.spacing.lg, borderBottomWidth: 1, borderBottomColor: theme.colors.border },
  title: { fontSize: 18, fontWeight: "800", color: theme.colors.onSurface },
  hero: { alignItems: "center", padding: theme.spacing.lg, backgroundColor: theme.colors.brandTertiary, borderRadius: theme.radius.lg, gap: theme.spacing.sm },
  heroTitle: { fontSize: 20, fontWeight: "800", color: theme.colors.onSurface },
  heroSub: { fontSize: 13, color: theme.colors.onSurfaceSecondary, textAlign: "center" },
  input: { minHeight: 90, borderRadius: theme.radius.md, backgroundColor: theme.colors.surfaceSecondary, padding: theme.spacing.lg, fontSize: 15, color: theme.colors.onSurface, textAlignVertical: "top" },
  label: { fontSize: 14, fontWeight: "700", color: theme.colors.onSurfaceSecondary },
  sugg: { padding: theme.spacing.md, backgroundColor: theme.colors.surfaceSecondary, borderRadius: theme.radius.md },
  parsedCard: { padding: theme.spacing.md, backgroundColor: theme.colors.surfaceSecondary, borderRadius: theme.radius.md, gap: 4 },
  parsedTitle: { fontSize: 13, fontWeight: "800", color: theme.colors.onSurfaceSecondary, marginBottom: 4 },
  parsedText: { fontSize: 13, color: theme.colors.onSurface },
  noMatch: { alignItems: "center", padding: theme.spacing.xl, gap: theme.spacing.sm },
  noMatchTitle: { fontSize: 18, fontWeight: "700", color: theme.colors.onSurface },
  noMatchSub: { fontSize: 13, color: theme.colors.onSurfaceSecondary, textAlign: "center" },
  match: { flexDirection: "row", alignItems: "center", padding: theme.spacing.md, backgroundColor: theme.colors.surface, borderRadius: theme.radius.md, borderWidth: 1, borderColor: theme.colors.border },
  matchTitle: { fontSize: 14, fontWeight: "700", color: theme.colors.onSurface },
  matchMeta: { fontSize: 12, color: theme.colors.onSurfaceSecondary, marginTop: 2 },
}));

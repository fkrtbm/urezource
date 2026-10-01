import { View, Text, StyleSheet, ScrollView, TextInput, KeyboardAvoidingView, Platform, Pressable } from "react-native";
import { SafeAreaView } from "react-native-safe-area-context";
import { useRouter } from "expo-router";
import { useState } from "react";
import { Ionicons } from "@expo/vector-icons";

import { theme } from "@/src/theme";
import { Button } from "@/src/ui";
import { api } from "@/src/api";

const EMAIL_RE = /^[^\s@]+@[^\s@]+\.[^\s@]+$/;

export default function CreateGuide() {
  const router = useRouter();
  const [title, setTitle] = useState("");
  const [body, setBody] = useState("");
  const [tagsText, setTagsText] = useState("");
  const [coEmail, setCoEmail] = useState("");
  const [coEmails, setCoEmails] = useState<string[]>([]);
  const [saving, setSaving] = useState(false);
  const [err, setErr] = useState("");

  const addCoAuthor = () => {
    const em = coEmail.trim().toLowerCase();
    if (!em) return;
    if (!EMAIL_RE.test(em)) { setErr("Enter a valid email address"); return; }
    if (coEmails.includes(em)) { setCoEmail(""); return; }
    setErr("");
    setCoEmails((p) => [...p, em]);
    setCoEmail("");
  };
  const removeCoAuthor = (em: string) => setCoEmails((p) => p.filter((x) => x !== em));

  const submit = async () => {
    setErr("");
    if (!title.trim() || !body.trim()) { setErr("Title and content are required"); return; }
    setSaving(true);
    try {
      const tags = tagsText.split(",").map((t) => t.trim().replace(/^#/, "")).filter(Boolean);
      const g = await api("/guides", {
        method: "POST",
        body: JSON.stringify({ title: title.trim(), body: body.trim(), tags, category_slug: "guides", co_author_emails: coEmails }),
      });
      const missing = coEmails.length - (g.co_authors?.length || 0);
      router.replace({ pathname: "/(app)/guide/[id]", params: { id: g.id, missing: String(missing) } } as any);
    } catch (e: any) { setErr(e.message); } finally { setSaving(false); }
  };

  return (
    <SafeAreaView style={styles.safe} edges={["top"]} testID="create-guide-screen">
      <KeyboardAvoidingView style={{ flex: 1 }} behavior={Platform.OS === "ios" ? "padding" : undefined}>
        <View style={styles.header}>
          <Pressable onPress={() => router.back()} testID="create-guide-close" hitSlop={10}><Ionicons name="close" size={26} color={theme.colors.onSurface} /></Pressable>
          <Text style={styles.title}>New Guide</Text>
          <View style={{ width: 26 }} />
        </View>
        <ScrollView contentContainerStyle={{ padding: theme.spacing.lg, gap: theme.spacing.md, paddingBottom: 100 }} keyboardShouldPersistTaps="handled">
          <TextInput testID="guide-title" style={styles.input} placeholder="Guide title" placeholderTextColor={theme.colors.muted} value={title} onChangeText={setTitle} />
          <TextInput
            testID="guide-body"
            style={[styles.input, { minHeight: 180, paddingTop: 14, textAlignVertical: "top" }]}
            placeholder="Write your guide — steps, tips, resources…"
            placeholderTextColor={theme.colors.muted}
            value={body} onChangeText={setBody} multiline
          />
          <TextInput testID="guide-tags" style={styles.input} placeholder="Tags, comma separated (e.g. housing, toronto)" placeholderTextColor={theme.colors.muted} value={tagsText} onChangeText={setTagsText} autoCapitalize="none" />

          <View style={styles.sectionHead}>
            <Ionicons name="people" size={16} color={theme.colors.brandPrimary} />
            <Text style={styles.label}>Co-authors</Text>
          </View>
          <Text style={styles.hint}>Writing this with friends? Add their uRezource email and everyone gets credit.</Text>
          <View style={{ flexDirection: "row", gap: theme.spacing.sm }}>
            <TextInput
              testID="guide-co-email"
              style={[styles.input, { flex: 1 }]}
              placeholder="friend@school.ca"
              placeholderTextColor={theme.colors.muted}
              value={coEmail} onChangeText={setCoEmail}
              autoCapitalize="none" keyboardType="email-address" onSubmitEditing={addCoAuthor} returnKeyType="done"
            />
            <Pressable onPress={addCoAuthor} style={styles.addBtn} testID="guide-add-co">
              <Ionicons name="add" size={26} color={theme.colors.onBrandPrimary} />
            </Pressable>
          </View>
          {coEmails.length > 0 && (
            <View style={{ flexDirection: "row", flexWrap: "wrap", gap: theme.spacing.sm }}>
              {coEmails.map((em) => (
                <View key={em} style={styles.emailChip} testID={`co-chip-${em}`}>
                  <Text style={styles.emailChipText}>{em}</Text>
                  <Pressable onPress={() => removeCoAuthor(em)} hitSlop={8}><Ionicons name="close-circle" size={18} color={theme.colors.onSurfaceSecondary} /></Pressable>
                </View>
              ))}
            </View>
          )}

          {err ? <Text style={{ color: theme.colors.error, fontWeight: "600" }} testID="guide-error">{err}</Text> : null}
          <Button title={coEmails.length ? "Publish group guide" : "Publish guide"} onPress={submit} loading={saving} testID="guide-submit-btn" style={{ marginTop: theme.spacing.sm }} />
        </ScrollView>
      </KeyboardAvoidingView>
    </SafeAreaView>
  );
}

const styles = StyleSheet.create({
  safe: { flex: 1, backgroundColor: theme.colors.surface },
  header: { flexDirection: "row", alignItems: "center", justifyContent: "space-between", padding: theme.spacing.lg, borderBottomWidth: 1, borderBottomColor: theme.colors.border },
  title: { fontSize: 18, fontWeight: "800", color: theme.colors.onSurface },
  sectionHead: { flexDirection: "row", alignItems: "center", gap: 6, marginTop: theme.spacing.md },
  label: { fontSize: 13, fontWeight: "700", color: theme.colors.onSurfaceSecondary },
  hint: { fontSize: 13, color: theme.colors.muted, lineHeight: 18 },
  input: { height: 54, borderRadius: theme.radius.md, backgroundColor: theme.colors.surfaceSecondary, paddingHorizontal: theme.spacing.lg, fontSize: 15, color: theme.colors.onSurface },
  addBtn: { width: 54, height: 54, borderRadius: theme.radius.md, backgroundColor: theme.colors.brandPrimary, alignItems: "center", justifyContent: "center" },
  emailChip: { flexDirection: "row", alignItems: "center", gap: 6, paddingLeft: 12, paddingRight: 8, height: 36, borderRadius: theme.radius.pill, backgroundColor: theme.colors.brandTertiary, borderWidth: 1, borderColor: theme.colors.border },
  emailChipText: { fontSize: 13, fontWeight: "600", color: theme.colors.onBrandTertiary },
});

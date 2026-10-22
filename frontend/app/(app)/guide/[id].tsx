import { View, Text, ScrollView, Pressable, ActivityIndicator, TextInput, Alert, Platform } from "react-native";
import { SafeAreaView } from "react-native-safe-area-context";
import { useLocalSearchParams, useRouter } from "expo-router";
import React, { useEffect, useState } from "react";
import Ionicons from "@react-native-vector-icons/ionicons";

import { theme, themed } from "@/src/theme";
import { api, authStore } from "@/src/api";
import { Avatar, AvatarStack, Person } from "@/src/Avatars";
import { toast } from "@/src/toast";
import { ReportSheet } from "@/src/safety";

export default function GuideDetail() {
  const { id, missing } = useLocalSearchParams<{ id: string; missing?: string }>();
  const router = useRouter();
  const [guide, setGuide] = useState<any>(null);
  const [me, setMe] = useState<any>(null);
  const [notFound, setNotFound] = useState(false);
  const [saved, setSaved] = useState(false);
  const [reportOpen, setReportOpen] = useState(false);
  const [coEmail, setCoEmail] = useState("");
  const [adding, setAdding] = useState(false);
  const [err, setErr] = useState("");
  const [notice, setNotice] = useState(Number(missing) > 0 ? `${missing} co-author email${Number(missing) > 1 ? "s" : ""} didn't match a uRezource account — ask them to sign up, then add them below.` : "");

  useEffect(() => {
    authStore.getUser().then(setMe);
    api(`/guides/${id}`).then(setGuide).catch(() => setNotFound(true));
    api("/guides/bookmarks").then((b) => setSaved(b.ids.includes(id))).catch(() => {});
  }, [id]);

  const toggleSave = async () => {
    setSaved((s) => !s);
    try { const r = await api(`/guides/${id}/bookmark`, { method: "POST" }); setSaved(r.bookmarked); toast.success(r.bookmarked ? "Saved to your guides" : "Removed from saved"); }
    catch (e: any) { setSaved((s) => !s); toast.error(e.message); }
  };

  const isAuthor = !!me && !!guide && guide.author_id === me.id;
  const isCoAuthor = !!me && !!guide && (guide.co_authors || []).some((c: Person) => c.id === me.id);

  const addCoAuthor = async () => {
    const em = coEmail.trim().toLowerCase();
    if (!em) return;
    setErr(""); setAdding(true);
    try {
      const r = await api(`/guides/${id}/co-authors`, { method: "POST", body: JSON.stringify({ guide_id: id, email: em }) });
      setGuide((g: any) => ({ ...g, co_authors: r.co_authors }));
      setCoEmail(""); setNotice("");
    } catch (e: any) { setErr(e.message); } finally { setAdding(false); }
  };

  const removeCoAuthor = (co: Person) => {
    const doRemove = async () => {
      try {
        const r = await api(`/guides/${id}/co-authors/${co.id}`, { method: "DELETE" });
        setGuide((g: any) => ({ ...g, co_authors: r.co_authors }));
      } catch (e: any) { setErr(e.message); }
    };
    const msg = co.id === me?.id ? "Leave this guide? You'll no longer be credited." : `Remove ${co.display_name} as co-author?`;
    if (Platform.OS === "web") { if (confirm(msg)) doRemove(); return; }
    Alert.alert("Remove co-author", msg, [{ text: "Cancel", style: "cancel" }, { text: "Remove", style: "destructive", onPress: doRemove }]);
  };

  if (notFound) {
    return (
      <SafeAreaView style={styles.safe} edges={["top"]}>
        <Header onBack={() => router.back()} />
        <Text style={styles.empty}>Guide not found.</Text>
      </SafeAreaView>
    );
  }
  if (!guide) return <SafeAreaView style={styles.safe}><ActivityIndicator color={theme.colors.brandPrimary} style={{ marginTop: 80 }} /></SafeAreaView>;

  const author: Person = { id: guide.author_id, display_name: guide.author_name, avatar_url: guide.author_avatar_url };
  const everyone: Person[] = [author, ...(guide.co_authors || [])];

  return (
    <SafeAreaView style={styles.safe} edges={["top"]} testID="guide-detail-screen">
      <Header onBack={() => router.back()} right={<View style={{ flexDirection: "row", alignItems: "center" }}>
        {!isAuthor && (
          <Pressable onPress={() => setReportOpen(true)} hitSlop={10} testID="guide-report-btn" style={{ marginRight: theme.spacing.md }}>
            <Ionicons name="flag-outline" size={22} color={theme.colors.onSurfaceSecondary} />
          </Pressable>
        )}
        <Pressable onPress={toggleSave} hitSlop={10} testID="guide-bookmark-btn">
          <Ionicons name={saved ? "bookmark" : "bookmark-outline"} size={24} color={theme.colors.brandPrimary} />
        </Pressable>
      </View>} />
      <ScrollView contentContainerStyle={{ padding: theme.spacing.lg, gap: theme.spacing.lg, paddingBottom: 60 }} keyboardShouldPersistTaps="handled">
        <View style={styles.cover}>
          <Ionicons name={everyone.length > 1 ? "people" : "book"} size={36} color={theme.colors.brandPrimary} />
          {everyone.length > 1 && <Text style={styles.groupBadge}>GROUP GUIDE</Text>}
        </View>

        <Text style={styles.title} testID="guide-detail-title">{guide.title}</Text>

        <View style={styles.authorsRow}>
          <AvatarStack people={everyone} size={32} />
          <View style={{ flex: 1 }}>
            <Text style={styles.byline} numberOfLines={2}>
              By {everyone.map((p, i) => (
                <Text key={p.id}>
                  {i > 0 ? ", " : ""}
                  <Text onPress={() => router.push(`/(app)/user/${p.id}` as any)} style={{ color: theme.colors.brandPrimary }} testID={`author-link-${p.id}`}>{p.display_name}</Text>
                </Text>
              ))}
            </Text>
            <Text style={styles.meta}>{guide.institution_name ? `${guide.institution_name} · ` : ""}{guide.views} views</Text>
          </View>
        </View>

        {guide.tags?.length > 0 && (
          <View style={{ flexDirection: "row", gap: theme.spacing.sm, flexWrap: "wrap" }}>
            {guide.tags.map((t: string) => <Text key={t} style={styles.tag}>#{t}</Text>)}
          </View>
        )}

        <Text style={styles.body} testID="guide-detail-body">{guide.body}</Text>

        {(isAuthor || isCoAuthor) && (
          <View style={styles.manage} testID="co-author-manage">
            <View style={{ flexDirection: "row", alignItems: "center", gap: 6 }}>
              <Ionicons name="people" size={16} color={theme.colors.brandPrimary} />
              <Text style={styles.manageTitle}>Co-authors</Text>
            </View>
            {notice ? <Text style={styles.notice}>{notice}</Text> : null}
            {(guide.co_authors || []).length === 0 && <Text style={styles.hint}>No co-authors yet.</Text>}
            {(guide.co_authors || []).map((co: Person & { email?: string }) => (
              <View key={co.id} style={styles.coRow} testID={`co-row-${co.id}`}>
                <Avatar person={co} size={36} />
                <View style={{ flex: 1 }}>
                  <Text style={styles.coName}>{co.display_name}</Text>
                  {co.email ? <Text style={styles.hint}>{co.email}</Text> : null}
                </View>
                {(isAuthor || co.id === me?.id) && (
                  <Pressable onPress={() => removeCoAuthor(co)} hitSlop={8} testID={`co-remove-${co.id}`}>
                    <Ionicons name="close-circle" size={22} color={theme.colors.onSurfaceSecondary} />
                  </Pressable>
                )}
              </View>
            ))}
            {isAuthor && (
              <View style={{ flexDirection: "row", gap: theme.spacing.sm, marginTop: theme.spacing.xs }}>
                <TextInput
                  testID="detail-co-email"
                  style={styles.input}
                  placeholder="Add co-author by email"
                  placeholderTextColor={theme.colors.muted}
                  value={coEmail} onChangeText={setCoEmail}
                  autoCapitalize="none" keyboardType="email-address" onSubmitEditing={addCoAuthor} returnKeyType="done"
                />
                <Pressable onPress={addCoAuthor} disabled={adding} style={styles.addBtn} testID="detail-add-co">
                  {adding ? <ActivityIndicator color={theme.colors.onBrandPrimary} /> : <Ionicons name="add" size={24} color={theme.colors.onBrandPrimary} />}
                </Pressable>
              </View>
            )}
            {err ? <Text style={{ color: theme.colors.error, fontWeight: "600" }} testID="co-error">{err}</Text> : null}
          </View>
        )}
      </ScrollView>
      <ReportSheet visible={reportOpen} onClose={() => setReportOpen(false)} targetType="guide" targetId={guide.id} userId={guide.author_id} userName={guide.author_name} onBlocked={() => router.back()} />
    </SafeAreaView>
  );
}

function Header({ onBack, right }: { onBack: () => void; right?: React.ReactNode }) {
  return (
    <View style={styles.header}>
      <Pressable onPress={onBack} hitSlop={10} testID="guide-back"><Ionicons name="chevron-back" size={26} color={theme.colors.onSurface} /></Pressable>
      <Text style={styles.headerTitle}>Guide</Text>
      <View style={{ width: 26, alignItems: "flex-end" }}>{right}</View>
    </View>
  );
}

const styles = themed(() => ({
  safe: { flex: 1, backgroundColor: theme.colors.surface },
  header: { flexDirection: "row", alignItems: "center", justifyContent: "space-between", paddingHorizontal: theme.spacing.lg, paddingVertical: theme.spacing.md },
  headerTitle: { fontSize: 16, fontWeight: "700", color: theme.colors.onSurfaceSecondary },
  cover: { height: 140, borderRadius: theme.radius.lg, backgroundColor: theme.colors.brandTertiary, alignItems: "center", justifyContent: "center", gap: 8 },
  groupBadge: { fontSize: 11, fontWeight: "800", letterSpacing: 1.2, color: theme.colors.onBrandTertiary },
  title: { fontSize: 26, fontWeight: "800", color: theme.colors.onSurface, letterSpacing: -0.5, lineHeight: 32 },
  authorsRow: { flexDirection: "row", alignItems: "center", gap: theme.spacing.md },
  byline: { fontSize: 14, fontWeight: "600", color: theme.colors.onSurface },
  meta: { fontSize: 12, color: theme.colors.muted, marginTop: 2 },
  tag: { fontSize: 13, color: theme.colors.brandPrimary, fontWeight: "600" },
  body: { fontSize: 16, lineHeight: 26, color: theme.colors.onSurfaceSecondary },
  manage: { backgroundColor: theme.colors.surfaceSecondary, borderRadius: theme.radius.lg, borderWidth: 1, borderColor: theme.colors.border, padding: theme.spacing.lg, gap: theme.spacing.md },
  manageTitle: { fontSize: 15, fontWeight: "700", color: theme.colors.onSurface },
  notice: { fontSize: 13, color: theme.colors.warning, lineHeight: 18 },
  hint: { fontSize: 12, color: theme.colors.muted },
  coRow: { flexDirection: "row", alignItems: "center", gap: theme.spacing.md },
  coName: { fontSize: 14, fontWeight: "600", color: theme.colors.onSurface },
  input: { flex: 1, height: 48, borderRadius: theme.radius.md, backgroundColor: theme.colors.surfaceTertiary, paddingHorizontal: theme.spacing.lg, fontSize: 14, color: theme.colors.onSurface },
  addBtn: { width: 48, height: 48, borderRadius: theme.radius.md, backgroundColor: theme.colors.brandPrimary, alignItems: "center", justifyContent: "center" },
  empty: { textAlign: "center", color: theme.colors.muted, marginTop: theme.spacing.xxl },
}));

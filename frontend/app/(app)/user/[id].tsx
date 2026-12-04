import { View, Text, ScrollView, Pressable, ActivityIndicator, Linking } from "react-native";
import { SafeAreaView } from "react-native-safe-area-context";
import { useLocalSearchParams, useRouter } from "expo-router";
import { useEffect, useState } from "react";
import Ionicons from "@react-native-vector-icons/ionicons";
import dayjs from "dayjs";

import { theme, themed } from "@/src/theme";
import { Button } from "@/src/ui";
import { OpenSign } from "@/src/OpenSign";
import { api, authStore } from "@/src/api";
import { promptForPushAfterAction } from "@/src/push";
import { Avatar } from "@/src/Avatars";
import { toast } from "@/src/toast";
import { ReportSheet, confirmAction } from "@/src/safety";
import * as Haptics from "expo-haptics";
import { ReplyBadge } from "@/src/market-ui";
import { ProBadge } from "@/src/pro";

const money = (c: number) => c === 0 ? "Free" : `$${(c / 100).toFixed(0)}`;

export default function PublicProfile() {
  const { id } = useLocalSearchParams<{ id: string }>();
  const router = useRouter();
  const [p, setP] = useState<any>(null);
  const [me, setMe] = useState<any>(null);
  const [err, setErr] = useState("");
  const [reportOpen, setReportOpen] = useState(false);
  const [blocked, setBlocked] = useState(false);
  const [fav, setFav] = useState(false);

  useEffect(() => {
    authStore.getUser().then(setMe);
    api(`/users/${id}`).then(setP).catch((e) => setErr(e.message));
    api(`/blocks/status/${id}`).then((r) => setBlocked(r.blocked)).catch(() => {});
    api(`/favorites/providers/${id}`).then((r) => setFav(r.favorite)).catch(() => {});
  }, [id]);

  const message = async () => {
    try {
      await api("/messages", { method: "POST", body: JSON.stringify({ to_user_id: id, text: `Hey ${p.display_name.split(" ")[0]}! 👋` }) });
      router.push("/(app)/(tabs)/messages");
      promptForPushAfterAction("message");
    } catch (e: any) { toast.error(e.message); }
  };

  if (err) return <SafeAreaView style={styles.safe} edges={["top"]}><Header onBack={() => router.back()} /><Text style={styles.empty}>{err}</Text></SafeAreaView>;
  if (!p) return <SafeAreaView style={styles.safe}><ActivityIndicator color={theme.colors.brandPrimary} style={{ marginTop: 80 }} /></SafeAreaView>;

  const isMe = me?.id === p.id;
  return (
    <SafeAreaView style={styles.safe} edges={["top"]} testID="public-profile-screen">
      <Header onBack={() => router.back()} />
      <ScrollView contentContainerStyle={{ padding: theme.spacing.lg, gap: theme.spacing.lg, paddingBottom: 60 }}>
        <View style={styles.banner}>
          <Avatar person={p} size={88} />
          <View style={{ flexDirection: "row", alignItems: "center", gap: 6 }}>
            <Text style={styles.name} testID="profile-name">{p.display_name}</Text>
            {p.verified_school && <Ionicons name="shield-checkmark" size={20} color={theme.colors.brandPrimary} />}
            {p.is_pro ? <ProBadge testID="profile-pro-badge" /> : null}
          </View>
          <OpenSign status={p.order_status} testID="profile-open-sign" center />
          {p.institution_name ? <Text style={styles.inst}>{p.institution_name}</Text> : null}
          {p.bio ? <Text style={styles.bio}>{p.bio}</Text> : null}
          {p.offer ? <Text style={styles.bio} testID="profile-offer"><Text style={{ fontWeight: "800" }}>What I offer: </Text>{p.offer}</Text> : null}
          {p.skills?.length ? <Text style={[styles.since, { textTransform: "none" }]} testID="profile-skills">{p.skills.join(" · ")}</Text> : null}
          {p.website ? (
            <Pressable testID="profile-website" style={styles.siteBtn} onPress={() => confirmAction("You're leaving uRezource", `Open ${p.website}?`, "Open", () => Linking.openURL(p.website))}>
              <Ionicons name="globe-outline" size={18} color={theme.colors.brandPrimary} />
              <View style={{ flex: 1 }}>
                <Text style={styles.siteLabel}>Business website</Text>
                <Text style={styles.siteHost} numberOfLines={1}>{p.website.replace(/^https:\/\//, "").replace(/^www\./, "").split("/")[0]}</Text>
              </View>
              <Ionicons name="open-outline" size={16} color={theme.colors.muted} />
            </Pressable>
          ) : null}
          {p.favorites_count ? <Text style={[styles.since, { textTransform: "none" }]} testID="profile-fav-count">♥ {p.favorites_count} student{p.favorites_count > 1 ? "s" : ""} favourited</Text> : null}
          {!isMe && (
            <Pressable testID="profile-favorite-btn" style={styles.reportRow} onPress={async () => {
              try { const r = await api(`/favorites/providers/${id}`, { method: "POST" }); setFav(r.favorite);
                setP((cur: any) => ({ ...cur, favorites_count: Math.max(0, (cur.favorites_count || 0) + (r.favorite ? 1 : -1)) })); Haptics.selectionAsync().catch(() => {}); } catch (e: any) { toast.error(e.message); }
            }}>
              <Ionicons name={fav ? "heart" : "heart-outline"} size={18} color={theme.colors.error} />
              <Text style={styles.reportText}>{fav ? "Favourited" : "Favourite this Rezourcer"}</Text>
            </Pressable>
          )}
          <Text style={styles.since}>Member since {dayjs(p.created_at).format("MMM YYYY")} · {p.role_mode}</Text>
          {!isMe && !blocked && <Button title="Message" variant="outline" onPress={message} style={{ marginTop: theme.spacing.sm, alignSelf: "stretch" }} testID="profile-message-btn" />}
          {!isMe && (blocked ? (
            <Button title="Unblock" variant="ghost" testID="profile-unblock-btn" onPress={async () => { await api(`/blocks/${id}`, { method: "DELETE" }); setBlocked(false); toast.success("Unblocked"); }} />
          ) : (
            <Pressable onPress={() => setReportOpen(true)} style={styles.reportRow} testID="profile-report-btn">
              <Ionicons name="flag-outline" size={16} color={theme.colors.onSurfaceSecondary} />
              <Text style={styles.reportText}>Report or block</Text>
            </Pressable>
          ))}
          <ReplyBadge minutes={p.stats.reply_minutes} />
        </View>

        <View style={styles.statsRow}>
          <Stat label="Rating" value={p.stats.rating_count ? `${p.stats.rating_avg.toFixed(1)} ★` : "—"} />
          <Stat label="Reviews" value={String(p.stats.rating_count)} />
          <Stat label="Completed" value={String(p.stats.completed_bookings)} />
          <Stat label="Guides" value={String(p.stats.guides)} />
        </View>

        <Section title={`Listings (${p.listings.length})`} empty="No active listings.">
          {p.listings.map((l: any) => (
            <Pressable key={l.id} onPress={() => router.push(`/listing/${l.id}`)} style={styles.item} testID={`profile-listing-${l.id}`}>
              <View style={{ flex: 1 }}><Text style={styles.itemTitle} numberOfLines={1}>{l.title}</Text><Text style={styles.itemMeta}>{money(l.price_cents)} · {l.listing_type}</Text></View>
              <Ionicons name="chevron-forward" size={18} color={theme.colors.muted} />
            </Pressable>
          ))}
        </Section>

        <Section title={`Guides (${p.guides.length})`} empty="No guides yet.">
          {p.guides.map((g: any) => (
            <Pressable key={g.id} onPress={() => router.push(`/(app)/guide/${g.id}` as any)} style={styles.item} testID={`profile-guide-${g.id}`}>
              <View style={{ flex: 1 }}><Text style={styles.itemTitle} numberOfLines={1}>{g.title}</Text><Text style={styles.itemMeta}>{g.views} views{g.author_id !== p.id ? " · co-author" : ""}</Text></View>
              <Ionicons name="chevron-forward" size={18} color={theme.colors.muted} />
            </Pressable>
          ))}
        </Section>

        <Section title={`Reviews (${p.reviews.length})`} empty="No reviews yet.">
          {p.reviews.map((r: any) => (
            <View key={r.id} style={styles.review}>
              <View style={{ flexDirection: "row", justifyContent: "space-between" }}>
                <Text style={styles.itemTitle}>{r.reviewer_name}</Text>
                <Text style={{ color: theme.colors.brandSecondary }}>{"★".repeat(r.rating)}</Text>
              </View>
              {r.comment ? <Text style={styles.itemMeta}>{r.comment}</Text> : null}
            </View>
          ))}
        </Section>
      </ScrollView>
      <ReportSheet visible={reportOpen} onClose={() => setReportOpen(false)} targetType="user" targetId={p.id} userId={p.id} userName={p.display_name} onBlocked={() => setBlocked(true)} />
    </SafeAreaView>
  );
}

function Header({ onBack }: { onBack: () => void }) {
  return (
    <View style={styles.header}>
      <Pressable onPress={onBack} hitSlop={10} testID="profile-back"><Ionicons name="chevron-back" size={26} color={theme.colors.onSurface} /></Pressable>
      <Text style={styles.headerTitle}>Profile</Text>
      <View style={{ width: 26 }} />
    </View>
  );
}
function Stat({ label, value }: { label: string; value: string }) {
  return <View style={styles.stat}><Text style={styles.statVal}>{value}</Text><Text style={styles.statLabel}>{label}</Text></View>;
}
function Section({ title, empty, children }: any) {
  const has = Array.isArray(children) ? children.length > 0 : !!children;
  return (
    <View style={styles.card}>
      <Text style={styles.sectionTitle}>{title}</Text>
      {has ? children : <Text style={styles.itemMeta}>{empty}</Text>}
    </View>
  );
}

const styles = themed(() => ({
  siteBtn: { flexDirection: "row", alignItems: "center", gap: 10, minHeight: 52, paddingHorizontal: 14, marginTop: 8, borderRadius: 14, borderWidth: 1, borderColor: theme.colors.border, backgroundColor: theme.colors.surfaceSecondary, alignSelf: "stretch" },
  siteLabel: { fontSize: 12, fontWeight: "700", color: theme.colors.onSurfaceSecondary },
  siteHost: { fontSize: 15, fontWeight: "700", color: theme.colors.brandPrimary },
  safe: { flex: 1, backgroundColor: theme.colors.surface },
  reportRow: { flexDirection: "row", alignItems: "center", gap: 6, minHeight: 44, justifyContent: "center" },
  reportText: { color: theme.colors.onSurfaceSecondary, fontSize: 13, fontWeight: "600" },
  header: { flexDirection: "row", alignItems: "center", justifyContent: "space-between", paddingHorizontal: theme.spacing.lg, paddingVertical: theme.spacing.md },
  headerTitle: { fontSize: 16, fontWeight: "700", color: theme.colors.onSurfaceSecondary },
  banner: { alignItems: "center", padding: theme.spacing.xl, backgroundColor: theme.colors.brandTertiary, borderRadius: theme.radius.lg, gap: 6 },
  name: { fontSize: 22, fontWeight: "800", color: theme.colors.onSurface },
  inst: { fontSize: 13, color: theme.colors.onBrandTertiary, fontWeight: "600" },
  bio: { fontSize: 14, color: theme.colors.onSurfaceSecondary, textAlign: "center", marginTop: 4 },
  since: { fontSize: 12, color: theme.colors.muted, textTransform: "capitalize" },
  statsRow: { flexDirection: "row", gap: theme.spacing.sm },
  stat: { flex: 1, padding: theme.spacing.md, backgroundColor: theme.colors.surfaceSecondary, borderRadius: theme.radius.md, alignItems: "center" },
  statVal: { fontSize: 17, fontWeight: "800", color: theme.colors.onSurface },
  statLabel: { fontSize: 11, color: theme.colors.muted, marginTop: 2 },
  card: { backgroundColor: theme.colors.surfaceSecondary, borderRadius: theme.radius.lg, borderWidth: 1, borderColor: theme.colors.border, padding: theme.spacing.lg },
  sectionTitle: { fontSize: 16, fontWeight: "700", color: theme.colors.onSurface, marginBottom: theme.spacing.sm },
  item: { flexDirection: "row", alignItems: "center", gap: theme.spacing.sm, paddingVertical: theme.spacing.md, borderTopWidth: 1, borderTopColor: theme.colors.border },
  itemTitle: { fontSize: 14, fontWeight: "600", color: theme.colors.onSurface },
  itemMeta: { fontSize: 12, color: theme.colors.onSurfaceSecondary, marginTop: 2 },
  review: { paddingVertical: theme.spacing.md, borderTopWidth: 1, borderTopColor: theme.colors.border, gap: 4 },
  empty: { textAlign: "center", color: theme.colors.muted, marginTop: theme.spacing.xxl },
}));

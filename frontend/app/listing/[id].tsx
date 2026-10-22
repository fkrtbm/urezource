import { View, Text, StyleSheet, ScrollView, Pressable, ActivityIndicator, Share, Platform } from "react-native";
import { SafeAreaView } from "react-native-safe-area-context";
import { useLocalSearchParams, useRouter } from "expo-router";
import { useEffect, useState } from "react";
import { Image } from "expo-image";
import Ionicons from "@react-native-vector-icons/ionicons";
import * as Haptics from "expo-haptics";
import * as Clipboard from "expo-clipboard";

import { theme } from "@/src/theme";
import { Button } from "@/src/ui";
import { api, authStore } from "@/src/api";
import { promptForPushAfterAction } from "@/src/push";
import { fileUrl } from "@/src/uploads";
import { toast } from "@/src/toast";

const money = (c: number) => c === 0 ? "Free" : `$${(c / 100).toFixed(2)}`;

export default function ListingDetail() {
  const { id } = useLocalSearchParams<{ id: string }>();
  const router = useRouter();
  const [listing, setListing] = useState<any>(null);
  const [reviews, setReviews] = useState<any[]>([]);
  const [loading, setLoading] = useState(true);
  const [booking, setBooking] = useState(false);
  const [uid, setUid] = useState("");
  const [fav, setFav] = useState(false);
  const [loadErr, setLoadErr] = useState("");

  useEffect(() => {
    (async () => {
      setUid((await authStore.getUser())?.id || "");
      try {
        const [l, r, f] = await Promise.all([api(`/listings/${id}`), api(`/listings/${id}/reviews`), api("/favorites/ids").catch(() => ({ ids: [] }))]);
        setListing(l); setReviews(r); setFav(f.ids.includes(id));
      } catch (e: any) { setLoadErr(e.message); }
      finally { setLoading(false); }
    })();
  }, [id]);

  const onBook = async () => {
    if (!listing) return;
    await Haptics.notificationAsync(Haptics.NotificationFeedbackType.Success);
    setBooking(true);
    try {
      const b = await api("/bookings", { method: "POST", body: JSON.stringify({ listing_id: listing.id }) });
      router.push(`/(app)/booking/${b.id}`);
      promptForPushAfterAction("booking");
    } catch (e: any) { toast.error(e.message); }
    finally { setBooking(false); }
  };

  const onMessage = async () => {
    if (!listing) return;
    try {
      await api("/messages", { method: "POST", body: JSON.stringify({ to_user_id: listing.provider_id, listing_id: listing.id, text: `Hey, interested in "${listing.title}"!` }) });
      router.push("/(app)/(tabs)/messages");
      promptForPushAfterAction("message");
    } catch (e: any) { toast.error(e.message); }
  };

  const onFav = async () => {
    setFav((f) => !f);
    try { const r = await api(`/favorites/${listing.id}`, { method: "POST" }); setFav(r.favorited); toast.success(r.favorited ? "Saved to your favourites" : "Removed from favourites"); }
    catch (e: any) { setFav((f) => !f); toast.error(e.message); }
    Haptics.impactAsync(Haptics.ImpactFeedbackStyle.Light).catch(() => {});
  };
  const onReport = async () => {
    try { await api("/reports", { method: "POST", body: JSON.stringify({ target_type: "listing", target_id: listing.id, reason: "Reported by user" }) }); toast.success("Reported. Thanks for keeping uRezource safe."); }
    catch (e: any) { toast.error(e.message); }
  };
  const onShare = async () => {
    try {
      const s = await api(`/listings/${listing.id}/share`);
      const shareUrl = s.url;
      if (Platform.OS === "web") {
        if (typeof navigator !== "undefined" && (navigator as any).share) {
          await (navigator as any).share({ title: listing.title, url: shareUrl });
        } else {
          await Clipboard.setStringAsync(shareUrl);
          toast.success("Link copied to clipboard!");
        }
      } else {
        await Share.share({ message: `${listing.title} · uRezource\n${shareUrl}`, url: shareUrl });
      }
      await Haptics.impactAsync(Haptics.ImpactFeedbackStyle.Medium);
    } catch (e: any) { toast.error(e.message); }
  };

  if (loading) return <SafeAreaView style={styles.safe}><ActivityIndicator color={theme.colors.brandPrimary} style={{ marginTop: 100 }} /></SafeAreaView>;
  if (!listing) return (
    <SafeAreaView style={styles.safe} edges={["top"]}>
      <Pressable onPress={() => router.back()} style={{ padding: theme.spacing.lg }}><Ionicons name="chevron-back" size={24} color={theme.colors.onSurface} /></Pressable>
      <View style={{ alignItems: "center", padding: theme.spacing.xl, gap: theme.spacing.sm }}>
        <Ionicons name="alert-circle-outline" size={56} color={theme.colors.muted} />
        <Text style={{ color: theme.colors.onSurface, fontWeight: "700", fontSize: 18 }}>Listing unavailable</Text>
        <Text style={{ color: theme.colors.onSurfaceSecondary, textAlign: "center" }}>{loadErr || "This listing was removed or doesn't exist."}</Text>
      </View>
    </SafeAreaView>
  );

  const fee = Math.round(listing.price_cents * 0.20);
  const total = listing.price_cents + fee;
  const isOwner = uid === listing.provider_id;

  return (
    <SafeAreaView style={styles.safe} edges={["top"]} testID="listing-detail-screen">
      <ScrollView contentContainerStyle={{ paddingBottom: 140 }}>
        <View style={styles.hero}>
          {listing.photos?.[0] ? (
            <Image source={{ uri: fileUrl(listing.photos[0]) }} style={StyleSheet.absoluteFill} contentFit="cover" />
          ) : (
            <Ionicons name={listing.listing_type === "service" ? "briefcase" : listing.listing_type === "rental" ? "cube" : "book"} size={80} color={theme.colors.brandPrimary} />
          )}
          {listing.photos?.[0] && <View style={styles.heroScrim} />}
          <View style={styles.heroActions}>
            <Pressable testID="back-btn" onPress={() => router.back()} style={styles.floatBtn}><Ionicons name="chevron-back" size={22} color={theme.colors.onSurface} /></Pressable>
            <View style={{ flexDirection: "row", gap: theme.spacing.sm }}>
              <Pressable testID="share-btn" onPress={onShare} style={styles.floatBtn}><Ionicons name="share-outline" size={20} color={theme.colors.onSurface} /></Pressable>
              <Pressable testID="fav-btn" onPress={onFav} style={styles.floatBtn}><Ionicons name={fav ? "heart" : "heart-outline"} size={22} color={fav ? theme.colors.error : theme.colors.onSurface} /></Pressable>
              <Pressable testID="report-btn" onPress={onReport} style={styles.floatBtn}><Ionicons name="flag-outline" size={20} color={theme.colors.onSurface} /></Pressable>
            </View>
          </View>
        </View>

        <View style={{ padding: theme.spacing.lg, gap: theme.spacing.md }}>
          <View style={styles.badge}><Text style={styles.badgeText}>{listing.listing_type.toUpperCase()}</Text></View>
          <Text style={styles.title}>{listing.title}</Text>
          <View style={{ flexDirection: "row", alignItems: "center", gap: theme.spacing.sm }}>
            <Text style={styles.price}>{money(listing.price_cents)}</Text>
            {listing.rating_count > 0 && (
              <View style={{ flexDirection: "row", alignItems: "center", gap: 4 }}>
                <Ionicons name="star" size={14} color={theme.colors.brandSecondary} />
                <Text style={{ color: theme.colors.onSurfaceSecondary }}>{listing.rating_avg.toFixed(1)} · {listing.rating_count} reviews</Text>
              </View>
            )}
          </View>

          {listing.status !== "active" && (
            <View style={styles.statusNote} testID="listing-status-note">
              <Ionicons name="information-circle" size={16} color={theme.colors.warning} />
              <Text style={{ color: theme.colors.warning, fontWeight: "600", fontSize: 13, flex: 1 }}>
                {listing.status === "paused" ? "This listing is paused and hidden from Explore." : listing.status === "held" ? "This listing is awaiting a safety review before it goes live." : "This listing is no longer available."}
              </Text>
            </View>
          )}
          <Pressable style={styles.providerRow} onPress={() => router.push(`/(app)/user/${listing.provider_id}` as any)} testID="provider-link">
            <View style={styles.avatar}><Text style={styles.avatarText}>{listing.provider_name[0]}</Text></View>
            <View style={{ flex: 1 }}>
              <Text style={styles.provName}>{listing.provider_name}</Text>
              <Text style={styles.provMeta}>{listing.institution_name || "Independent"} · View profile</Text>
            </View>
            <Ionicons name="chevron-forward" size={18} color={theme.colors.muted} />
          </Pressable>

          <Text style={styles.section}>About</Text>
          <Text style={styles.body}>{listing.description}</Text>
          {listing.location && <Text style={styles.meta}><Ionicons name="location" size={12} /> {listing.location}</Text>}
          {listing.availability && <Text style={styles.meta}><Ionicons name="time" size={12} /> {listing.availability}</Text>}
          <Text style={styles.meta}>Cancellation: {listing.cancellation_policy}</Text>

          {listing.price_cents > 0 && (
            <View style={styles.summaryCard}>
              <Text style={styles.summaryTitle}>Price breakdown</Text>
              <View style={styles.summaryRow}><Text style={styles.sumText}>Subtotal</Text><Text style={styles.sumText}>{money(listing.price_cents)}</Text></View>
              <View style={styles.summaryRow}><Text style={styles.sumText}>Platform fee (20%)</Text><Text style={styles.sumText}>{money(fee)}</Text></View>
              <View style={[styles.summaryRow, { borderTopWidth: 1, borderTopColor: theme.colors.border, paddingTop: theme.spacing.sm }]}><Text style={[styles.sumText, { fontWeight: "700" }]}>Total</Text><Text style={{ fontWeight: "800", color: theme.colors.brandPrimary, fontSize: 16 }}>{money(total)}</Text></View>
            </View>
          )}

          <Text style={styles.section}>Reviews ({reviews.length})</Text>
          {reviews.length === 0 ? <Text style={styles.meta}>No reviews yet.</Text> :
            reviews.slice(0, 5).map((r) => (
              <View key={r.id} style={styles.review}>
                <View style={{ flexDirection: "row", justifyContent: "space-between" }}>
                  <Text style={{ fontWeight: "700", color: theme.colors.onSurface }}>{r.reviewer_name}</Text>
                  <Text style={{ color: theme.colors.brandSecondary }}>{"★".repeat(r.rating)}</Text>
                </View>
                <Text style={styles.reviewComment}>{r.comment}</Text>
              </View>
            ))
          }
        </View>
      </ScrollView>

      <View style={styles.stickyFooter}>
        {isOwner ? (
          <Button title="Edit listing" onPress={() => router.push({ pathname: "/(app)/create-listing", params: { id: listing.id } } as any)} testID="listing-edit-btn" style={{ flex: 1 }} />
        ) : (
          <>
            <Button title="Message" variant="outline" onPress={onMessage} testID="listing-message-btn" style={{ flex: 1 }} />
            {listing.status === "active" && <Button title={listing.price_cents === 0 ? "Get it" : "Book now"} onPress={onBook} loading={booking} testID="listing-book-btn" style={{ flex: 1 }} />}
          </>
        )}
      </View>
    </SafeAreaView>
  );
}

const styles = StyleSheet.create({
  safe: { flex: 1, backgroundColor: theme.colors.surface },
  hero: { height: 260, backgroundColor: theme.colors.brandTertiary, alignItems: "center", justifyContent: "center", position: "relative", overflow: "hidden" },
  heroScrim: { position: "absolute", top: 0, left: 0, right: 0, bottom: 0, backgroundColor: "rgba(0,0,0,0.25)" },
  heroActions: { position: "absolute", top: theme.spacing.lg, left: theme.spacing.lg, right: theme.spacing.lg, flexDirection: "row", justifyContent: "space-between" },
  floatBtn: { width: 40, height: 40, borderRadius: 20, backgroundColor: theme.colors.glassLight, borderWidth: 1, borderColor: theme.colors.glassBorder, alignItems: "center", justifyContent: "center" },
  statusNote: { flexDirection: "row", alignItems: "center", gap: 8, padding: theme.spacing.md, borderRadius: theme.radius.md, backgroundColor: theme.colors.surfaceSecondary, borderWidth: 1, borderColor: theme.colors.border },
  sumText: { color: theme.colors.onSurface },
  badge: { alignSelf: "flex-start", backgroundColor: theme.colors.brandTertiary, paddingHorizontal: 10, paddingVertical: 4, borderRadius: theme.radius.pill },
  badgeText: { fontSize: 10, fontWeight: "800", color: theme.colors.onBrandTertiary, letterSpacing: 0.5 },
  title: { fontSize: 24, fontWeight: "800", color: theme.colors.onSurface, letterSpacing: -0.5, lineHeight: 30 },
  price: { fontSize: 22, fontWeight: "800", color: theme.colors.brandPrimary },
  providerRow: { flexDirection: "row", alignItems: "center", gap: theme.spacing.md, padding: theme.spacing.md, backgroundColor: theme.colors.surfaceSecondary, borderRadius: theme.radius.md },
  avatar: { width: 44, height: 44, borderRadius: 22, backgroundColor: theme.colors.brandPrimary, alignItems: "center", justifyContent: "center" },
  avatarText: { color: theme.colors.onBrandPrimary, fontWeight: "800", fontSize: 18 },
  provName: { fontWeight: "700", fontSize: 15, color: theme.colors.onSurface },
  provMeta: { fontSize: 12, color: theme.colors.onSurfaceSecondary },
  section: { fontSize: 18, fontWeight: "700", color: theme.colors.onSurface, marginTop: theme.spacing.sm },
  body: { fontSize: 14, lineHeight: 22, color: theme.colors.onSurfaceSecondary },
  meta: { fontSize: 13, color: theme.colors.onSurfaceSecondary },
  summaryCard: { padding: theme.spacing.md, backgroundColor: theme.colors.brandTertiary, borderRadius: theme.radius.md, gap: theme.spacing.sm },
  summaryTitle: { fontWeight: "700", marginBottom: theme.spacing.xs, color: theme.colors.onSurface },
  summaryRow: { flexDirection: "row", justifyContent: "space-between" },
  review: { padding: theme.spacing.md, backgroundColor: theme.colors.surfaceSecondary, borderRadius: theme.radius.md, gap: 4 },
  reviewComment: { fontSize: 13, color: theme.colors.onSurfaceSecondary },
  stickyFooter: { position: "absolute", bottom: 0, left: 0, right: 0, flexDirection: "row", gap: theme.spacing.sm, padding: theme.spacing.lg, backgroundColor: theme.colors.surface, borderTopWidth: 1, borderTopColor: theme.colors.border },
});

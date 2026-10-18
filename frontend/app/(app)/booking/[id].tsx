import { View, Text, StyleSheet, ScrollView, Pressable, TextInput, ActivityIndicator, Platform, Alert } from "react-native";
import { SafeAreaView } from "react-native-safe-area-context";
import { useLocalSearchParams, useRouter } from "expo-router";
import { useEffect, useState } from "react";
import Ionicons from "@react-native-vector-icons/ionicons";
import * as Haptics from "expo-haptics";
import * as WebBrowser from "expo-web-browser";

import { theme } from "@/src/theme";
import { Button, Card } from "@/src/ui";
import { api, authStore } from "@/src/api";
import { toast } from "@/src/toast";

const money = (c: number) => c === 0 ? "Free" : `$${(c / 100).toFixed(2)}`;

export default function BookingDetail() {
  const { id } = useLocalSearchParams<{ id: string }>();
  const router = useRouter();
  const [b, setB] = useState<any>(null);
  const [loading, setLoading] = useState(true);
  const [busy, setBusy] = useState(false);
  const [uid, setUid] = useState("");
  const [rating, setRating] = useState(5);
  const [comment, setComment] = useState("");

  const load = async () => {
    try { setB(await api(`/bookings/${id}`)); }
    catch { setB(null); }
    finally { setLoading(false); }
  };

  useEffect(() => { authStore.getUser().then((u) => setUid(u?.id || "")); load(); }, [id]);

  const pay = async () => {
    setBusy(true);
    try {
      // Try real Stripe checkout first; fall back to mock if provider not onboarded
      try {
        const s = await api(`/bookings/${id}/checkout`, { method: "POST" });
        await WebBrowser.openBrowserAsync(s.url);
        setTimeout(load, 2000);
        return;
      } catch (e: any) {
        // Provider not connected to Stripe — use mock pay for demo
        if (String(e.message).includes("not connected") || String(e.message).includes("not configured")) {
          await api(`/bookings/${id}/pay`, { method: "POST" });
          await Haptics.notificationAsync(Haptics.NotificationFeedbackType.Success);
          await load();
          return;
        }
        throw e;
      }
    } catch (e: any) { toast.error(e.message); }
    finally { setBusy(false); }
  };
  const complete = async () => {
    setBusy(true);
    try { await api(`/bookings/${id}/complete`, { method: "POST" }); await load(); toast.success("Marked as completed"); }
    catch (e: any) { toast.error(e.message); } finally { setBusy(false); }
  };
  const cancel = () => {
    const paid = b?.payment_status === "paid";
    const msg = paid ? "Cancel this booking? The payment will be refunded in full." : "Cancel this booking?";
    const doIt = async () => {
      setBusy(true);
      try { await api(`/bookings/${id}/cancel`, { method: "POST" }); await load(); toast.success(paid ? "Booking cancelled — refund issued" : "Booking cancelled"); }
      catch (e: any) { toast.error(e.message); } finally { setBusy(false); }
    };
    if (Platform.OS === "web") { if (confirm(msg)) doIt(); return; }
    Alert.alert("Cancel booking", msg, [{ text: "Keep it", style: "cancel" }, { text: "Cancel booking", style: "destructive", onPress: doIt }]);
  };
  const review = async () => {
    setBusy(true);
    try { await api("/reviews", { method: "POST", body: JSON.stringify({ booking_id: id, rating, comment }) }); await load(); toast.success("Thanks for your review!"); }
    catch (e: any) { toast.error(e.message); } finally { setBusy(false); }
  };

  if (loading) return <SafeAreaView style={styles.safe}><ActivityIndicator color={theme.colors.brandPrimary} style={{ marginTop: 100 }} /></SafeAreaView>;
  if (!b) return (
    <SafeAreaView style={styles.safe} edges={["top"]}>
      <Pressable onPress={() => router.back()} style={styles.back}><Ionicons name="chevron-back" size={24} color={theme.colors.onSurface} /></Pressable>
      <Text style={{ padding: 24, color: theme.colors.onSurfaceSecondary, textAlign: "center" }}>Booking not found.</Text>
    </SafeAreaView>
  );

  const isCustomer = uid === b.customer_id;

  return (
    <SafeAreaView style={styles.safe} edges={["top"]} testID="booking-detail">
      <ScrollView contentContainerStyle={{ padding: theme.spacing.lg, gap: theme.spacing.md }}>
        <Pressable onPress={() => router.back()} style={styles.back}><Ionicons name="chevron-back" size={24} color={theme.colors.onSurface} /></Pressable>
        <Text style={styles.title}>{b.listing_title}</Text>
        <Text style={styles.meta}>{isCustomer ? `Provider: ${b.provider_name}` : `Customer: ${b.customer_name}`}</Text>

        <Card>
          <Text style={styles.section}>Status</Text>
          <View style={{ flexDirection: "row", gap: theme.spacing.sm, marginTop: theme.spacing.sm }}>
            <View style={styles.pill}><Text style={styles.pillText}>{b.status.toUpperCase()}</Text></View>
            <View style={[styles.pill, { backgroundColor: b.payment_status === "paid" ? theme.colors.brandTertiary : theme.colors.surfaceSecondary }]}><Text style={[styles.pillText, b.payment_status === "paid" && { color: theme.colors.brandPrimary }]}>{b.payment_status.toUpperCase()}</Text></View>
          </View>
          {b.payment_status === "refunded" && <Text style={styles.refundNote} testID="refund-note">Refund issued{b.stripe_refund_id ? " via Stripe — allow 5–10 business days to appear on the card." : "."}</Text>}
          {b.scheduled_at ? <Text style={styles.meta}>Scheduled: {b.scheduled_at}</Text> : null}
          {b.notes ? <Text style={styles.meta}>Notes: {b.notes}</Text> : null}
        </Card>

        <Card>
          <Text style={styles.section}>Order Summary</Text>
          <View style={styles.row}><Text style={styles.rowText}>Subtotal</Text><Text style={styles.rowText}>{money(b.amount_cents)}</Text></View>
          <View style={styles.row}><Text style={styles.rowText}>Platform fee</Text><Text style={styles.rowText}>{money(b.platform_fee_cents)}</Text></View>
          <View style={[styles.row, { borderTopWidth: 1, borderTopColor: theme.colors.border, paddingTop: theme.spacing.sm, marginTop: theme.spacing.sm }]}>
            <Text style={[styles.rowText, { fontWeight: "700" }]}>Total</Text>
            <Text style={{ fontWeight: "800", color: theme.colors.brandPrimary, fontSize: 17 }}>{money(b.amount_cents + b.platform_fee_cents)}</Text>
          </View>
        </Card>

        {isCustomer && b.payment_status === "unpaid" && b.status !== "cancelled" && (
          <Button title={`Pay ${money(b.amount_cents + b.platform_fee_cents)}`} onPress={pay} loading={busy} testID="pay-btn" />
        )}
        {b.status === "confirmed" && <Button title="Mark as completed" onPress={complete} loading={busy} variant="secondary" testID="complete-btn" />}
        {(b.status === "pending" || b.status === "confirmed") && <Button title={b.payment_status === "paid" ? "Cancel & refund" : "Cancel booking"} onPress={cancel} loading={busy} variant="outline" testID="cancel-btn" />}

        {isCustomer && b.status === "completed" && (
          <Card>
            <Text style={styles.section}>Leave a review</Text>
            <View style={{ flexDirection: "row", gap: theme.spacing.sm, marginTop: theme.spacing.md }}>
              {[1, 2, 3, 4, 5].map((n) => (
                <Pressable key={n} onPress={() => setRating(n)} testID={`star-${n}`}>
                  <Ionicons name={n <= rating ? "star" : "star-outline"} size={30} color={theme.colors.brandSecondary} />
                </Pressable>
              ))}
            </View>
            <TextInput style={styles.input} placeholder="Share your experience" placeholderTextColor={theme.colors.muted} value={comment} onChangeText={setComment} multiline testID="review-comment" />
            <Button title="Submit review" onPress={review} loading={busy} testID="submit-review-btn" style={{ marginTop: theme.spacing.md }} />
          </Card>
        )}

        <Text style={styles.note}>Real Stripe Connect payments — providers must complete payout onboarding first. If not, we fall back to demo mode.</Text>
      </ScrollView>
    </SafeAreaView>
  );
}

const styles = StyleSheet.create({
  safe: { flex: 1, backgroundColor: theme.colors.surface },
  back: { padding: theme.spacing.sm, alignSelf: "flex-start" },
  title: { fontSize: 24, fontWeight: "800", color: theme.colors.onSurface, letterSpacing: -0.5 },
  meta: { fontSize: 14, color: theme.colors.onSurfaceSecondary },
  section: { fontSize: 16, fontWeight: "700", color: theme.colors.onSurface },
  row: { flexDirection: "row", justifyContent: "space-between", marginTop: theme.spacing.sm },
  pill: { backgroundColor: theme.colors.surfaceSecondary, paddingHorizontal: 12, paddingVertical: 5, borderRadius: theme.radius.pill },
  pillText: { fontSize: 11, fontWeight: "700", color: theme.colors.onSurfaceSecondary },
  input: { borderWidth: 1, borderColor: theme.colors.border, borderRadius: theme.radius.md, padding: theme.spacing.md, marginTop: theme.spacing.md, minHeight: 80, textAlignVertical: "top", color: theme.colors.onSurface, backgroundColor: theme.colors.surfaceTertiary },
  rowText: { color: theme.colors.onSurface },
  refundNote: { fontSize: 12, color: theme.colors.brandSecondary, marginTop: theme.spacing.sm },
  note: { fontSize: 11, color: theme.colors.muted, textAlign: "center", marginTop: theme.spacing.md },
});

import { View, Text, ScrollView, Pressable, TextInput, ActivityIndicator, Platform } from "react-native";
import { SafeAreaView } from "react-native-safe-area-context";
import { useLocalSearchParams, useRouter, useFocusEffect } from "expo-router";
import { useCallback, useEffect, useState } from "react";
import Ionicons from "@react-native-vector-icons/ionicons";
import * as Haptics from "expo-haptics";
import { payInApp } from "@/src/stripePay";

import { theme, themed } from "@/src/theme";
import { Button, Card } from "@/src/ui";
import { api, authStore } from "@/src/api";
import { toast } from "@/src/toast";
import { Sheet } from "@/src/Sheet";
import { confirmAction } from "@/src/safety";
import { canAddToCalendar, addBookingToCalendar } from "@/src/calendar";
import { money, fmtSlot, fmtDate, fmtTime, ProtectionBadge, Timeline, TipPicker, DisputeSheet, MeetupSpotsSheet, PhotoStrip } from "@/src/booking-ui";

const payLabel = (cents: number, sample?: boolean) => (sample ? "Confirm sample booking" : cents === 0 ? "Confirm free booking" : `Pay ${money(cents)}`);

export default function BookingDetail() {
  const { id } = useLocalSearchParams<{ id: string }>();
  const router = useRouter();
  const [b, setB] = useState<any>(null);
  const [loading, setLoading] = useState(true);
  const [busy, setBusy] = useState("");
  const [uid, setUid] = useState("");
  const [rating, setRating] = useState(5);
  const [comment, setComment] = useState("");
  const [payOpen, setPayOpen] = useState(false);
  const [tipOpen, setTipOpen] = useState(false);
  const [tip, setTip] = useState(0);
  const [disputeOpen, setDisputeOpen] = useState(false);
  const [spotsOpen, setSpotsOpen] = useState(false);
  const [promo, setPromo] = useState("");
  const [disc, setDisc] = useState<any>(null);
  const [promoErr, setPromoErr] = useState("");
  const [checking, setChecking] = useState(false);

  const quote = async (code: string) => {
    setChecking(true); setPromoErr("");
    try { setDisc(await api(`/bookings/${id}/discount?code=${encodeURIComponent(code.trim())}`)); }
    catch (e: any) {
      setPromoErr(e.message);
      if (code) setDisc(await api(`/bookings/${id}/discount`).catch(() => null));
    }
    finally { setChecking(false); }
  };
  const openPay = () => { setTip(0); setPromo(""); setDisc(null); setPromoErr(""); setPayOpen(true); quote(""); };

  const load = useCallback(async () => {
    try {
      let d = await api(`/bookings/${id}`);
      if (((d.stripe_checkout_session_id || d.stripe_pending_pi) && d.payment_status === "unpaid")
        || (d.stripe_tip_session_ids?.length || 0) + (d.stripe_tip_pi_ids?.length || 0) > (d.applied_tip_sessions?.length || 0)) {
        d = await api(`/bookings/${id}/sync-payment`, { method: "POST" }).catch(() => d);
      }
      setB(d);
    }
    catch { setB(null); }
    finally { setLoading(false); }
  }, [id]);

  useEffect(() => { authStore.getUser().then((u) => setUid(u?.id || "")); }, []);
  useFocusEffect(useCallback(() => { load(); }, [load]));

  const run = async (key: string, fn: () => Promise<any>, ok?: string) => {
    setBusy(key);
    try { await fn(); await load(); if (ok) toast.success(ok); Haptics.selectionAsync().catch(() => {}); }
    catch (e: any) { toast.error(e.message); }
    finally { setBusy(""); }
  };
  const post = (path: string, body?: any) => api(`/bookings/${id}/${path}`, { method: "POST", body: body ? JSON.stringify(body) : undefined });

  const pay = async () => {
    const code = disc?.source === "promo" ? disc.code : undefined;
    setBusy("pay");
    try {
      let status = "paid";
      try {
        ({ status } = await payInApp({ sheetPath: `/bookings/${id}/payment-sheet`, checkoutPath: `/bookings/${id}/checkout`, body: { tip_cents: tip, promo_code: code } }));
      } catch (e: any) {
        if (!String(e.message).includes("not configured")) throw e; // real Stripe errors surface; demo fallback only when Stripe is off
        await post("pay", { tip_cents: tip, promo_code: code });
      }
      if (status === "cancelled") return; // sheet closed without paying: stay on checkout so they can try again
      const d = await post("sync-payment").catch(() => null);
      await load();
      setPayOpen(false);
      if (d?.payment_status === "paid") {
        Haptics.notificationAsync(Haptics.NotificationFeedbackType.Success).catch(() => {});
        if (b?.reviewer_demo) toast.show("Sample booking: no card was charged.");
        else toast.success(d.payout_status === "none" ? "Booking confirmed" : "Payment sent 🎉");
      } else if (status === "paid") toast.show("Payment received — confirming with your bank…");
      else toast.show("Finish paying on Stripe's secure page. This booking updates as soon as it's paid.");
    } catch (e: any) { toast.error(e.message); }
    finally { setBusy(""); }
  };

  const sendTip = async () => {
    setBusy("tip");
    try {
      const { status, data } = await payInApp({ sheetPath: `/bookings/${id}/tip`, checkoutPath: `/bookings/${id}/tip`, body: { tip_cents: tip } });
      if (status === "cancelled") return;
      await post("sync-payment").catch(() => null);
      await load();
      setTipOpen(false);
      if (status === "paid" || !data?.url) toast.success("Thanks for tipping!");
      else toast.show("Finish on Stripe's secure page. Your tip shows here once it's paid.");
    } catch (e: any) { toast.error(e.message); }
    finally { setBusy(""); }
  };

  const openChat = async () => {
    const other = uid === b.customer_id ? b.provider_id : b.customer_id;
    setBusy("chat");
    try {
      const convs = await api("/conversations");
      let cid = convs.find((c: any) => c.participants?.includes(other) && c.listing_id === b.listing_id)?.id;
      if (!cid) {
        const m = await api("/messages", { method: "POST", body: JSON.stringify({ to_user_id: other, listing_id: b.listing_id, booking_id: b.id, text: `Hi! I'm messaging about the booking for "${b.listing_title}".` }) });
        cid = m.conversation_id;
      }
      router.push(`/(app)/conversation/${cid}` as any);
    } catch (e: any) { toast.error(e.message); }
    finally { setBusy(""); }
  };

  const cancel = () => {
    const paid = b?.payment_status === "paid";
    confirmAction("Cancel booking", paid ? "Cancel this booking? You'll get a full refund." : "Cancel this booking?", "Cancel booking",
      () => run("cancel", () => post("cancel"), paid ? "Booking cancelled — full refund issued" : "Booking cancelled"));
  };
  const decline = () => confirmAction("Decline booking", "Decline this request? If it's paid, the customer is fully refunded.", "Decline",
    () => run("decline", () => post("decline"), "Booking declined"));
  const confirmDone = () => confirmAction("Confirm it's done?", "This releases the payment to the provider now.", "Confirm & release",
    () => run("confirm", () => post("complete"), "Confirmed — payment released"));

  const suggestSpot = async (s: any) => {
    setSpotsOpen(false);
    const other = uid === b.customer_id ? b.provider_id : b.customer_id;
    try {
      await api("/messages", { method: "POST", body: JSON.stringify({ to_user_id: other, listing_id: b.listing_id, booking_id: b.id, text: `📍 Let's meet at ${s.name} — a safe, public spot on campus.` }) });
      toast.success("Meetup spot sent in chat");
    } catch (e: any) { toast.error(e.message); }
  };

  const review = () => run("review", () => api("/reviews", { method: "POST", body: JSON.stringify({ booking_id: id, rating, comment }) }), "Thanks for your review!");

  if (loading) return <SafeAreaView style={styles.safe}><ActivityIndicator color={theme.colors.brandPrimary} style={{ marginTop: 100 }} /></SafeAreaView>;
  if (!b) return (
    <SafeAreaView style={styles.safe} edges={["top"]}>
      <Pressable onPress={() => router.back()} style={styles.back}><Ionicons name="chevron-back" size={24} color={theme.colors.onSurface} /></Pressable>
      <Text style={{ padding: 24, color: theme.colors.onSurfaceSecondary, textAlign: "center" }}>Booking not found.</Text>
    </SafeAreaView>
  );

  const isCustomer = uid === b.customer_id;
  const isProvider = uid === b.provider_id;
  const v4 = b.fee_model === "v4";
  const serviceFee = v4 ? (b.buyer_fee_cents || 0) : 0;
  const protection = v4 ? (b.protection_cents || 0) : 0;
  const legacyFee = v4 || b.fee_model === "v2" ? 0 : b.platform_fee_cents || 0;
  const base = (b.amount_cents || 0) + legacyFee + serviceFee + protection;
  const total = base - (b.discount_cents || 0) + (b.tip_cents || 0);
  const payDisc = disc?.discount_cents || 0;
  const steps = new Set((b.timeline || []).map((s: any) => s.step));
  const open = ["pending", "accepted", "confirmed", "in_progress"].includes(b.status);
  const paid = b.payment_status === "paid";
  const canCancel = open && !b.dispute_open && !["paid_out", "releasing"].includes(b.payout_status);
  const inPerson = b.listing_type === "rental" || b.listing_type === "service";

  return (
    <SafeAreaView style={styles.safe} edges={["top"]} testID="booking-detail">
      <ScrollView contentContainerStyle={{ padding: theme.spacing.lg, gap: theme.spacing.md, paddingBottom: theme.spacing.xxxl }}>
        <Pressable onPress={() => router.back()} style={styles.back} testID="booking-back"><Ionicons name="chevron-back" size={24} color={theme.colors.onSurface} /></Pressable>
        <Text style={styles.title}>{b.listing_title}</Text>
        <Text style={styles.meta}>{isCustomer ? `Provider: ${b.provider_name}` : `Customer: ${b.customer_name}`}</Text>
        {b.scheduled_at ? <Text style={styles.meta} testID="booking-when"><Ionicons name="time" size={13} /> {fmtSlot(b.scheduled_at)}</Text> : null}
        {b.start_date ? <Text style={styles.meta} testID="booking-when"><Ionicons name="calendar" size={13} /> {fmtDate(b.start_date)} → {fmtDate(b.end_date)}</Text> : null}
        {b.notes ? <Text style={styles.meta}>Notes: {b.notes}</Text> : null}
        {b.package ? <Text style={styles.meta} testID="booking-package"><Ionicons name="pricetags" size={13} /> {b.package.tier[0].toUpperCase() + b.package.tier.slice(1)} package · {b.package.name}</Text> : null}
        {b.answers?.length ? (
          <Card>
            <Text style={styles.section}>Booking questions</Text>
            {b.answers.map((a: any, i: number) => (
              <View key={i} style={{ marginTop: theme.spacing.sm }} testID={`booking-answer-${i}`}>
                <Text style={[styles.rowText, { fontWeight: "700" }]}>{a.question}</Text>
                <Text style={styles.meta}>{a.answer}</Text>
              </View>
            ))}
          </Card>
        ) : null}

        <ProtectionBadge b={b} />
        {b.dispute_photo_urls?.length ? (
          <Card>
            <Text style={styles.section}>Dispute photos</Text>
            <Text style={styles.meta}>Only you, the other person in this booking and uRezource can see these.</Text>
            <PhotoStrip urls={b.dispute_photo_urls} testID="booking-dispute-photos" />
          </Card>
        ) : null}

        <Card>
          <Text style={styles.section}>Progress</Text>
          <View style={{ marginTop: theme.spacing.md }}><Timeline b={b} /></View>
        </Card>

        {/* Provider actions */}
        {isProvider && b.status === "pending" && (
          <View style={styles.rowBtns}>
            <Button title="Decline" variant="outline" onPress={decline} loading={busy === "decline"} style={{ flex: 1 }} testID="decline-btn" />
            <Button title="Accept" onPress={() => run("accept", () => post("accept"), "Booking accepted")} loading={busy === "accept"} style={{ flex: 1 }} testID="accept-btn" />
          </View>
        )}
        {isProvider && paid && ["confirmed", "in_progress"].includes(b.status) && (
          <View style={{ gap: theme.spacing.sm }}>
            {b.listing_type !== "rental" && !steps.has("on_my_way") && !steps.has("started") && (
              <Button title="On my way" variant="outline" onPress={() => run("omw", () => post("progress", { step: "on_my_way" }), "Customer notified")} loading={busy === "omw"} testID="on-my-way-btn" />
            )}
            {b.listing_type === "rental" ? (!steps.has("picked_up") && <Button title="Mark picked up" variant="outline" onPress={() => run("start", () => post("progress", { step: "picked_up" }))} loading={busy === "start"} testID="picked-up-btn" />)
              : (!steps.has("started") && <Button title="Start booking" variant="outline" onPress={() => run("start", () => post("progress", { step: "started" }), "Marked as started")} loading={busy === "start"} testID="start-btn" />)}
            <Button title="Mark as completed" onPress={() => run("complete", () => post("complete"), `Marked complete — payment releases in ${b.hold_days || 3} days`)} loading={busy === "complete"} testID="complete-btn" />
          </View>
        )}

        {/* Customer actions */}
        {isCustomer && b.payment_status === "unpaid" && ["pending", "accepted"].includes(b.status) && (
          <Button title={payLabel(base, b.reviewer_demo)} onPress={openPay} testID="pay-btn" />
        )}
        {isCustomer && paid && ["confirmed", "in_progress", "completed"].includes(b.status) && b.payout_status === "held" && !b.dispute_open && (
          <Button title="Confirm it's done & release payment" onPress={confirmDone} loading={busy === "confirm"} testID="confirm-done-btn" />
        )}
        {b.can_dispute && <Button title="Report a problem" variant="outline" onPress={() => setDisputeOpen(true)} testID="dispute-btn" />}
        {isCustomer && b.status === "completed" && !b.reviewer_demo && ["paid", "partially_refunded"].includes(b.payment_status) && (
          <Button title="Add a tip" variant="secondary" onPress={() => { setTip(0); setTipOpen(true); }} testID="add-tip-btn" />
        )}
        {(isCustomer || isProvider) && (
          <Button title={`Message ${isCustomer ? b.provider_name : b.customer_name}`} variant="outline" onPress={openChat} loading={busy === "chat"} testID="booking-message-btn" />
        )}
        {canAddToCalendar && (isCustomer || isProvider) && ["confirmed", "in_progress"].includes(b.status) && (b.scheduled_at || b.start_date) ? (
          <Button title="Add to calendar" variant="outline" testID="add-calendar-btn"
            onPress={() => addBookingToCalendar(b, isCustomer).catch(() => toast.error("Couldn't open your calendar. Please try again."))} />
        ) : null}
        {isCustomer && ["completed", "cancelled", "declined"].includes(b.status) && (
          <Button title="Book again" variant="secondary" onPress={() => router.push(`/(app)/listing/${b.listing_id}` as any)} testID="book-again-btn" />
        )}

        {inPerson && paid && open && (
          <Pressable style={styles.spotRow} onPress={() => setSpotsOpen(true)} testID="suggest-spot-btn">
            <Ionicons name="location" size={18} color={theme.colors.brandPrimary} />
            <Text style={styles.spotText}>Suggest a safe campus meetup spot</Text>
            <Ionicons name="chevron-forward" size={16} color={theme.colors.muted} />
          </Pressable>
        )}

        <Card>
          <Text style={styles.section}>Order summary</Text>
          <View style={styles.row}><Text style={styles.rowText}>Subtotal</Text><Text style={styles.rowText}>{money(b.amount_cents)}</Text></View>
          {legacyFee ? <View style={styles.row}><Text style={styles.rowText}>Platform fee</Text><Text style={styles.rowText}>{money(legacyFee)}</Text></View> : null}
          {serviceFee ? <View style={styles.row}><Text style={styles.rowText}>Service fee (3%)</Text><Text style={styles.rowText} testID="service-fee">{money(serviceFee)}</Text></View> : null}
          {protection ? <View style={styles.row}><Text style={styles.rowText}>Trust &amp; Protection fee</Text><Text style={styles.rowText} testID="protection-fee">{money(protection)}</Text></View> : null}
          {b.payment_status !== "unpaid" && b.discount_cents && isCustomer ? (
            <View style={styles.row}><Text style={styles.rowText}>{b.discount_label || "Discount"}</Text><Text style={[styles.rowText, { color: theme.colors.success }]} testID="discount-amount">−{money(b.discount_cents)}</Text></View>
          ) : null}
          {b.breakdown && isProvider ? (
            <View style={styles.earn} testID="provider-breakdown">
              {v4 ? (
                <View style={styles.row}><Text style={styles.meta}>uRezource seller fee ({(b.breakdown.cut_bps - 300) / 100}%)</Text><Text style={styles.meta}>−{money(b.breakdown.seller_fee_cents)}</Text></View>
              ) : (
                <>
                  <View style={styles.row}><Text style={styles.meta}>uRezource fee ({b.breakdown.cut_bps / 100}%)</Text><Text style={styles.meta}>−{money(b.breakdown.platform_cut_cents)}</Text></View>
                  <View style={styles.row}><Text style={styles.meta}>Your processing share</Text><Text style={styles.meta}>−{money(b.breakdown.provider_processing_cents)}</Text></View>
                </>
              )}
              <View style={styles.row}><Text style={[styles.rowText, { fontWeight: "700" }]}>You earn</Text><Text style={[styles.total, { color: theme.colors.success }]} testID="provider-net">{money(b.breakdown.net_cents)}</Text></View>
              {b.breakdown.discount_cents ? <Text style={styles.meta} testID="provider-discount-note">The student got {money(b.breakdown.discount_cents)} off ({b.discount_label || "discount"}). uRezource covers it, so your earnings don&apos;t change.</Text> : null}
            </View>
          ) : null}
          {b.tip_cents ? <View style={styles.row}><Text style={styles.rowText}>Tip (100% to provider)</Text><Text style={styles.rowText} testID="tip-amount">{money(b.tip_cents)}</Text></View> : null}
          <View style={[styles.row, styles.totalRow]}>
            <Text style={[styles.rowText, { fontWeight: "700" }]}>Total</Text>
            <Text style={styles.total}>{money(b.payment_status === "unpaid" ? base + (b.tip_cents || 0) : total)}</Text>
          </View>
          {b.refunded_cents ? <Text style={styles.refundNote} testID="refund-note">Refunded {money(b.refunded_cents)}{b.stripe_refund_id ? " — allow 5–10 business days to appear on the card." : "."}</Text> : null}
          {b.paid_out_at ? <Text style={styles.meta}>Paid out {money(b.payout_cents || 0)} · {fmtTime(b.paid_out_at)}</Text> : null}
        </Card>

        {canCancel && <Button title={paid ? "Cancel & get full refund" : "Cancel booking"} onPress={cancel} loading={busy === "cancel"} variant="ghost" testID="cancel-btn" />}

        {isCustomer && b.status === "completed" && !b.reviewed && (
          <Card>
            <Text style={styles.section}>Leave a review</Text>
            <View style={{ flexDirection: "row", gap: theme.spacing.sm, marginTop: theme.spacing.md }}>
              {[1, 2, 3, 4, 5].map((n) => (
                <Pressable key={n} onPress={() => setRating(n)} testID={`star-${n}`} hitSlop={6}>
                  <Ionicons name={n <= rating ? "star" : "star-outline"} size={30} color={theme.colors.brandSecondary} />
                </Pressable>
              ))}
            </View>
            <TextInput style={styles.input} placeholder="Share your experience" placeholderTextColor={theme.colors.muted} value={comment} onChangeText={setComment} multiline testID="review-comment" />
            <Button title="Submit review" onPress={review} loading={busy === "review"} testID="submit-review-btn" style={{ marginTop: theme.spacing.md }} />
          </Card>
        )}
      </ScrollView>

      <Sheet visible={payOpen} onClose={() => setPayOpen(false)} title="Checkout" testID="pay-sheet">
        <ProtectionBadge b={{ payout_status: "none" }} />
        <Text style={styles.section}>Add a tip?</Text>
        <TipPicker base={b.amount_cents} value={tip} onChange={setTip} />
        <Text style={styles.section}>Promo code</Text>
        <View style={styles.promoRow}>
          <TextInput style={styles.promoInput} value={promo} onChangeText={(t) => { setPromo(t.toUpperCase()); setPromoErr(""); }} placeholder="Enter code"
            placeholderTextColor={theme.colors.muted} autoCapitalize="characters" autoCorrect={false} maxLength={20} testID="promo-input"
            onSubmitEditing={() => promo.trim() && quote(promo)} />
          <Button title="Apply" variant="secondary" onPress={() => quote(promo)} disabled={!promo.trim()} loading={checking} testID="promo-apply" />
        </View>
        {promoErr ? (
          <View style={styles.promoErrRow}>
            <Text style={[styles.promoErr, { flex: 1 }]} testID="promo-error">{promoErr === "Not Found" || promoErr.startsWith("Request failed") ? "That promo code isn't valid. Check the spelling or try another code." : promoErr}</Text>
            <Pressable onPress={() => { setPromo(""); setPromoErr(""); }} hitSlop={8} style={styles.promoClear} testID="promo-clear">
              <Text style={styles.promoClearText}>Clear</Text>
            </Pressable>
          </View>
        ) : null}
        <View style={styles.row}><Text style={styles.rowText}>Subtotal</Text><Text style={styles.rowText}>{money(b.amount_cents)}</Text></View>
        {serviceFee ? <View style={styles.row}><Text style={styles.rowText}>Service fee (3%)</Text><Text style={styles.rowText} testID="checkout-service-fee">{money(serviceFee)}</Text></View> : null}
        {protection ? <View style={styles.row}><Text style={styles.rowText}>Trust &amp; Protection fee</Text><Text style={styles.rowText} testID="checkout-protection-fee">{money(protection)}</Text></View> : null}
        {payDisc ? (
          <View style={styles.row}>
            <Text style={[styles.rowText, { color: theme.colors.success, flex: 1 }]} testID="checkout-discount-label">{disc.label}{disc.capped ? " (max for this booking)" : ""}</Text>
            <Text style={[styles.rowText, { color: theme.colors.success }]} testID="checkout-discount">−{money(payDisc)}</Text>
          </View>
        ) : null}
        {tip ? <View style={styles.row}><Text style={styles.rowText}>Tip</Text><Text style={styles.rowText}>{money(tip)}</Text></View> : null}
        <View style={[styles.row, styles.totalRow]}><Text style={[styles.rowText, { fontWeight: "700" }]}>Total</Text><Text style={styles.total} testID="checkout-total">{money(base - payDisc + tip)}</Text></View>
        <View style={styles.wallets} testID="wallet-hint">
          <Ionicons name="logo-apple" size={16} color={theme.colors.onSurfaceSecondary} />
          <Ionicons name="logo-google" size={14} color={theme.colors.onSurfaceSecondary} />
          <Ionicons name="card" size={16} color={theme.colors.onSurfaceSecondary} />
          <Text style={styles.walletText}>{Platform.OS === "web" ? "Pay by card, Apple Pay or Google Pay on Stripe's secure page" : `Pay securely by card or ${Platform.OS === "ios" ? "Apple Pay" : "Google Pay"} without leaving uRezource`}</Text>
        </View>
        {Platform.OS !== "web" && !b.reviewer_demo && base - payDisc + tip > 0 ? <Text style={styles.walletText} testID="save-card-hint">Tick &quot;Save this card&quot; on the next screen to pay in one tap next time. Remove saved cards anytime in Profile.</Text> : null}
        <Button title={payLabel(base - payDisc + tip, b.reviewer_demo)} onPress={pay} loading={busy === "pay"} disabled={checking} testID="pay-confirm-btn" />
      </Sheet>
      <Sheet visible={tipOpen} onClose={() => setTipOpen(false)} title={`Tip ${b.provider_name}`} testID="tip-sheet">
        <TipPicker base={b.amount_cents} value={tip} onChange={setTip} />
        <Button title={tip ? `Send ${money(tip)} tip` : "Choose an amount"} disabled={!tip} onPress={sendTip} loading={busy === "tip"} testID="tip-confirm-btn" />
      </Sheet>
      <DisputeSheet visible={disputeOpen} onClose={() => setDisputeOpen(false)} bookingId={b.id} onDone={load} />
      <MeetupSpotsSheet visible={spotsOpen} onClose={() => setSpotsOpen(false)} onPick={suggestSpot} />
    </SafeAreaView>
  );
}

const styles = themed(() => ({
  safe: { flex: 1, backgroundColor: theme.colors.surface },
  back: { padding: theme.spacing.sm, alignSelf: "flex-start" },
  title: { fontSize: 24, fontWeight: "800", color: theme.colors.onSurface, letterSpacing: -0.5 },
  meta: { fontSize: 14, color: theme.colors.onSurfaceSecondary },
  section: { fontSize: 16, fontWeight: "700", color: theme.colors.onSurface },
  row: { flexDirection: "row", justifyContent: "space-between", marginTop: theme.spacing.sm },
  totalRow: { borderTopWidth: 1, borderTopColor: theme.colors.border, paddingTop: theme.spacing.sm, marginTop: theme.spacing.sm },
  total: { fontWeight: "800", color: theme.colors.brandPrimary, fontSize: 17 },
  rowBtns: { flexDirection: "row", gap: theme.spacing.sm },
  input: { borderWidth: 1, borderColor: theme.colors.border, borderRadius: theme.radius.md, padding: theme.spacing.md, marginTop: theme.spacing.md, minHeight: 80, textAlignVertical: "top", color: theme.colors.onSurface, backgroundColor: theme.colors.surfaceTertiary },
  rowText: { color: theme.colors.onSurface },
  refundNote: { fontSize: 12, color: theme.colors.brandSecondary, marginTop: theme.spacing.sm },
  earn: { marginTop: theme.spacing.sm, paddingTop: theme.spacing.sm, borderTopWidth: 1, borderTopColor: theme.colors.border },
  spotRow: { flexDirection: "row", alignItems: "center", gap: theme.spacing.sm, padding: theme.spacing.md, borderRadius: theme.radius.md, backgroundColor: theme.colors.surfaceSecondary, borderWidth: 1, borderColor: theme.colors.border, minHeight: 52 },
  spotText: { flex: 1, color: theme.colors.onSurface, fontWeight: "600" },
  promoRow: { flexDirection: "row", gap: theme.spacing.sm, alignItems: "center", marginTop: theme.spacing.sm },
  promoInput: { flex: 1, minHeight: 48, borderWidth: 1, borderColor: theme.colors.border, borderRadius: theme.radius.md, paddingHorizontal: theme.spacing.md, color: theme.colors.onSurface, backgroundColor: theme.colors.surfaceTertiary, letterSpacing: 1 },
  promoErr: { color: theme.colors.error, fontSize: 13, fontWeight: "600", marginTop: 4 },
  promoErrRow: { flexDirection: "row", alignItems: "center", gap: theme.spacing.sm },
  promoClear: { minHeight: 44, minWidth: 56, alignItems: "center", justifyContent: "center" },
  promoClearText: { color: theme.colors.brandPrimary, fontWeight: "700" },
  wallets: { flexDirection: "row", alignItems: "center", gap: 6, marginVertical: theme.spacing.sm },
  walletText: { flex: 1, fontSize: 12, color: theme.colors.onSurfaceSecondary },
}));

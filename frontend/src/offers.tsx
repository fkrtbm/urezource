import { useState } from "react";
import { View, Text, TextInput } from "react-native";
import { theme, themed } from "./theme";
import { Button } from "./ui";
import { Sheet } from "./Sheet";
import { api } from "./api";
import { toast } from "./toast";
import { money, fmtTime } from "./booking-ui";

const STATUS: Record<string, string> = {
  pending: "Pending", accepted: "Accepted — price locked", declined: "Declined", withdrawn: "Withdrawn", booked: "Booked",
};

/** One offer thread with the actions available to the current user. */
export function OfferCard({ o, uid, onChange, onBook }: { o: any; uid: string; onChange: () => void; onBook?: (o: any) => void }) {
  const [counterOpen, setCounterOpen] = useState(false);
  const [amt, setAmt] = useState("");
  const [busy, setBusy] = useState("");
  const myTurn = o.status === "pending" && o.turn === uid;
  const isBuyer = uid === o.buyer_id;
  const act = async (path: string, body?: any) => {
    setBusy(path);
    try { await api(`/offers/${o.id}/${path}`, { method: "POST", body: body ? JSON.stringify(body) : undefined }); onChange(); }
    catch (e: any) { toast.error(e.message); } finally { setBusy(""); }
  };
  const last = o.history?.[o.history.length - 1];
  return (
    <View style={styles.card} testID={`offer-${o.id}`}>
      <View style={styles.row}>
        <Text style={styles.title} numberOfLines={1}>{o.listing_title}</Text>
        <Text style={[styles.status, o.status === "accepted" && { color: theme.colors.success }]}>{STATUS[o.status] || o.status}</Text>
      </View>
      <Text style={styles.meta}>{isBuyer ? `To ${o.seller_name}` : `From ${o.buyer_name}`} · listed {money(o.list_price_cents)}</Text>
      <Text style={styles.amount} testID={`offer-amount-${o.id}`}>{money(o.accepted_cents || o.amount_cents)}</Text>
      {o.status === "pending" && (
        <Text style={styles.meta}>{myTurn ? `${last?.by === o.buyer_id ? o.buyer_name : o.seller_name} proposed this · your turn` : "Waiting for a reply"} · {fmtTime(o.updated_at)}</Text>
      )}
      {o.message ? <Text style={styles.msg}>“{o.message}”</Text> : null}
      {myTurn && (
        <View style={styles.btns}>
          <Button title="Decline" variant="outline" onPress={() => act("decline")} loading={busy === "decline"} style={styles.btn} testID={`offer-decline-${o.id}`} />
          <Button title="Counter" variant="secondary" onPress={() => setCounterOpen(true)} style={styles.btn} testID={`offer-counter-${o.id}`} />
          <Button title="Accept" onPress={() => act("accept")} loading={busy === "accept"} style={styles.btn} testID={`offer-accept-${o.id}`} />
        </View>
      )}
      {o.status === "pending" && !myTurn && isBuyer && (
        <Button title="Withdraw offer" variant="ghost" onPress={() => act("decline")} loading={busy === "decline"} testID={`offer-withdraw-${o.id}`} />
      )}
      {o.status === "accepted" && isBuyer && onBook && (
        <Button title={`Book at ${money(o.accepted_cents)}`} onPress={() => onBook(o)} testID={`offer-book-${o.id}`} />
      )}
      <Sheet visible={counterOpen} onClose={() => setCounterOpen(false)} title="Counter-offer" testID="counter-sheet">
        <Text style={styles.meta}>Listed at {money(o.list_price_cents)} · current offer {money(o.amount_cents)}</Text>
        <TextInput style={styles.input} placeholder="Your price ($)" placeholderTextColor={theme.colors.muted} keyboardType="decimal-pad"
          value={amt} onChangeText={setAmt} testID="counter-amount" />
        <Button title="Send counter" testID="counter-submit" loading={busy === "counter"} onPress={async () => {
          const c = Math.round(parseFloat(amt || "0") * 100);
          if (!c) return toast.error("Enter an amount");
          await act("counter", { amount_cents: c }); setCounterOpen(false); setAmt("");
        }} />
      </Sheet>
    </View>
  );
}

/** Buyer's first offer on a listing. */
export function MakeOfferSheet({ visible, onClose, listing, onDone }: { visible: boolean; onClose: () => void; listing: any; onDone: () => void }) {
  const [amt, setAmt] = useState("");
  const [msg, setMsg] = useState("");
  const [busy, setBusy] = useState(false);
  const quick = [0.9, 0.85, 0.8].map((p) => Math.round((listing.price_cents * p) / 100) * 100);
  const submit = async () => {
    const c = Math.round(parseFloat(amt || "0") * 100);
    if (!c) return toast.error("Enter an amount");
    setBusy(true);
    try {
      await api(`/listings/${listing.id}/offers`, { method: "POST", body: JSON.stringify({ amount_cents: c, message: msg }) });
      toast.success("Offer sent"); setAmt(""); setMsg(""); onClose(); onDone();
    } catch (e: any) { toast.error(e.message); } finally { setBusy(false); }
  };
  return (
    <Sheet visible={visible} onClose={onClose} title="Make an offer" testID="offer-sheet">
      <Text style={styles.meta}>Listed at {money(listing.price_cents)}. If they accept, the price is locked for you to book.</Text>
      <View style={styles.btns}>
        {quick.map((c) => <Button key={c} title={money(c)} variant="outline" onPress={() => setAmt(String(c / 100))} style={styles.btn} testID={`offer-quick-${c}`} />)}
      </View>
      <TextInput style={styles.input} placeholder="Your offer ($)" placeholderTextColor={theme.colors.muted} keyboardType="decimal-pad"
        value={amt} onChangeText={setAmt} testID="offer-amount" />
      <TextInput style={[styles.input, { minHeight: 70, textAlignVertical: "top" }]} placeholder="Add a message (optional)" placeholderTextColor={theme.colors.muted}
        value={msg} onChangeText={setMsg} multiline maxLength={500} testID="offer-message" />
      <Button title="Send offer" onPress={submit} loading={busy} testID="offer-submit" />
    </Sheet>
  );
}

const styles = themed(() => ({
  card: { padding: theme.spacing.lg, borderRadius: theme.radius.lg, backgroundColor: theme.colors.surfaceSecondary, borderWidth: 1, borderColor: theme.colors.border, gap: 6 },
  row: { flexDirection: "row", justifyContent: "space-between", alignItems: "center", gap: 8 },
  title: { flex: 1, fontWeight: "800", fontSize: 15, color: theme.colors.onSurface },
  status: { fontSize: 12, fontWeight: "700", color: theme.colors.warning },
  meta: { fontSize: 13, color: theme.colors.onSurfaceSecondary },
  amount: { fontSize: 24, fontWeight: "800", color: theme.colors.brandPrimary },
  msg: { fontSize: 13, color: theme.colors.onSurface, fontStyle: "italic" },
  btns: { flexDirection: "row", gap: theme.spacing.sm, marginTop: theme.spacing.sm },
  btn: { flex: 1, height: 44, paddingHorizontal: 8 },
  input: { borderWidth: 1, borderColor: theme.colors.border, borderRadius: theme.radius.md, padding: theme.spacing.md, color: theme.colors.onSurface, backgroundColor: theme.colors.surfaceTertiary },
}));

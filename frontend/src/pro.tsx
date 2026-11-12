import { useCallback, useEffect, useState } from "react";
import { View, Text, Alert, Platform } from "react-native";
import Ionicons from "@react-native-vector-icons/ionicons";
import * as WebBrowser from "expo-web-browser";

import { theme, themed } from "./theme";
import { Button, Card } from "./ui";
import { api } from "./api";
import { toast } from "./toast";

/** Small badge for Pro sellers on cards and profiles. */
export function ProBadge({ compact = false, testID }: { compact?: boolean; testID?: string }) {
  return (
    <View style={styles.badge} testID={testID}>
      <Ionicons name="star" size={compact ? 10 : 12} color={theme.colors.onBrandPrimary} />
      <Text style={[styles.badgeText, compact && { fontSize: 10 }]}>{compact ? "PRO" : "Pro Rezourcer"}</Text>
    </View>
  );
}

export function BoostedTag({ testID }: { testID?: string }) {
  return (
    <View style={styles.boost} testID={testID}>
      <Ionicons name="flash" size={10} color={theme.colors.brandSecondary} />
      <Text style={styles.boostText}>Boosted</Text>
    </View>
  );
}

const date = (d?: string) => (d ? new Date(d).toLocaleDateString("en-CA", { month: "short", day: "numeric" }) : "");

/** Profile card: upgrade to uRezource Pro ($7.99/month) or manage it. */
export function ProCard() {
  const [pro, setPro] = useState<any>(null);
  const [busy, setBusy] = useState(false);
  const load = useCallback(() => api("/billing/pro").then(setPro).catch(() => {}), []);
  useEffect(() => { load(); }, [load]);

  const upgrade = async () => {
    setBusy(true);
    try {
      const r = await api("/billing/pro/checkout", { method: "POST" });
      await WebBrowser.openBrowserAsync(r.url);
      const s = await api("/billing/pro/sync", { method: "POST" });
      setPro(s);
      if (s.is_pro) toast.success("Welcome to uRezource Pro ⭐");
    } catch (e: any) { toast.error(e.message); }
    finally { setBusy(false); }
  };
  const setCancel = async (resume: boolean) => {
    setBusy(true);
    try { setPro(await api(`/billing/pro/cancel${resume ? "?resume=true" : ""}`, { method: "POST" })); toast.success(resume ? "Pro will keep renewing" : "Pro will end after this month"); }
    catch (e: any) { toast.error(e.message); }
    finally { setBusy(false); }
  };
  const askCancel = () => {
    const msg = `You'll keep Pro until ${date(pro?.renews_at) || "the end of this month"}, then go back to the regular fees.`;
    if (Platform.OS === "web") { if (confirm(msg)) setCancel(false); return; }
    Alert.alert("Cancel Pro?", msg, [{ text: "Keep Pro", style: "cancel" }, { text: "Cancel Pro", style: "destructive", onPress: () => setCancel(false) }]);
  };

  if (!pro) return null;
  return (
    <Card testID="pro-card">
      <View style={styles.head}>
        <Ionicons name="star" size={20} color={pro.is_pro ? theme.colors.brandSecondary : theme.colors.muted} />
        <Text style={styles.title}>uRezource Pro</Text>
        {pro.is_pro ? <ProBadge compact /> : null}
      </View>
      {pro.is_pro ? (
        <>
          <Text style={styles.ok} testID="pro-active">✓ You&apos;re Pro: 8% fee on every sale</Text>
          <Text style={styles.sub}>{pro.cancel_at_period_end ? `Ends ${date(pro.renews_at)}` : `Renews ${date(pro.renews_at)} · $${(pro.price_cents / 100).toFixed(2)}/month`}</Text>
          <Button title={pro.cancel_at_period_end ? "Keep Pro" : "Cancel Pro"} variant="outline" onPress={() => (pro.cancel_at_period_end ? setCancel(true) : askCancel())}
            loading={busy} testID="pro-manage-btn" style={{ marginTop: theme.spacing.md }} />
        </>
      ) : (
        <>
          {["8% fee on every sale (instead of 15–20%)", "Pro Rezourcer badge on your profile and listings", "Your listings show above regular ones"].map((t) => (
            <View key={t} style={styles.perk}><Ionicons name="checkmark-circle" size={16} color={theme.colors.success} /><Text style={styles.perkText}>{t}</Text></View>
          ))}
          <Button title={`Go Pro · $${(pro.price_cents / 100).toFixed(2)}/month`} onPress={upgrade} loading={busy} testID="pro-upgrade-btn" style={{ marginTop: theme.spacing.md }} />
          <Text style={styles.fine}>Billed monthly in CAD. Cancel anytime.</Text>
        </>
      )}
    </Card>
  );
}

const styles = themed(() => ({
  badge: { flexDirection: "row", alignItems: "center", gap: 3, alignSelf: "flex-start", paddingHorizontal: 7, paddingVertical: 2, borderRadius: theme.radius.pill, backgroundColor: theme.colors.brandSecondary },
  badgeText: { fontSize: 11, fontWeight: "800", color: theme.colors.onBrandPrimary, letterSpacing: 0.3 },
  boost: { flexDirection: "row", alignItems: "center", gap: 3, alignSelf: "flex-start", paddingHorizontal: 6, paddingVertical: 2, borderRadius: theme.radius.pill, backgroundColor: theme.colors.surfaceTertiary },
  boostText: { fontSize: 10, fontWeight: "800", color: theme.colors.onSurface },
  head: { flexDirection: "row", alignItems: "center", gap: theme.spacing.sm },
  title: { fontSize: 17, fontWeight: "700", color: theme.colors.onSurface, flex: 1 },
  ok: { color: theme.colors.success, fontWeight: "700", marginTop: theme.spacing.sm },
  sub: { fontSize: 13, color: theme.colors.onSurfaceSecondary, marginTop: 4 },
  perk: { flexDirection: "row", alignItems: "center", gap: 8, marginTop: theme.spacing.sm },
  perkText: { fontSize: 14, color: theme.colors.onSurface, flex: 1 },
  fine: { fontSize: 12, color: theme.colors.muted, textAlign: "center", marginTop: theme.spacing.sm },
}));

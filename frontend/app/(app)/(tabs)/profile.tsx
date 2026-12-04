import { View, Text, Pressable, ScrollView, ActivityIndicator, TextInput, Alert, Platform } from "react-native";
import { SafeAreaView } from "react-native-safe-area-context";
import { useFocusEffect, useRouter } from "expo-router";
import { useCallback, useState } from "react";
import { Image } from "expo-image";
import Ionicons from "@react-native-vector-icons/ionicons";
import * as WebBrowser from "expo-web-browser";

import { theme, themed } from "@/src/theme";
import { Chip, Card, Button } from "@/src/ui";
import { api, authStore } from "@/src/api";
import { pickAndUploadImage, fileUrl } from "@/src/uploads";
import { toast } from "@/src/toast";
import { ProCard } from "@/src/pro";
import { SavedCards } from "@/src/SavedCards";
import { OpenSign } from "@/src/OpenSign";

const PERSONAL_DOMAIN = /^(gmail|googlemail|outlook|hotmail|live|yahoo|icloud|me|aol|proton|protonmail|msn)\./i;

/** The placeholder follows the student's own school (from their sign-up email), never a hardcoded one. */
function schoolDomain(user: any): string {
  const d = String(user?.school_email || user?.email || "").split("@")[1] || "";
  return d && !PERSONAL_DOMAIN.test(d) ? d : "yourschool.ca";
}


export default function Profile() {
  const router = useRouter();
  const [user, setUser] = useState<any>(null);
  const [myListings, setMyListings] = useState<any[]>([]);
  const [stripeStatus, setStripeStatus] = useState<any>(null);
  const [loading, setLoading] = useState(true);
  const [busy, setBusy] = useState(false);

  // verify
  const [showVerify, setShowVerify] = useState(false);
  const [schoolEmail, setSchoolEmail] = useState("");
  const [code, setCode] = useState("");
  const [codeSent, setCodeSent] = useState(false);
  const [verifyErr, setVerifyErr] = useState("");

  useFocusEffect(useCallback(() => {
    (async () => {
      try {
        const [u, listings, s] = await Promise.all([
          api("/auth/me"),
          api("/my/listings"),
          api("/stripe/connect/status").catch(() => ({ connected: false })),
        ]);
        setUser(u); setMyListings(listings); setStripeStatus(s);
        await authStore.saveUser(u);
      } finally { setLoading(false); }
    })();
  }, []));

  const changeRole = async (mode: string) => {
    const u = await api("/auth/me", { method: "PATCH", body: JSON.stringify({ role_mode: mode }) });
    setUser(u); await authStore.saveUser(u);
    // Sellers set up payouts up front, so their listings can go live and buyers can pay right away.
    if (mode !== "rezourcer" && stripeStatus?.configured !== false && stripeStatus?.state !== "ready") {
      const msg = "Add your bank details once (about 2 minutes) so your listings can go live and you get paid automatically.";
      if (Platform.OS === "web") { if (confirm(`Set up payouts now?\n\n${msg}`)) connectStripe(); }
      else Alert.alert("Set up payouts now?", msg, [{ text: "Later", style: "cancel" }, { text: "Set up", onPress: connectStripe }]);
    }
  };

  const changeAvatar = async () => {
    setBusy(true);
    try {
      const r = await pickAndUploadImage();
      if (r) {
        const u = await api("/auth/me", { method: "PATCH", body: JSON.stringify({ avatar_url: r.id }) });
        setUser(u); await authStore.saveUser(u);
      }
    } catch (e: any) { toast.error(e.message); }
    finally { setBusy(false); }
  };

  const connectStripe = async () => {
    setBusy(true);
    try {
      const r = await api("/stripe/connect/onboarding", { method: "POST" });
      await WebBrowser.openBrowserAsync(r.url);
      const s = await api("/stripe/connect/status"); setStripeStatus(s);
    } catch (e: any) { toast.error(e.message); }
    finally { setBusy(false); }
  };

  const sendCode = async () => {
    setVerifyErr("");
    try {
      await api("/verify/send-code", { method: "POST", body: JSON.stringify({ school_email: schoolEmail }) });
      setCodeSent(true);
    } catch (e: any) { setVerifyErr(e.message); }
  };
  const confirmCode = async () => {
    setVerifyErr("");
    try {
      const u = await api("/verify/confirm-code", { method: "POST", body: JSON.stringify({ school_email: schoolEmail, code }) });
      setUser(u); await authStore.saveUser(u);
      setShowVerify(false); setCode(""); setCodeSent(false);
    } catch (e: any) { setVerifyErr(e.message); }
  };

  const logout = async () => {
    await authStore.signOut();
    router.replace("/(auth)/login");
  };

  if (loading || !user) return <SafeAreaView style={styles.safe}><ActivityIndicator color={theme.colors.brandPrimary} style={{ marginTop: 100 }} /></SafeAreaView>;

  return (
    <SafeAreaView style={styles.safe} edges={["top"]} testID="profile-screen">
      <ScrollView contentContainerStyle={{ padding: theme.spacing.lg, gap: theme.spacing.lg, paddingBottom: 180 }}>
        <View style={styles.banner}>
          <Pressable onPress={changeAvatar} testID="change-avatar-btn" style={styles.avatarLg}>
            {user.avatar_url ? (
              <Image source={{ uri: fileUrl(user.avatar_url) }} style={{ width: 88, height: 88, borderRadius: 44 }} contentFit="cover" />
            ) : (
              <Text style={styles.avatarTextLg}>{user.display_name[0]?.toUpperCase()}</Text>
            )}
            <View style={styles.editBadge}><Ionicons name="camera" size={12} color={theme.colors.onSurfaceInverse} /></View>
          </Pressable>
          <View style={{ flexDirection: "row", alignItems: "center", gap: 4 }}>
            <Text style={styles.name}>{user.display_name}</Text>
            {user.verified_school && <Ionicons name="shield-checkmark" size={20} color={theme.colors.brandPrimary} testID="verified-badge" />}
          </View>
          <Text style={styles.email}>{user.email}</Text>
          {user.institution_name && (
            <View style={styles.instBadge}>
              <Ionicons name="school" size={12} color={theme.colors.onBrandTertiary} />
              <Text style={styles.instText}>{user.institution_name}</Text>
            </View>
          )}
        </View>

        <Card>
          <Text style={styles.sectionTitle}>Role Mode</Text>
          <Text style={styles.sectionSub}>You can switch anytime.</Text>
          <View style={{ flexDirection: "row", gap: theme.spacing.sm, marginTop: theme.spacing.md, flexWrap: "wrap" }}>
            <Chip label="Rezourcing" active={user.role_mode === "rezourcing"} onPress={() => changeRole("rezourcing")} testID="mode-rezourcing" />
            <Chip label="Rezourcer" active={user.role_mode === "rezourcer"} onPress={() => changeRole("rezourcer")} testID="mode-rezourcer" />
            <Chip label="Rezourceful" active={user.role_mode === "rezourceful"} onPress={() => changeRole("rezourceful")} testID="mode-rezourceful" />
          </View>
        </Card>

        {user.role_mode !== "rezourcing" ? (
          <Card testID="order-status-card">
            <View style={{ flexDirection: "row", alignItems: "center", justifyContent: "space-between", gap: theme.spacing.sm }}>
              <Text style={styles.sectionTitle}>Open / Closed sign</Text>
              <OpenSign status={user.order_status} testID="my-open-sign" />
            </View>
            <Text style={styles.sectionSub}>Optional. Shows on your profile and listings so students can see if you&apos;re taking orders right now. It&apos;s a label only: people can still send requests.</Text>
            <View style={{ flexDirection: "row", gap: theme.spacing.sm, marginTop: theme.spacing.md, flexWrap: "wrap" }}>
              {(["open", "closed", "off"] as const).map((v) => (
                <Chip key={v} label={v === "open" ? "Open" : v === "closed" ? "Closed" : "No sign"} testID={`order-status-${v}`}
                  active={(user.order_status === "open" || user.order_status === "closed" ? user.order_status : "off") === v}
                  onPress={async () => {
                    try {
                      const u = await api("/auth/me", { method: "PATCH", body: JSON.stringify({ order_status: v }) });
                      setUser(u); await authStore.saveUser(u);
                    } catch (e: any) { toast.error(e.message); }
                  }} />
              ))}
            </View>
          </Card>
        ) : null}

        {/* Verified Student */}
        <Card>
          <View style={{ flexDirection: "row", alignItems: "center", gap: theme.spacing.sm }}>
            <Ionicons name="shield-checkmark" size={20} color={user.verified_school ? theme.colors.brandPrimary : theme.colors.muted} />
            <Text style={styles.sectionTitle}>Verified Student</Text>
          </View>
          {user.verified_school ? (
            <Text style={styles.verifiedText}>✓ Verified with {user.verified_school_email || "your school email"}</Text>
          ) : user.school_email_verified ? (
            <Text style={styles.verifiedText} testID="school-email-confirmed">✓ {user.school_email} confirmed — your badge appears once we&apos;ve reviewed your school.</Text>
          ) : !showVerify ? (
            <>
              <Text style={styles.sectionSub}>Verify with your .edu / .ca school email to earn the trust badge.</Text>
              <Button title="Verify my school email" onPress={() => { setSchoolEmail(user.school_email || ""); setShowVerify(true); }} testID="show-verify-btn" style={{ marginTop: theme.spacing.md }} variant="outline" />
            </>
          ) : (
            <View style={{ gap: theme.spacing.sm, marginTop: theme.spacing.md }}>
              <TextInput testID="verify-email-input" style={styles.input} placeholder={`your.name@${schoolDomain(user)}`} placeholderTextColor={theme.colors.muted} value={schoolEmail} onChangeText={setSchoolEmail} autoCapitalize="none" keyboardType="email-address" />
              {codeSent && (
                <TextInput testID="verify-code-input" style={styles.input} placeholder="6-digit code" placeholderTextColor={theme.colors.muted} value={code} onChangeText={setCode} keyboardType="numeric" maxLength={6} />
              )}
              {verifyErr ? <Text style={{ color: theme.colors.error, fontSize: 13 }}>{verifyErr}</Text> : null}
              {!codeSent ? (
                <Button title="Send code" onPress={sendCode} testID="send-code-btn" />
              ) : (
                <>
                  <Button title="Confirm code" onPress={confirmCode} testID="confirm-code-btn" />
                  <Pressable onPress={sendCode}><Text style={{ color: theme.colors.brandPrimary, fontWeight: "600", textAlign: "center", marginTop: 4 }}>Resend code</Text></Pressable>
                </>
              )}
            </View>
          )}
        </Card>

        {/* Get paid (uRezource-managed Stripe payout account — no Stripe login for sellers) */}
        <Card testID="get-paid-card">
          <View style={{ flexDirection: "row", alignItems: "center", gap: theme.spacing.sm }}>
            <Ionicons name="card" size={20} color={stripeStatus?.state === "ready" ? theme.colors.brandPrimary : theme.colors.muted} />
            <Text style={styles.sectionTitle}>Get paid</Text>
          </View>
          {stripeStatus?.configured === false ? (
            <Text style={[styles.verifiedText, { color: theme.colors.warning }]}>Demo mode — payouts aren&apos;t active yet.</Text>
          ) : (
            <>
              <Text style={[styles.verifiedText, { color: stripeStatus?.state === "ready" ? theme.colors.success : stripeStatus?.state === "needs_more" ? theme.colors.warning : theme.colors.onSurfaceSecondary }]} testID="get-paid-status">
                {{ ready: "✓ Ready to get paid", checking: "Checking your details…", needs_more: "Stripe needs one more thing", not_set_up: "Not set up" }[stripeStatus?.state as string] || "Not set up"}
              </Text>
              {stripeStatus?.waiting_cents ? (
                <Text style={styles.sectionSub} testID="get-paid-waiting">${(stripeStatus.waiting_cents / 100).toFixed(2)} is waiting for your bank details.</Text>
              ) : null}
              {stripeStatus?.state !== "ready" ? <Text style={styles.sectionSub}>Add your name, birth date, address and Canadian bank account once (about 2 minutes). No Stripe account to manage — uRezource never sees your full bank details.</Text> : null}
              {stripeStatus?.state !== "ready" && stripeStatus?.state !== "checking" ? (
                <Button title={stripeStatus?.state === "needs_more" ? "Finish details" : "Add bank details"} onPress={connectStripe} loading={busy} testID="stripe-connect-btn" style={{ marginTop: theme.spacing.md }} />
              ) : null}
            </>
          )}
        </Card>

        {user.role_mode !== "rezourcer" ? <ProCard /> : null}
        <SavedCards />

        <Card>
          <View style={{ flexDirection: "row", justifyContent: "space-between", alignItems: "center" }}>
            <Text style={styles.sectionTitle}>My Listings ({myListings.length})</Text>
            <Pressable testID="add-listing-profile" onPress={() => router.push("/(app)/create-listing")}>
              <Ionicons name="add-circle" size={26} color={theme.colors.brandPrimary} />
            </Pressable>
          </View>
          {myListings.length === 0 ? <Text style={styles.sectionSub}>You haven&apos;t posted any listings yet.</Text> :
            myListings.slice(0, 3).map((l) => (
              <Pressable key={l.id} onPress={() => router.push(`/listing/${l.id}`)} style={styles.myListing}>
                <View style={{ flex: 1 }}>
                  <Text style={styles.mlTitle}>{l.title}</Text>
                  <Text style={styles.mlMeta}>{l.rating_count} reviews · {l.status === "held" ? "in review" : l.status}</Text>
                </View>
                <Ionicons name="chevron-forward" size={18} color={theme.colors.muted} />
              </Pressable>
            ))
          }
          <Button title="Manage listings" variant="outline" onPress={() => router.push("/(app)/my-listings" as any)} style={{ marginTop: theme.spacing.md, height: 44 }} testID="manage-listings-btn" />
        </Card>

        <Pressable testID="saved-btn" onPress={() => router.push("/(app)/saved" as any)} style={styles.settingsRow}>
          <View style={styles.settingsIcon}><Ionicons name="heart" size={18} color={theme.colors.error} /></View>
          <Text style={styles.settingsLabel}>Saved listings & guides</Text>
          <Ionicons name="chevron-forward" size={18} color={theme.colors.muted} />
        </Pressable>

        <Pressable testID="edit-profile-btn" onPress={() => router.push("/(app)/edit-profile" as any)} style={styles.settingsRow}>
          <View style={styles.settingsIcon}><Ionicons name="create" size={18} color={theme.colors.brandPrimary} /></View>
          <Text style={styles.settingsLabel}>Edit profile</Text>
          <Ionicons name="chevron-forward" size={18} color={theme.colors.muted} />
        </Pressable>

        <Pressable testID="favorite-providers-btn" onPress={() => router.push("/(app)/favorite-providers" as any)} style={styles.settingsRow}>
          <View style={styles.settingsIcon}><Ionicons name="heart" size={18} color={theme.colors.error} /></View>
          <Text style={styles.settingsLabel}>My favourite Rezourcers</Text>
          <Ionicons name="chevron-forward" size={18} color={theme.colors.muted} />
        </Pressable>

        <Pressable testID="earnings-btn" onPress={() => router.push("/(app)/earnings" as any)} style={styles.settingsRow}>
          <View style={styles.settingsIcon}><Ionicons name="wallet" size={18} color={theme.colors.success} /></View>
          <Text style={styles.settingsLabel}>Earnings</Text>
          <Ionicons name="chevron-forward" size={18} color={theme.colors.muted} />
        </Pressable>

        <Pressable testID="offers-btn" onPress={() => router.push("/(app)/offers" as any)} style={styles.settingsRow}>
          <View style={styles.settingsIcon}><Ionicons name="pricetag" size={18} color={theme.colors.brandPrimary} /></View>
          <Text style={styles.settingsLabel}>Offers</Text>
          <Ionicons name="chevron-forward" size={18} color={theme.colors.muted} />
        </Pressable>

        <Pressable testID="saved-searches-btn" onPress={() => router.push("/(app)/saved-searches" as any)} style={styles.settingsRow}>
          <View style={styles.settingsIcon}><Ionicons name="notifications" size={18} color={theme.colors.brandSecondary} /></View>
          <Text style={styles.settingsLabel}>Search alerts</Text>
          <Ionicons name="chevron-forward" size={18} color={theme.colors.muted} />
        </Pressable>

        <Pressable testID="public-profile-btn" onPress={() => router.push(`/(app)/user/${user.id}` as any)} style={styles.settingsRow}>
          <View style={styles.settingsIcon}><Ionicons name="eye" size={18} color={theme.colors.onSurface} /></View>
          <Text style={styles.settingsLabel}>View my public profile</Text>
          <Ionicons name="chevron-forward" size={18} color={theme.colors.muted} />
        </Pressable>

        {user.role === "admin" && (
          <Pressable testID="admin-btn" onPress={() => router.push("/(app)/admin")} style={styles.settingsRow}>
            <View style={styles.settingsIcon}>
              <Ionicons name="shield-checkmark" size={18} color={theme.colors.brandSecondary} />
            </View>
            <Text style={styles.settingsLabel}>Admin Dashboard</Text>
            <Ionicons name="chevron-forward" size={18} color={theme.colors.muted} />
          </Pressable>
        )}

        <Pressable testID="leaderboard-profile-btn" onPress={() => router.push("/(app)/leaderboard")} style={styles.settingsRow}>
          <View style={styles.settingsIcon}>
            <Ionicons name="trophy" size={18} color={theme.colors.brandSecondary} />
          </View>
          <Text style={styles.settingsLabel}>Campus Leaderboard</Text>
          <Ionicons name="chevron-forward" size={18} color={theme.colors.muted} />
        </Pressable>

        <Pressable testID="settings-btn" onPress={() => router.push("/(app)/settings")} style={styles.settingsRow}>
          <View style={styles.settingsIcon}><Ionicons name="settings" size={18} color={theme.colors.onSurface} /></View>
          <Text style={styles.settingsLabel}>Settings</Text>
          <Ionicons name="chevron-forward" size={18} color={theme.colors.muted} />
        </Pressable>

        <Button title="Log out" variant="outline" onPress={logout} testID="logout-btn" />
      </ScrollView>
    </SafeAreaView>
  );
}

const styles = themed(() => ({
  safe: { flex: 1, backgroundColor: theme.colors.surface },
  banner: { alignItems: "center", padding: theme.spacing.xl, backgroundColor: theme.colors.brandTertiary, borderRadius: theme.radius.lg, gap: 6 },
  avatarLg: { width: 88, height: 88, borderRadius: 44, backgroundColor: theme.colors.brandPrimary, alignItems: "center", justifyContent: "center", marginBottom: theme.spacing.sm, overflow: "hidden" },
  avatarTextLg: { color: theme.colors.onBrandPrimary, fontSize: 34, fontWeight: "800" },
  editBadge: { position: "absolute", right: 2, bottom: 10, width: 26, height: 26, borderRadius: 13, backgroundColor: theme.colors.surfaceInverse, alignItems: "center", justifyContent: "center", borderWidth: 2, borderColor: theme.colors.brandTertiary },
  name: { fontSize: 22, fontWeight: "800", color: theme.colors.onSurface },
  email: { fontSize: 13, color: theme.colors.onSurfaceSecondary },
  instBadge: { flexDirection: "row", alignItems: "center", gap: 4, backgroundColor: theme.colors.surface, paddingHorizontal: 10, paddingVertical: 4, borderRadius: theme.radius.pill, marginTop: theme.spacing.sm },
  instText: { fontSize: 12, fontWeight: "600", color: theme.colors.onSurface },
  sectionTitle: { fontSize: 17, fontWeight: "700", color: theme.colors.onSurface },
  sectionSub: { fontSize: 13, color: theme.colors.onSurfaceSecondary, marginTop: 4 },
  verifiedText: { fontSize: 13, color: theme.colors.brand, fontWeight: "600", marginTop: theme.spacing.sm },
  input: { height: 48, borderRadius: theme.radius.md, backgroundColor: theme.colors.surfaceSecondary, paddingHorizontal: theme.spacing.lg, fontSize: 15, color: theme.colors.onSurface },
  myListing: { flexDirection: "row", alignItems: "center", paddingVertical: theme.spacing.md, borderTopWidth: 1, borderTopColor: theme.colors.border, gap: theme.spacing.sm },
  mlTitle: { fontSize: 14, fontWeight: "600", color: theme.colors.onSurface },
  mlMeta: { fontSize: 12, color: theme.colors.onSurfaceSecondary, marginTop: 2 },
  settingsRow: { flexDirection: "row", alignItems: "center", gap: theme.spacing.md, padding: theme.spacing.lg, backgroundColor: theme.colors.surfaceSecondary, borderRadius: theme.radius.lg, borderWidth: 1, borderColor: theme.colors.border },
  settingsIcon: { width: 36, height: 36, borderRadius: 18, backgroundColor: theme.colors.surfaceSecondary, alignItems: "center", justifyContent: "center" },
  settingsLabel: { flex: 1, fontSize: 15, fontWeight: "600", color: theme.colors.onSurface },
}));

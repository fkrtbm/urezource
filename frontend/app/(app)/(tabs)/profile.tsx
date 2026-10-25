import { View, Text, Pressable, ScrollView, ActivityIndicator, TextInput } from "react-native";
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
      setTimeout(async () => { const s = await api("/stripe/connect/status"); setStripeStatus(s); }, 1500);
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
      <ScrollView contentContainerStyle={{ padding: theme.spacing.lg, gap: theme.spacing.lg, paddingBottom: 120 }}>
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

        {/* Verified Student */}
        <Card>
          <View style={{ flexDirection: "row", alignItems: "center", gap: theme.spacing.sm }}>
            <Ionicons name="shield-checkmark" size={20} color={user.verified_school ? theme.colors.brandPrimary : theme.colors.muted} />
            <Text style={styles.sectionTitle}>Verified Student</Text>
          </View>
          {user.verified_school ? (
            <Text style={styles.verifiedText}>✓ Verified with {user.verified_school_email || "your school email"}</Text>
          ) : !showVerify ? (
            <>
              <Text style={styles.sectionSub}>Verify with your .edu / .ca school email to earn the trust badge.</Text>
              <Button title="Verify my school email" onPress={() => setShowVerify(true)} testID="show-verify-btn" style={{ marginTop: theme.spacing.md }} variant="outline" />
            </>
          ) : (
            <View style={{ gap: theme.spacing.sm, marginTop: theme.spacing.md }}>
              <TextInput testID="verify-email-input" style={styles.input} placeholder="your.name@utoronto.ca" placeholderTextColor={theme.colors.muted} value={schoolEmail} onChangeText={setSchoolEmail} autoCapitalize="none" keyboardType="email-address" />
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

        {/* Stripe Connect (payouts) */}
        <Card>
          <View style={{ flexDirection: "row", alignItems: "center", gap: theme.spacing.sm }}>
            <Ionicons name="card" size={20} color={stripeStatus?.onboarded ? theme.colors.brandPrimary : theme.colors.muted} />
            <Text style={styles.sectionTitle}>Payouts (Stripe)</Text>
          </View>
          {stripeStatus?.onboarded ? (
            <Text style={styles.verifiedText}>✓ Payouts enabled. You&apos;ll receive 80% of each booking after platform fee.</Text>
          ) : stripeStatus?.configured === false ? (
            <>
              <Text style={styles.sectionSub}>Stripe payouts are scaffolded. Add a real Stripe test key in <Text style={{ fontWeight: "700" }}>backend/.env</Text> (STRIPE_API_KEY) to activate.</Text>
              <Text style={[styles.verifiedText, { color: theme.colors.warning }]}>Demo mode active — payments fall back to instant mock pay.</Text>
            </>
          ) : stripeStatus?.connected ? (
            <>
              <Text style={styles.sectionSub}>Stripe onboarding in progress. Finish to receive payouts.</Text>
              <Button title="Continue Stripe setup" onPress={connectStripe} loading={busy} testID="stripe-continue-btn" style={{ marginTop: theme.spacing.md }} />
            </>
          ) : (
            <>
              <Text style={styles.sectionSub}>Set up Stripe to receive real payouts when clients book you.</Text>
              <Button title="Set up payouts" onPress={connectStripe} loading={busy} testID="stripe-connect-btn" style={{ marginTop: theme.spacing.md }} />
            </>
          )}
        </Card>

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

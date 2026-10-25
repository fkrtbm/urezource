import { View, Text, ScrollView, Pressable, Switch, TextInput, ActivityIndicator, KeyboardAvoidingView, Platform } from "react-native";
import { SafeAreaView } from "react-native-safe-area-context";
import { useRouter } from "expo-router";
import { useEffect, useState } from "react";
import Ionicons from "@react-native-vector-icons/ionicons";
import * as Haptics from "expo-haptics";

import { theme, themed, themeStore } from "@/src/theme";
import { Button, Card } from "@/src/ui";
import { api, authStore } from "@/src/api";
import { toast } from "@/src/toast";

export default function Settings() {
  const router = useRouter();
  const [user, setUser] = useState<any>(null);
  const [loading, setLoading] = useState(true);
  const [saving, setSaving] = useState<string | null>(null);

  // support form
  const [showSupport, setShowSupport] = useState(false);
  const [subject, setSubject] = useState("");
  const [message, setMessage] = useState("");
  const [supportSent, setSupportSent] = useState(false);

  // legal modal
  const [showLegal, setShowLegal] = useState<null | "terms" | "privacy">(null);

  // account security
  const [showPw, setShowPw] = useState(false);
  const [curPw, setCurPw] = useState("");
  const [newPw, setNewPw] = useState("");
  const [newPw2, setNewPw2] = useState("");
  const [pwErr, setPwErr] = useState("");
  const [showDelete, setShowDelete] = useState(false);
  const [delPw, setDelPw] = useState("");
  const [delErr, setDelErr] = useState("");

  const hasPassword = (user?.auth_providers || ["password"]).includes("password");

  const changePassword = async () => {
    setPwErr("");
    if (newPw.length < 6) { setPwErr("New password must be at least 6 characters"); return; }
    if (newPw !== newPw2) { setPwErr("Passwords don't match"); return; }
    setSaving("password");
    try {
      const data = await api("/auth/change-password", { method: "POST", body: JSON.stringify({ current_password: curPw, new_password: newPw }) });
      await authStore.saveSession(data); setUser(data.user);
      setShowPw(false); setCurPw(""); setNewPw(""); setNewPw2("");
      toast.success(hasPassword ? "Password changed" : "Password added to your account");
    } catch (e: any) { setPwErr(e.message); }
    finally { setSaving(null); }
  };

  const deleteAccount = async () => {
    setDelErr(""); setSaving("delete");
    try {
      await api("/auth/me", { method: "DELETE", body: JSON.stringify({ password: hasPassword ? delPw : null }) });
      await authStore.signOut();
      toast.show("Your account has been deleted. Take care!");
      router.replace("/(auth)/welcome");
    } catch (e: any) { setDelErr(e.message); }
    finally { setSaving(null); }
  };

  useEffect(() => {
    (async () => {
      try { setUser(await api("/auth/me")); } finally { setLoading(false); }
    })();
  }, []);

  const toggle = async (key: string, value: boolean) => {
    setSaving(key);
    try {
      const u = await api("/auth/me", { method: "PATCH", body: JSON.stringify({ [key]: value }) });
      setUser(u); await authStore.saveUser(u);
      await Haptics.selectionAsync();
    } catch (e: any) { toast.error(e.message); }
    finally { setSaving(null); }
  };

  const setTheme = async (v: "light" | "dark" | "system") => {
    setSaving("theme");
    setUser((p: any) => ({ ...p, theme: v }));
    themeStore.setPref(v);
    try {
      const u = await api("/auth/me", { method: "PATCH", body: JSON.stringify({ theme: v }) });
      setUser(u); await authStore.saveUser(u);
    } finally { setSaving(null); }
  };

  const sendSupport = async () => {
    if (!subject.trim() || !message.trim()) return;
    setSaving("support");
    try {
      await api("/support", { method: "POST", body: JSON.stringify({ subject, message }) });
      setSupportSent(true); setSubject(""); setMessage("");
      setTimeout(() => { setSupportSent(false); setShowSupport(false); }, 4000);
    } catch (e: any) { toast.error(e.message); }
    finally { setSaving(null); }
  };

  if (loading || !user) return <SafeAreaView style={styles.safe}><ActivityIndicator color={theme.colors.brandPrimary} style={{ marginTop: 100 }} /></SafeAreaView>;

  return (
    <SafeAreaView style={styles.safe} edges={["top"]} testID="settings-screen">
      <KeyboardAvoidingView style={{ flex: 1 }} behavior={Platform.OS === "ios" ? "padding" : undefined}>
        <View style={styles.header}>
          <Pressable onPress={() => router.back()} testID="settings-back"><Ionicons name="chevron-back" size={24} color={theme.colors.onSurface} /></Pressable>
          <Text style={styles.title}>Settings</Text>
          <View style={{ width: 24 }} />
        </View>

        <ScrollView contentContainerStyle={{ padding: theme.spacing.lg, gap: theme.spacing.md, paddingBottom: theme.spacing.xxxl }} keyboardShouldPersistTaps="handled">
          {/* Notifications */}
          <Card>
            <Text style={styles.sectionTitle}>Notifications</Text>
            <Text style={styles.sectionSub}>Choose which alerts you get.</Text>
            <ToggleRow
              icon="calendar" label="Bookings" desc="New requests, confirmations and cancellations"
              value={user.notify_bookings !== false} loading={saving === "notify_bookings"}
              onChange={(v: boolean) => toggle("notify_bookings", v)} testID="toggle-bookings"
            />
            <ToggleRow
              icon="chatbubble" label="Messages" desc="Get notified when you receive a message"
              value={user.notify_messages !== false} loading={saving === "notify_messages"}
              onChange={(v: boolean) => toggle("notify_messages", v)} testID="toggle-messages"
            />
            <ToggleRow
              icon="book" label="New guides at my school" desc="When classmates post a new guide"
              value={user.notify_guides !== false} loading={saving === "notify_guides"}
              onChange={(v: boolean) => toggle("notify_guides", v)} testID="toggle-guides"
            />
            <ToggleRow
              icon="heart" label="Favourites" desc="When a Rezourcer you favourited posts a new listing"
              value={user.notify_favorites !== false} loading={saving === "notify_favorites"}
              onChange={(v: boolean) => toggle("notify_favorites", v)} testID="toggle-favorites"
            />
            <ToggleRow
              icon="receipt" label="Email receipts" desc="Get a receipt by email after each payment"
              value={user.notify_receipts !== false} loading={saving === "notify_receipts"}
              onChange={(v: boolean) => toggle("notify_receipts", v)} testID="toggle-receipts"
            />
            <ToggleRow
              icon="megaphone" label="Marketing & tips" desc="Occasional updates about new features"
              value={!!user.notify_marketing} loading={saving === "notify_marketing"}
              onChange={(v: boolean) => toggle("notify_marketing", v)} testID="toggle-marketing"
            />
          </Card>

          {/* Appearance */}
          <Card>
            <Text style={styles.sectionTitle}>Appearance</Text>
            <Text style={styles.sectionSub}>Choose how uRezource looks.</Text>
            <View style={{ flexDirection: "row", gap: theme.spacing.sm, marginTop: theme.spacing.md }}>
              {(["light", "dark", "system"] as const).map((t) => (
                <Pressable key={t} onPress={() => setTheme(t)} testID={`theme-${t}`} style={[styles.themeBtn, user.theme === t && styles.themeBtnActive]}>
                  <Ionicons name={t === "light" ? "sunny" : t === "dark" ? "moon" : "phone-portrait"} size={20} color={user.theme === t ? theme.colors.brandPrimary : theme.colors.onSurface} />
                  <Text style={[styles.themeText, user.theme === t && { color: theme.colors.brandPrimary, fontWeight: "700" }]}>{t.charAt(0).toUpperCase() + t.slice(1)}</Text>
                </Pressable>
              ))}
            </View>
            <Text style={styles.hint}>System follows your phone’s light or dark setting. Saved to your account.</Text>
          </Card>

          {/* Account & security */}
          <Card>
            <Text style={styles.sectionTitle}>Account & security</Text>
            <Text style={styles.sectionSub}>Signed in as {user.email}{(user.auth_providers || []).length ? ` · via ${(user.auth_providers || []).join(", ")}` : ""}</Text>
            {!showPw ? (
              <Pressable onPress={() => setShowPw(true)} style={styles.linkRow} testID="change-password-btn">
                <Text style={styles.linkText}>{hasPassword ? "Change password" : "Add a password"}</Text>
                <Ionicons name="chevron-forward" size={16} color={theme.colors.muted} />
              </Pressable>
            ) : (
              <View style={{ gap: theme.spacing.sm, marginTop: theme.spacing.md }} testID="change-password-form">
                {hasPassword && <TextInput testID="cur-password" style={styles.input} placeholder="Current password" placeholderTextColor={theme.colors.muted} value={curPw} onChangeText={setCurPw} secureTextEntry />}
                <TextInput testID="new-password" style={styles.input} placeholder="New password (min 6 chars)" placeholderTextColor={theme.colors.muted} value={newPw} onChangeText={setNewPw} secureTextEntry />
                <TextInput testID="new-password2" style={styles.input} placeholder="Confirm new password" placeholderTextColor={theme.colors.muted} value={newPw2} onChangeText={setNewPw2} secureTextEntry />
                {pwErr ? <Text style={{ color: theme.colors.error, fontSize: 13, fontWeight: "600" }} testID="pw-error">{pwErr}</Text> : null}
                <View style={{ flexDirection: "row", gap: theme.spacing.sm }}>
                  <Button title="Cancel" variant="outline" onPress={() => { setShowPw(false); setPwErr(""); }} style={{ flex: 1 }} />
                  <Button title="Save" onPress={changePassword} loading={saving === "password"} style={{ flex: 1 }} testID="save-password-btn" />
                </View>
              </View>
            )}
            <Pressable onPress={() => { setSubject("Data export request"); setMessage("Please send me a copy of the personal data uRezource holds about my account."); setShowSupport(true); }} style={styles.linkRow} testID="privacy-export">
              <Text style={styles.linkText}>Request my data</Text>
              <Ionicons name="chevron-forward" size={16} color={theme.colors.muted} />
            </Pressable>
            {!showDelete ? (
              <Pressable onPress={() => setShowDelete(true)} style={styles.linkRow} testID="privacy-delete">
                <Text style={[styles.linkText, { color: theme.colors.error }]}>Delete my account</Text>
                <Ionicons name="chevron-forward" size={16} color={theme.colors.muted} />
              </Pressable>
            ) : (
              <View style={styles.dangerBox} testID="delete-account-form">
                <Text style={styles.dangerTitle}>Delete account?</Text>
                <Text style={styles.dangerText}>This hides your listings, removes your saved items and signs you out everywhere. It cannot be undone.</Text>
                {hasPassword && <TextInput testID="delete-password" style={styles.input} placeholder="Confirm your password" placeholderTextColor={theme.colors.muted} value={delPw} onChangeText={setDelPw} secureTextEntry />}
                {delErr ? <Text style={{ color: theme.colors.error, fontSize: 13, fontWeight: "600" }} testID="delete-error">{delErr}</Text> : null}
                <View style={{ flexDirection: "row", gap: theme.spacing.sm }}>
                  <Button title="Keep my account" variant="outline" onPress={() => { setShowDelete(false); setDelErr(""); }} style={{ flex: 1 }} testID="cancel-delete-btn" />
                  <Pressable onPress={deleteAccount} disabled={saving === "delete" || (hasPassword && !delPw)} style={[styles.deleteBtn, { opacity: (hasPassword && !delPw) ? 0.4 : 1 }]} testID="confirm-delete-btn">
                    {saving === "delete" ? <ActivityIndicator color={theme.colors.onSurface} /> : <Text style={styles.deleteBtnText}>Delete forever</Text>}
                  </Pressable>
                </View>
              </View>
            )}
          </Card>

          {/* Support */}
          <Card>
            <Text style={styles.sectionTitle}>Support</Text>
            <Text style={styles.sectionSub}>We usually reply in a day or two.</Text>
            {!showSupport ? (
              <Button title="Get help" variant="outline" onPress={() => setShowSupport(true)} testID="show-support-btn" style={{ marginTop: theme.spacing.md }} />
            ) : supportSent ? (
              <View style={styles.successBox} testID="support-sent">
                <Ionicons name="checkmark-circle" size={24} color={theme.colors.brand} />
                <Text style={{ color: theme.colors.brand, fontWeight: "700" }}>Message sent! We&apos;ll be in touch.</Text>
              </View>
            ) : (
              <View style={{ gap: theme.spacing.sm, marginTop: theme.spacing.md }}>
                <TextInput testID="support-subject" style={styles.input} placeholder="Subject" placeholderTextColor={theme.colors.muted} value={subject} onChangeText={setSubject} />
                <TextInput testID="support-message" style={[styles.input, { minHeight: 100, textAlignVertical: "top" }]} placeholder="How can we help?" placeholderTextColor={theme.colors.muted} value={message} onChangeText={setMessage} multiline />
                <Button title="Send" onPress={sendSupport} loading={saving === "support"} testID="send-support-btn" />
              </View>
            )}
          </Card>

          {/* Legal */}
          <Card>
            <Text style={styles.sectionTitle}>Terms & Policies</Text>
            <Pressable onPress={() => setShowLegal("terms")} style={styles.linkRow} testID="terms-btn">
              <Text style={styles.linkText}>Terms of Service</Text>
              <Ionicons name="chevron-forward" size={16} color={theme.colors.muted} />
            </Pressable>
            <Pressable onPress={() => setShowLegal("privacy")} style={styles.linkRow} testID="privacy-btn">
              <Text style={styles.linkText}>Privacy Policy</Text>
              <Ionicons name="chevron-forward" size={16} color={theme.colors.muted} />
            </Pressable>
          </Card>

          <Text style={styles.version}>uRezource · v1.0.0</Text>
        </ScrollView>

        {/* Legal overlay */}
        {showLegal && (
          <View style={styles.overlay} testID="legal-overlay">
            <SafeAreaView style={styles.overlayContent}>
              <View style={styles.header}>
                <Pressable onPress={() => setShowLegal(null)} testID="close-legal"><Ionicons name="close" size={24} color={theme.colors.onSurface} /></Pressable>
                <Text style={styles.title}>{showLegal === "terms" ? "Terms of Service" : "Privacy Policy"}</Text>
                <View style={{ width: 24 }} />
              </View>
              <ScrollView contentContainerStyle={{ padding: theme.spacing.lg, gap: theme.spacing.md }}>
                <Text style={styles.legalTitle}>{showLegal === "terms" ? "uRezource Terms of Service" : "uRezource Privacy Policy"}</Text>
                <Text style={styles.legalMeta}>Last updated: Feb 2026</Text>
                <Text style={styles.legal}>{showLegal === "terms" ? TERMS : PRIVACY}</Text>
              </ScrollView>
            </SafeAreaView>
          </View>
        )}
      </KeyboardAvoidingView>
    </SafeAreaView>
  );
}

function ToggleRow({ icon, label, desc, value, onChange, loading, testID }: any) {
  return (
    <View style={styles.toggleRow}>
      <View style={styles.toggleIcon}><Ionicons name={icon} size={18} color={theme.colors.onSurface} /></View>
      <View style={{ flex: 1 }}>
        <Text style={styles.toggleLabel}>{label}</Text>
        <Text style={styles.toggleDesc}>{desc}</Text>
      </View>
      {loading ? <ActivityIndicator color={theme.colors.brandPrimary} /> : (
        <Switch
          testID={testID}
          value={value}
          onValueChange={onChange}
          trackColor={{ false: theme.colors.surfaceTertiary, true: theme.colors.brandPrimary }}
          thumbColor="#fff"
        />
      )}
    </View>
  );
}

const TERMS = `Welcome to uRezource. By using our platform, you agree to these terms.

1. Eligibility. You must be at least 18 or a currently enrolled post-secondary student in Canada.

2. Listings. You are responsible for the accuracy, safety, and legality of the services or items you list. Prohibited: illegal services, academic dishonesty, alcohol/drugs, weapons, adult content.

3. Bookings & Payments. uRezource collects a 20% platform fee on paid bookings. Providers receive 80% via Stripe Connect after the dispute window (7 days). Cancellations follow the listing's stated policy.

4. Trust & Safety. All users must respect others. Reports are reviewed within 48 hours. Repeat violations result in account termination.

5. Reviews. Reviews are only permitted after a completed transaction and must reflect a genuine experience.

6. Content Ownership. You retain rights to content you upload. You grant uRezource a limited license to display it in the app.

7. Limitation of Liability. uRezource is a platform, not a party to individual transactions. We make no warranty on quality or fitness of listings.

8. Termination. You can delete your account anytime. We may suspend accounts violating these terms.

9. Governing Law. These terms are governed by the laws of Ontario, Canada.

Contact: legal@urezource.example`;

const PRIVACY = `uRezource respects your privacy and complies with PIPEDA and provincial privacy laws.

1. Information We Collect
- Account: name, email, school, role mode
- Listings: photos, descriptions, prices
- Payments: processed by Stripe (we don't store card numbers)
- Usage: device, session logs, AI request history

2. How We Use It
- Match you with providers/seekers on your campus
- Process bookings and payouts
- Detect fraud and enforce safety policies
- Improve product quality

3. Sharing
- With other users: profile info visible on your listings
- Stripe: payment processing
- Never sold to third parties

4. Your Rights (PIPEDA)
- Access: request a copy of your data
- Correction: fix any inaccuracies
- Deletion: request account removal
- Withdrawal of consent

5. Data Storage
- Stored on secure servers in Canada or the US
- Retained while your account is active + 12 months

6. Cookies & Tracking
- Session cookies for auth
- No third-party ad trackers

7. Children
- Not for users under 18

8. Changes
- Material changes announced 30 days in advance

Contact: privacy@urezource.example`;

const styles = themed(() => ({
  safe: { flex: 1, backgroundColor: theme.colors.surface },
  header: { flexDirection: "row", alignItems: "center", justifyContent: "space-between", padding: theme.spacing.lg, borderBottomWidth: 1, borderBottomColor: theme.colors.border, backgroundColor: theme.colors.surface },
  title: { fontSize: 18, fontWeight: "800", color: theme.colors.onSurface },
  sectionTitle: { fontSize: 17, fontWeight: "700", color: theme.colors.onSurface },
  sectionSub: { fontSize: 13, color: theme.colors.onSurfaceSecondary, marginTop: 4 },
  toggleRow: { flexDirection: "row", alignItems: "center", gap: theme.spacing.md, paddingVertical: theme.spacing.md, borderTopWidth: 1, borderTopColor: theme.colors.border },
  toggleIcon: { width: 36, height: 36, borderRadius: 18, backgroundColor: theme.colors.surfaceSecondary, alignItems: "center", justifyContent: "center" },
  toggleLabel: { fontSize: 14, fontWeight: "700", color: theme.colors.onSurface },
  toggleDesc: { fontSize: 12, color: theme.colors.onSurfaceSecondary, marginTop: 2 },
  themeBtn: { flex: 1, alignItems: "center", padding: theme.spacing.md, borderRadius: theme.radius.md, backgroundColor: theme.colors.surfaceSecondary, gap: 4 },
  themeBtnActive: { backgroundColor: theme.colors.brandTertiary, borderWidth: 1.5, borderColor: theme.colors.brandPrimary },
  themeText: { fontSize: 12, color: theme.colors.onSurface },
  hint: { fontSize: 11, color: theme.colors.muted, marginTop: theme.spacing.sm, textAlign: "center" },
  linkRow: { flexDirection: "row", alignItems: "center", justifyContent: "space-between", paddingVertical: theme.spacing.md, borderTopWidth: 1, borderTopColor: theme.colors.border },
  linkText: { fontSize: 14, fontWeight: "600", color: theme.colors.onSurface },
  input: { minHeight: 48, borderRadius: theme.radius.md, backgroundColor: theme.colors.surfaceSecondary, paddingHorizontal: theme.spacing.lg, paddingVertical: theme.spacing.md, fontSize: 14, color: theme.colors.onSurface },
  successBox: { flexDirection: "row", alignItems: "center", gap: theme.spacing.sm, padding: theme.spacing.md, backgroundColor: theme.colors.brandTertiary, borderRadius: theme.radius.md, marginTop: theme.spacing.md },
  dangerBox: { marginTop: theme.spacing.md, padding: theme.spacing.md, borderRadius: theme.radius.md, borderWidth: 1, borderColor: theme.colors.error, gap: theme.spacing.sm },
  dangerTitle: { fontSize: 15, fontWeight: "800", color: theme.colors.error },
  dangerText: { fontSize: 13, color: theme.colors.onSurfaceSecondary, lineHeight: 18 },
  deleteBtn: { flex: 1, height: 54, borderRadius: theme.radius.pill, backgroundColor: theme.colors.error, alignItems: "center", justifyContent: "center" },
  deleteBtnText: { fontSize: 15, fontWeight: "700", color: theme.colors.onSurface },
  version: { textAlign: "center", color: theme.colors.muted, fontSize: 12, marginTop: theme.spacing.lg },
  overlay: { position: "absolute", top: 0, left: 0, right: 0, bottom: 0, backgroundColor: theme.colors.surface },
  overlayContent: { flex: 1 },
  legalTitle: { fontSize: 20, fontWeight: "800", color: theme.colors.onSurface },
  legalMeta: { fontSize: 12, color: theme.colors.muted },
  legal: { fontSize: 14, lineHeight: 22, color: theme.colors.onSurfaceSecondary },
}));

import { View, Text, StyleSheet, ScrollView, Pressable, Switch, TextInput, ActivityIndicator, Linking, KeyboardAvoidingView, Platform } from "react-native";
import { SafeAreaView } from "react-native-safe-area-context";
import { useRouter } from "expo-router";
import { useEffect, useState } from "react";
import { Ionicons } from "@expo/vector-icons";
import * as Haptics from "expo-haptics";

import { theme } from "@/src/theme";
import { Button, Card } from "@/src/ui";
import { api, authStore } from "@/src/api";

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
    } catch (e: any) { alert(e.message); }
    finally { setSaving(null); }
  };

  const setTheme = async (v: "light" | "dark" | "system") => {
    setSaving("theme");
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
    } catch (e: any) { alert(e.message); }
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
            <Text style={styles.sectionSub}>Control what alerts you get in-app.</Text>
            <ToggleRow
              icon="calendar" label="New bookings" desc="Get notified when someone books your listing"
              value={user.notify_bookings !== false} loading={saving === "notify_bookings"}
              onChange={(v) => toggle("notify_bookings", v)} testID="toggle-bookings"
            />
            <ToggleRow
              icon="chatbubble" label="Messages" desc="Get notified when you receive a message"
              value={user.notify_messages !== false} loading={saving === "notify_messages"}
              onChange={(v) => toggle("notify_messages", v)} testID="toggle-messages"
            />
            <ToggleRow
              icon="megaphone" label="Marketing & tips" desc="Occasional updates about new features"
              value={!!user.notify_marketing} loading={saving === "notify_marketing"}
              onChange={(v) => toggle("notify_marketing", v)} testID="toggle-marketing"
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
            <Text style={styles.hint}>Dark mode coming soon — your preference is saved.</Text>
          </Card>

          {/* Privacy */}
          <Card>
            <Text style={styles.sectionTitle}>Privacy</Text>
            <Text style={styles.sectionSub}>Your data belongs to you.</Text>
            <Pressable onPress={() => Linking.openURL("mailto:privacy@urezource.example?subject=Data%20export%20request")} style={styles.linkRow} testID="privacy-export">
              <Text style={styles.linkText}>Request my data</Text>
              <Ionicons name="chevron-forward" size={16} color={theme.colors.muted} />
            </Pressable>
            <Pressable onPress={() => Linking.openURL("mailto:privacy@urezource.example?subject=Delete%20my%20account")} style={styles.linkRow} testID="privacy-delete">
              <Text style={[styles.linkText, { color: theme.colors.error }]}>Delete my account</Text>
              <Ionicons name="chevron-forward" size={16} color={theme.colors.muted} />
            </Pressable>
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
                <Text style={{ color: theme.colors.brand, fontWeight: "700" }}>Message sent! We'll be in touch.</Text>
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

const styles = StyleSheet.create({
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
  version: { textAlign: "center", color: theme.colors.muted, fontSize: 12, marginTop: theme.spacing.lg },
  overlay: { ...StyleSheet.absoluteFillObject, backgroundColor: theme.colors.surface },
  overlayContent: { flex: 1 },
  legalTitle: { fontSize: 20, fontWeight: "800", color: theme.colors.onSurface },
  legalMeta: { fontSize: 12, color: theme.colors.muted },
  legal: { fontSize: 14, lineHeight: 22, color: theme.colors.onSurfaceSecondary },
});

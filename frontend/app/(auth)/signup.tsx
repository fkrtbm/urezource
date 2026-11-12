import { View, Text, TextInput, KeyboardAvoidingView, Platform, ScrollView, Pressable } from "react-native";
import { SafeAreaView } from "react-native-safe-area-context";
import { useRouter, useLocalSearchParams } from "expo-router";
import { useState } from "react";
import Ionicons from "@react-native-vector-icons/ionicons";

import { theme, themed } from "@/src/theme";
import { Button, Wordmark, BrandLogo } from "@/src/ui";
import { api, authStore } from "@/src/api";

const NAME_RE = /^[A-Za-z\u00C0-\u024F][A-Za-z\u00C0-\u024F' -]*$/;
const EMAIL_RE = /^[^\s@]+@[^\s@]+\.[^\s@]{2,}$/;
const PERSONAL_RE = /@(gmail|googlemail|outlook|hotmail|live|yahoo|icloud|me|aol|proton|protonmail|msn)\./i;

function validate(f: Record<string, string>): string | null {
  if (Object.values(f).some((v) => !v.trim())) return "Please fill in all fields.";
  if (!NAME_RE.test(f.first.trim()) || !NAME_RE.test(f.last.trim())) return "Names can only contain letters, spaces, hyphens and apostrophes.";
  if (!EMAIL_RE.test(f.email.trim())) return "Please enter a valid email address.";
  if (PERSONAL_RE.test(f.email.trim())) return "Use your school email, not a personal one (e.g. name@yourschool.ca).";
  const d = f.phone.replace(/\D/g, "");
  if (!(d.length === 10 || (d.length === 11 && d.startsWith("1")))) return "Enter a Canadian or US mobile number, e.g. (416) 555-0123.";
  const p = f.password;
  if (p.length < 8 || p.length > 128) return "Password must be 8–128 characters.";
  if (!/[a-z]/.test(p) || !/[A-Z]/.test(p) || !/\d/.test(p) || !/[^A-Za-z0-9]/.test(p)) return "Password needs an uppercase letter, a lowercase letter, a number and a symbol.";
  if (/\s/.test(p)) return "Password cannot contain spaces.";
  if (p !== f.confirm) return "Passwords don't match.";
  return null;
}

export default function Signup() {
  const router = useRouter();
  const { role } = useLocalSearchParams<{ role?: string }>();
  const [f, setF] = useState({ first: "", last: "", email: "", phone: "", password: "", confirm: "" });
  const [show, setShow] = useState(false);
  const [err, setErr] = useState("");
  const [loading, setLoading] = useState(false);
  const set = (k: keyof typeof f) => (v: string) => { setF((p) => ({ ...p, [k]: v })); setErr(""); };

  const onSubmit = async () => {
    const e = validate(f);
    if (e) { setErr(e); return; }
    setLoading(true);
    try {
      const data = await api("/auth/signup", {
        method: "POST",
        body: JSON.stringify({ email: f.email.trim().toLowerCase(), password: f.password, phone: f.phone,
          display_name: `${f.first.trim()} ${f.last.trim()}`, role_mode: role || "rezourcer" }),
      });
      // Signed in right away; the verify screen confirms the school email, then continues into the app.
      await authStore.saveToken(data.access_token);
      await authStore.saveUser(data.user);
      router.replace("/(auth)/verify");
    } catch (er: any) { setErr(er.message); } finally { setLoading(false); }
  };

  const field = (k: keyof typeof f, placeholder: string, props: any = {}) => (
    <TextInput testID={`signup-${k}`} style={styles.input} placeholder={placeholder} placeholderTextColor={theme.colors.muted}
      value={f[k]} onChangeText={set(k)} {...props} />
  );

  return (
    <SafeAreaView style={styles.safe} testID="signup-screen">
      <KeyboardAvoidingView style={{ flex: 1 }} behavior={Platform.OS === "ios" ? "padding" : "height"}>
        <ScrollView contentContainerStyle={styles.container} keyboardShouldPersistTaps="handled">
          <Pressable onPress={() => router.back()} style={styles.back} testID="signup-back">
            <Ionicons name="chevron-back" size={24} color={theme.colors.onSurface} />
          </Pressable>
          <BrandLogo size={56} />
          <Wordmark size={28} />
          <Text style={styles.title}>Create your account</Text>
          <Text style={styles.sub}>For Canadian post-secondary students. We&apos;ll send a code to your school email to confirm it.</Text>

          <View style={{ gap: theme.spacing.md, marginTop: theme.spacing.lg }}>
            <View style={styles.row}>
              <View style={{ flex: 1 }}>{field("first", "First name", { autoComplete: "given-name", textContentType: "givenName" })}</View>
              <View style={{ flex: 1 }}>{field("last", "Last name", { autoComplete: "family-name", textContentType: "familyName" })}</View>
            </View>
            {field("email", "School email (e.g. name@yourschool.ca)", { autoCapitalize: "none", keyboardType: "email-address", autoComplete: "email" })}
            {field("phone", "Mobile phone, e.g. (416) 555-0123", { keyboardType: "phone-pad", autoComplete: "tel", maxLength: 20 })}
            {field("password", "Password", { secureTextEntry: !show, autoComplete: "new-password", textContentType: "newPassword" })}
            {field("confirm", "Confirm password", { secureTextEntry: !show, autoComplete: "new-password" })}
            <Pressable onPress={() => setShow(!show)} style={styles.showRow} testID="signup-show-password">
              <Ionicons name={show ? "eye-off" : "eye"} size={18} color={theme.colors.onSurfaceSecondary} />
              <Text style={styles.hint}>{show ? "Hide passwords" : "Show passwords"} · 8+ characters with upper, lower, number and symbol</Text>
            </Pressable>
          </View>
          {err ? <Text style={styles.err} testID="signup-error">{err}</Text> : null}

          <View style={{ marginTop: theme.spacing.lg }}>
            <Button title="Create account" onPress={onSubmit} loading={loading} testID="signup-submit-btn" />
            <Pressable testID="signup-login-link" onPress={() => router.replace("/(auth)/login")} style={styles.loginLink}>
              <Text style={{ color: theme.colors.onSurfaceSecondary }}>
                Already have an account? <Text style={{ color: theme.colors.brandPrimary, fontWeight: "700" }}>Log in</Text>
              </Text>
            </Pressable>
          </View>
        </ScrollView>
      </KeyboardAvoidingView>
    </SafeAreaView>
  );
}

const styles = themed(() => ({
  safe: { flex: 1, backgroundColor: theme.colors.surface },
  container: { padding: theme.spacing.lg, gap: theme.spacing.sm, paddingBottom: theme.spacing.xxxl },
  back: { alignSelf: "flex-start", padding: theme.spacing.sm, marginBottom: theme.spacing.sm },
  title: { fontSize: 28, fontWeight: "800", color: theme.colors.onSurface, marginTop: theme.spacing.md, letterSpacing: -0.5 },
  sub: { fontSize: 14, color: theme.colors.onSurfaceSecondary, lineHeight: 20 },
  row: { flexDirection: "row", gap: theme.spacing.sm },
  input: { height: 54, borderRadius: theme.radius.md, backgroundColor: theme.colors.surfaceSecondary, paddingHorizontal: theme.spacing.lg, fontSize: 16, color: theme.colors.onSurface },
  showRow: { flexDirection: "row", alignItems: "center", gap: 8, minHeight: 44 },
  hint: { flex: 1, fontSize: 12, color: theme.colors.onSurfaceSecondary },
  err: { color: theme.colors.error, marginTop: theme.spacing.md, fontWeight: "600" },
  loginLink: { marginTop: theme.spacing.md, alignItems: "center", minHeight: 44, justifyContent: "center" },
}));

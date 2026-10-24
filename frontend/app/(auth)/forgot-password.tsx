import { View, Text, TextInput, KeyboardAvoidingView, Platform, ScrollView, Pressable } from "react-native";
import { SafeAreaView } from "react-native-safe-area-context";
import { useLocalSearchParams, useRouter } from "expo-router";
import { useState } from "react";
import Ionicons from "@react-native-vector-icons/ionicons";

import { theme, themed } from "@/src/theme";
import { Button, Wordmark } from "@/src/ui";
import { api } from "@/src/api";

export default function ForgotPassword() {
  const router = useRouter();
  const params = useLocalSearchParams<{ email?: string }>();
  const [email, setEmail] = useState(params.email || "");
  const [err, setErr] = useState("");
  const [loading, setLoading] = useState(false);
  const [sent, setSent] = useState(false);

  const submit = async () => {
    const em = email.trim().toLowerCase();
    if (!/^[^\s@]+@[^\s@]+\.[^\s@]+$/.test(em)) { setErr("Enter a valid email address"); return; }
    setErr(""); setLoading(true);
    try {
      await api("/auth/forgot-password", { method: "POST", body: JSON.stringify({ email: em }) });
      setSent(true);
    } catch (e: any) { setErr(e.message); }
    finally { setLoading(false); }
  };

  return (
    <SafeAreaView style={styles.safe} testID="forgot-screen">
      <KeyboardAvoidingView style={{ flex: 1 }} behavior={Platform.OS === "ios" ? "padding" : "height"}>
        <ScrollView contentContainerStyle={styles.container} keyboardShouldPersistTaps="handled">
          <Pressable onPress={() => router.back()} style={styles.back} testID="forgot-back" hitSlop={8}>
            <Ionicons name="chevron-back" size={24} color={theme.colors.onSurface} />
          </Pressable>
          <Wordmark size={30} />
          {sent ? (
            <View style={styles.sentBox} testID="forgot-sent">
              <Ionicons name="mail-open" size={44} color={theme.colors.brandPrimary} />
              <Text style={styles.title}>Check your inbox</Text>
              <Text style={styles.sub}>If an account exists for <Text style={{ color: theme.colors.onSurface, fontWeight: "700" }}>{email.trim()}</Text>, we&apos;ve sent a link to reset your password. It expires in 30 minutes.</Text>
              <Button title="Back to log in" onPress={() => router.replace("/(auth)/login")} style={{ marginTop: theme.spacing.lg }} testID="forgot-done-btn" />
              <Pressable onPress={() => setSent(false)} style={{ marginTop: theme.spacing.md, alignItems: "center" }}>
                <Text style={{ color: theme.colors.brandPrimary, fontWeight: "700" }}>Didn&apos;t get it? Try again</Text>
              </Pressable>
            </View>
          ) : (
            <>
              <Text style={styles.title}>Forgot your password?</Text>
              <Text style={styles.sub}>Enter the email you signed up with and we&apos;ll send you a reset link.</Text>
              <TextInput
                testID="forgot-email" style={[styles.input, { marginTop: theme.spacing.xl }]} placeholder="Email"
                placeholderTextColor={theme.colors.muted} value={email} onChangeText={setEmail}
                autoCapitalize="none" keyboardType="email-address" autoComplete="email" onSubmitEditing={submit} returnKeyType="send"
              />
              {err ? <Text style={styles.err} testID="forgot-error">{err}</Text> : null}
              <Button title="Send reset link" onPress={submit} loading={loading} style={{ marginTop: theme.spacing.xl }} testID="forgot-submit-btn" />
            </>
          )}
        </ScrollView>
      </KeyboardAvoidingView>
    </SafeAreaView>
  );
}

const styles = themed(() => ({
  safe: { flex: 1, backgroundColor: theme.colors.surface },
  container: { padding: theme.spacing.lg, gap: theme.spacing.sm },
  back: { alignSelf: "flex-start", padding: theme.spacing.sm, marginBottom: theme.spacing.md },
  title: { fontSize: 28, fontWeight: "800", color: theme.colors.onSurface, marginTop: theme.spacing.lg, letterSpacing: -0.5 },
  sub: { fontSize: 14, color: theme.colors.onSurfaceSecondary, marginTop: theme.spacing.xs, lineHeight: 20 },
  input: { height: 54, borderRadius: theme.radius.md, backgroundColor: theme.colors.surfaceSecondary, paddingHorizontal: theme.spacing.lg, fontSize: 16, color: theme.colors.onSurface },
  err: { color: theme.colors.error, marginTop: theme.spacing.md, fontWeight: "600" },
  sentBox: { marginTop: theme.spacing.xl, padding: theme.spacing.xl, backgroundColor: theme.colors.surfaceSecondary, borderRadius: theme.radius.lg, alignItems: "center", gap: theme.spacing.sm },
}));

import { View, Text, StyleSheet, TextInput, KeyboardAvoidingView, Platform, ScrollView } from "react-native";
import { SafeAreaView } from "react-native-safe-area-context";
import { useLocalSearchParams, useRouter } from "expo-router";
import { useState } from "react";
import Ionicons from "@react-native-vector-icons/ionicons";

import { theme } from "@/src/theme";
import { Button, Wordmark } from "@/src/ui";
import { api, authStore } from "@/src/api";
import { toast } from "@/src/toast";

export default function ResetPassword() {
  const router = useRouter();
  const { token } = useLocalSearchParams<{ token?: string }>();
  const [pw1, setPw1] = useState("");
  const [pw2, setPw2] = useState("");
  const [show, setShow] = useState(false);
  const [err, setErr] = useState("");
  const [loading, setLoading] = useState(false);

  const submit = async () => {
    if (pw1.length < 6) { setErr("Password must be at least 6 characters"); return; }
    if (pw1 !== pw2) { setErr("Passwords don't match"); return; }
    setErr(""); setLoading(true);
    try {
      const data = await api("/auth/reset-password", { method: "POST", body: JSON.stringify({ token, new_password: pw1 }) });
      const user = await authStore.saveSession(data);
      toast.success("Password updated — you're signed in");
      router.replace(user.institution_id ? "/(app)/(tabs)/explore" : "/(auth)/institution");
    } catch (e: any) { setErr(e.message); }
    finally { setLoading(false); }
  };

  if (!token) {
    return (
      <SafeAreaView style={styles.safe} testID="reset-screen">
        <View style={styles.container}>
          <Wordmark size={30} />
          <Text style={styles.title}>Invalid link</Text>
          <Text style={styles.sub}>This reset link is missing its token. Request a new one from the login screen.</Text>
          <Button title="Request a new link" onPress={() => router.replace("/(auth)/forgot-password" as any)} style={{ marginTop: theme.spacing.xl }} />
        </View>
      </SafeAreaView>
    );
  }

  return (
    <SafeAreaView style={styles.safe} testID="reset-screen">
      <KeyboardAvoidingView style={{ flex: 1 }} behavior={Platform.OS === "ios" ? "padding" : "height"}>
        <ScrollView contentContainerStyle={styles.container} keyboardShouldPersistTaps="handled">
          <Wordmark size={30} />
          <Text style={styles.title}>Choose a new password</Text>
          <Text style={styles.sub}>Make it at least 6 characters. You'll be signed in on this device right after.</Text>
          <View style={{ gap: theme.spacing.md, marginTop: theme.spacing.xl }}>
            <View style={styles.pwRow}>
              <TextInput testID="reset-pw1" style={[styles.input, { flex: 1 }]} placeholder="New password" placeholderTextColor={theme.colors.muted} value={pw1} onChangeText={setPw1} secureTextEntry={!show} autoComplete="new-password" />
              <Ionicons name={show ? "eye-off" : "eye"} size={20} color={theme.colors.muted} onPress={() => setShow((s) => !s)} style={{ padding: 8 }} />
            </View>
            <TextInput testID="reset-pw2" style={styles.input} placeholder="Confirm new password" placeholderTextColor={theme.colors.muted} value={pw2} onChangeText={setPw2} secureTextEntry={!show} onSubmitEditing={submit} returnKeyType="done" />
          </View>
          {err ? <Text style={styles.err} testID="reset-error">{err}</Text> : null}
          <Button title="Update password" onPress={submit} loading={loading} style={{ marginTop: theme.spacing.xl }} testID="reset-submit-btn" />
        </ScrollView>
      </KeyboardAvoidingView>
    </SafeAreaView>
  );
}

const styles = StyleSheet.create({
  safe: { flex: 1, backgroundColor: theme.colors.surface },
  container: { padding: theme.spacing.lg, paddingTop: theme.spacing.xxl, gap: theme.spacing.sm },
  title: { fontSize: 28, fontWeight: "800", color: theme.colors.onSurface, marginTop: theme.spacing.lg, letterSpacing: -0.5 },
  sub: { fontSize: 14, color: theme.colors.onSurfaceSecondary, marginTop: theme.spacing.xs, lineHeight: 20 },
  pwRow: { flexDirection: "row", alignItems: "center", gap: 4, backgroundColor: theme.colors.surfaceSecondary, borderRadius: theme.radius.md, paddingRight: 6 },
  input: { height: 54, borderRadius: theme.radius.md, backgroundColor: theme.colors.surfaceSecondary, paddingHorizontal: theme.spacing.lg, fontSize: 16, color: theme.colors.onSurface },
  err: { color: theme.colors.error, marginTop: theme.spacing.md, fontWeight: "600" },
});

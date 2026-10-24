import { View, Text, TextInput, KeyboardAvoidingView, Platform, ScrollView, Pressable } from "react-native";
import { SafeAreaView } from "react-native-safe-area-context";
import { useRouter } from "expo-router";
import { useState } from "react";
import Ionicons from "@react-native-vector-icons/ionicons";

import { theme, themed } from "@/src/theme";
import { Button, Wordmark, BrandLogo } from "@/src/ui";
import { api, authStore } from "@/src/api";
import { registerForPush } from "@/src/push";
import { SocialButtons } from "@/src/SocialButtons";

export default function Login() {
  const router = useRouter();
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [err, setErr] = useState("");
  const [loading, setLoading] = useState(false);

  const onSubmit = async () => {
    setErr("");
    setLoading(true);
    try {
    

      const data = await api("/auth/login", { method: "POST", body: JSON.stringify({ email, password }) });
      await authStore.saveToken(data.access_token);
      await authStore.saveUser(data.user);
      registerForPush();
      if (!data.user.institution_id) router.replace("/(auth)/institution");
      else router.replace("/(app)/(tabs)/explore");
    } catch (e: any) { setErr(e.message); }
    finally { setLoading(false); }
  };

  return (
    <SafeAreaView style={styles.safe} testID="login-screen">
      <KeyboardAvoidingView style={{ flex: 1 }} behavior={Platform.OS === "ios" ? "padding" : "height"}>
        <ScrollView contentContainerStyle={styles.container} keyboardShouldPersistTaps="handled">
          <Pressable onPress={() => router.back()} style={styles.back}>
            <Ionicons name="chevron-back" size={24} color={theme.colors.onSurface} />
          </Pressable>
          <BrandLogo size={64} />
          <Wordmark size={30} />
          <Text style={styles.title}>Welcome back</Text>
          <Text style={styles.sub}>Log in to continue rezourcing.</Text>

          <View style={{ gap: theme.spacing.md, marginTop: theme.spacing.xl }}>
            <TextInput testID="login-email" style={styles.input} placeholder="Email" placeholderTextColor={theme.colors.muted} value={email} onChangeText={setEmail} autoCapitalize="none" keyboardType="email-address" autoComplete="email" />
            <TextInput testID="login-password" style={styles.input} placeholder="Password" placeholderTextColor={theme.colors.muted} value={password} onChangeText={setPassword} secureTextEntry autoComplete="password" onSubmitEditing={onSubmit} returnKeyType="go" />
            <Pressable testID="forgot-password-link" onPress={() => router.push({ pathname: "/(auth)/forgot-password", params: { email } } as any)} style={{ alignSelf: "flex-end" }} hitSlop={8}>
              <Text style={{ color: theme.colors.brandPrimary, fontWeight: "700", fontSize: 13 }}>Forgot password?</Text>
            </Pressable>
          </View>
          {err ? <Text style={styles.err} testID="login-error">{err}</Text> : null}

          <View style={{ marginTop: theme.spacing.lg }}>
            <Button title="Log in" onPress={onSubmit} loading={loading} testID="login-submit-btn" />
            <View style={{ marginTop: theme.spacing.md }}><SocialButtons /></View>
            <Pressable testID="login-signup-link" onPress={() => router.replace("/(auth)/welcome")} style={{ marginTop: theme.spacing.md, alignItems: "center" }}>
              <Text style={{ color: theme.colors.onSurfaceSecondary }}>
                New to uRezource? <Text style={{ color: theme.colors.brandPrimary, fontWeight: "700" }}>Sign up</Text>
              </Text>
            </Pressable>
            <View style={styles.demoBox}>
              <Text style={styles.demoTitle}>Demo accounts</Text>
              <Text style={styles.demoText}>maya@urezource.ca / Demo1234!</Text>
              <Text style={styles.demoText}>admin@urezource.ca / Admin1234!</Text>
            </View>
          </View>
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
  sub: { fontSize: 14, color: theme.colors.onSurfaceSecondary, marginTop: theme.spacing.xs },
  input: { height: 54, borderRadius: theme.radius.md, backgroundColor: theme.colors.surfaceSecondary, paddingHorizontal: theme.spacing.lg, fontSize: 16, color: theme.colors.onSurface },
  err: { color: theme.colors.error, marginTop: theme.spacing.md, fontWeight: "600" },
  demoBox: { marginTop: theme.spacing.xl, padding: theme.spacing.md, backgroundColor: theme.colors.surfaceSecondary, borderRadius: theme.radius.md },
  demoTitle: { fontSize: 12, fontWeight: "700", color: theme.colors.onSurfaceSecondary, marginBottom: 4 },
  demoText: { fontSize: 12, color: theme.colors.onSurfaceSecondary, fontFamily: Platform.select({ ios: "Menlo", android: "monospace" }) },
}));

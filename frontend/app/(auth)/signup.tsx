import { View, Text, TextInput, KeyboardAvoidingView, Platform, ScrollView, Pressable } from "react-native";
import { SafeAreaView } from "react-native-safe-area-context";
import { useRouter, useLocalSearchParams } from "expo-router";
import { useState } from "react";
import Ionicons from "@react-native-vector-icons/ionicons";

import { theme, themed } from "@/src/theme";
import { Button, Wordmark, BrandLogo } from "@/src/ui";
import { SocialButtons } from "@/src/SocialButtons";
import { api, authStore } from "@/src/api";

export default function Signup() {
  const router = useRouter();
  const { role } = useLocalSearchParams<{ role?: string }>();
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [name, setName] = useState("");
  const [err, setErr] = useState("");
  const [loading, setLoading] = useState(false);

  function validateSignup(name: string, email: string, password: string): string | null {
    const NAME_RE = /^[A-Za-z\u00C0-\u024F]+(?:\s+[A-Za-z\u00C0-\u024F]+)+$/; // letters only, at least 2 words
const EMAIL_RE = /^[^\s@]+@[^\s@]+\.[^\s@]{2,}$/;

    if (!name.trim() || !email.trim() || !password) {
      return "Please fill in all fields.";
    }

    if (!NAME_RE.test(name.trim())) {
      return "Please enter your full name with a space between first and last name (letters only), e.g. John Smith.";
    }

    if (!EMAIL_RE.test(email.trim())) {
      return "Please enter a valid email address.";
    }

    if (password.length < 8) return "Password must be at least 8 characters.";
    if (password.length > 128) return "Password must be 128 characters or fewer.";
    if (!/[a-z]/.test(password)) return "Password must include a lowercase letter.";
    if (!/[A-Z]/.test(password)) return "Password must include an uppercase letter.";
    if (!/\d/.test(password)) return "Password must include a number.";
    if (!/[^A-Za-z0-9]/.test(password)) return "Password must include a special character (e.g. ! @ # $).";
    if (/\s/.test(password)) return "Password cannot contain spaces.";

    return null;
  }

  const onSubmit = async () => {
  setErr("");

  const error = validateSignup(name, email, password);
  if (error) {
    setErr(error);
    return;
  }

  setLoading(true);
  try {
    const data = await api("/auth/signup", {
      method: "POST",
      body: JSON.stringify({
        email: email.trim().toLowerCase(),
        password,
        display_name: name.trim(),
        role_mode: role || "rezourcer",
      }),
    });
    await authStore.saveToken(data.access_token);
    await authStore.saveUser(data.user);
    router.replace("/(auth)/institution");
  } catch (e: any) {
    setErr(e.message);
  } finally {
    setLoading(false);
  }
};
  return (
    <SafeAreaView style={styles.safe} testID="signup-screen">
      <KeyboardAvoidingView style={{ flex: 1 }} behavior={Platform.OS === "ios" ? "padding" : "height"}>
        <ScrollView contentContainerStyle={styles.container} keyboardShouldPersistTaps="handled">
          <Pressable onPress={() => router.back()} style={styles.back}>
            <Ionicons name="chevron-back" size={24} color={theme.colors.onSurface} />
          </Pressable>
          <BrandLogo size={64} />
          <Wordmark size={30} />
          <Text style={styles.title}>Create your account</Text>
          <Text style={styles.sub}>Mode: <Text style={{ color: theme.colors.brandPrimary, fontWeight: "700" }}>{role || "Rezourcer"}</Text></Text>

          <View style={{ gap: theme.spacing.md, marginTop: theme.spacing.xl }}>
            <TextInput testID="signup-name" style={styles.input} placeholder="Full name" placeholderTextColor={theme.colors.muted} value={name} onChangeText={setName} />
            <TextInput testID="signup-email" style={styles.input} placeholder="Email" placeholderTextColor={theme.colors.muted} value={email} onChangeText={setEmail} autoCapitalize="none" keyboardType="email-address" />
            <TextInput testID="signup-password" style={styles.input} placeholder="Password" placeholderTextColor={theme.colors.muted} value={password} onChangeText={setPassword} secureTextEntry />
          </View>
          {err ? <Text style={styles.err} testID="signup-error">{err}</Text> : null}

          <View style={{ marginTop: theme.spacing.xl }}>
            <Button title="Create account" onPress={onSubmit} loading={loading} testID="signup-submit-btn" />
            <View style={{ marginTop: theme.spacing.md }}><SocialButtons roleMode={role} /></View>
            <Pressable testID="signup-login-link" onPress={() => router.replace("/(auth)/login")} style={{ marginTop: theme.spacing.md, alignItems: "center" }}>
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
  container: { padding: theme.spacing.lg, gap: theme.spacing.sm },
  back: { alignSelf: "flex-start", padding: theme.spacing.sm, marginBottom: theme.spacing.md },
  title: { fontSize: 28, fontWeight: "800", color: theme.colors.onSurface, marginTop: theme.spacing.lg, letterSpacing: -0.5 },
  sub: { fontSize: 14, color: theme.colors.onSurfaceSecondary, marginTop: theme.spacing.xs },
  input: {
    height: 54, borderRadius: theme.radius.md, backgroundColor: theme.colors.surfaceSecondary,
    paddingHorizontal: theme.spacing.lg, fontSize: 16, color: theme.colors.onSurface,
  },
  err: { color: theme.colors.error, marginTop: theme.spacing.md, fontWeight: "600" },
}));

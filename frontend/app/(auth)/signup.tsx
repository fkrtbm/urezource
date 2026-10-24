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

  const onSubmit = async () => {
    setErr("");
    if (!email || !password || !name) { setErr("Please fill in all fields"); return; }
    // Name must not contain any numbers
    // Test if the name contains ANY character that is NOT a letter or space
    if (!/^[a-zA-Z\s]*$/.test(name)) {
      setErr("Name cannot contain numbers, symbols, or special characters.");
    } else {
      setErr(""); // Clear error if valid
    }   

    setLoading(true);
    try {
      const data = await api("/auth/signup", {
        method: "POST",
        body: JSON.stringify({ email, password, display_name: name, role_mode: role || "rezourcer" }),
      });
      await authStore.saveToken(data.access_token);
      await authStore.saveUser(data.user);
      router.replace("/(auth)/institution");
    } catch (e: any) { setErr(e.message); }
    finally { setLoading(false); }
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
            <TextInput testID="signup-password" style={styles.input} placeholder="Password (min 6 chars)" placeholderTextColor={theme.colors.muted} value={password} onChangeText={setPassword} secureTextEntry />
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

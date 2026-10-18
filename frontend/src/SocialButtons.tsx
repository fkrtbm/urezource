import React, { useEffect, useState } from "react";
import { View, Text, StyleSheet, Pressable, Platform, ActivityIndicator } from "react-native";
import { useRouter } from "expo-router";
import * as AppleAuthentication from "expo-apple-authentication";
import Ionicons from "@react-native-vector-icons/ionicons";

import { theme } from "./theme";
import { toast } from "./toast";
import { registerForPush } from "./push";
import { appleAvailable, signInWithApple, signInWithGoogle } from "./social-auth";

/** Google + Apple buttons shared by login & signup. Routes the user after a successful native sign-in. */
export function SocialButtons({ roleMode }: { roleMode?: string }) {
  const router = useRouter();
  const [apple, setApple] = useState(false);
  const [busy, setBusy] = useState<"google" | "apple" | null>(null);

  useEffect(() => { appleAvailable().then(setApple); }, []);

  const finish = (user: any | null) => {
    if (!user) return;
    registerForPush();
    router.replace(user.institution_id ? "/(app)/(tabs)/explore" : "/(auth)/institution");
  };

  const google = async () => {
    setBusy("google");
    try { finish(await signInWithGoogle()); }
    catch (e: any) { toast.error(e.message || "Google sign-in failed"); }
    finally { setBusy(null); }
  };
  const appleSignIn = async () => {
    setBusy("apple");
    try { finish(await signInWithApple(roleMode)); }
    catch (e: any) { toast.error(e.message || "Apple sign-in failed"); }
    finally { setBusy(null); }
  };

  return (
    <View style={{ gap: theme.spacing.sm }}>
      <View style={styles.dividerRow}>
        <View style={styles.divider} /><Text style={styles.dividerText}>or continue with</Text><View style={styles.divider} />
      </View>
      <Pressable onPress={google} disabled={!!busy} style={({ pressed }) => [styles.btn, { opacity: pressed || busy ? 0.7 : 1 }]} testID="google-signin-btn">
        {busy === "google" ? <ActivityIndicator color={theme.colors.onSurface} /> : (
          <>
            <Ionicons name="logo-google" size={18} color={theme.colors.onSurface} />
            <Text style={styles.btnText}>Continue with Google</Text>
          </>
        )}
      </Pressable>
      {apple && Platform.OS === "ios" && (
        <AppleAuthentication.AppleAuthenticationButton
          buttonType={AppleAuthentication.AppleAuthenticationButtonType.CONTINUE}
          buttonStyle={AppleAuthentication.AppleAuthenticationButtonStyle.WHITE}
          cornerRadius={999}
          style={{ height: 54 }}
          onPress={appleSignIn}
          testID="apple-signin-btn"
        />
      )}
    </View>
  );
}

const styles = StyleSheet.create({
  dividerRow: { flexDirection: "row", alignItems: "center", gap: theme.spacing.md, marginVertical: theme.spacing.sm },
  divider: { flex: 1, height: 1, backgroundColor: theme.colors.border },
  dividerText: { fontSize: 12, color: theme.colors.muted },
  btn: { height: 54, borderRadius: theme.radius.pill, borderWidth: 1, borderColor: theme.colors.borderStrong, backgroundColor: theme.colors.surfaceSecondary, flexDirection: "row", alignItems: "center", justifyContent: "center", gap: 10 },
  btnText: { fontSize: 16, fontWeight: "700", color: theme.colors.onSurface },
});

import { useEffect } from "react";
import { View, ActivityIndicator, Platform } from "react-native";
import { useRouter } from "expo-router";
import * as Linking from "expo-linking";

import { authStore } from "@/src/api";
import { theme } from "@/src/theme";
import { toast } from "@/src/toast";
import { exchangeSessionId, extractSessionId } from "@/src/social-auth";
import { registerForPush } from "@/src/push";

export default function Index() {
  const router = useRouter();

  useEffect(() => {
    (async () => {
      // 1) A Google sign-in redirect (web: #session_id in URL; native cold start: deep link) takes priority.
      let sid: string | null = null;
      if (Platform.OS === "web" && typeof window !== "undefined") {
        sid = extractSessionId(window.location.hash) || extractSessionId(window.location.search);
      } else {
        sid = extractSessionId(await Linking.getInitialURL());
      }
      if (sid) {
        try {
          const user = await exchangeSessionId(sid);
          if (Platform.OS === "web") {
            const url = new URL(window.location.href);
            url.searchParams.delete("session_id");
            url.hash = url.hash.replace(/([?#&])session_id=[^&#]+&?/, "$1").replace(/[?#&]$/, "");
            window.history.replaceState(window.history.state, "", url.toString());
          }
          if (user) {
            registerForPush();
            router.replace(user.needs_verification ? "/(auth)/verify" : user.institution_id ? "/(app)/(tabs)/explore" : "/(auth)/institution");
            return;
          }
        } catch (e: any) {
          toast.error(e.message || "Google sign-in failed");
        }
      }
      // 2) Normal boot
      const token = await authStore.getToken();
      const onboarded = await authStore.isOnboarded();
      if (token) router.replace("/(app)/(tabs)/explore");
      else if (onboarded) router.replace("/(auth)/login");
      else router.replace("/(auth)/welcome");
    })();
  }, []);

  return (
    <View style={{ flex: 1, alignItems: "center", justifyContent: "center", backgroundColor: theme.colors.surface }}>
      <ActivityIndicator color={theme.colors.brandPrimary} size="large" />
    </View>
  );
}

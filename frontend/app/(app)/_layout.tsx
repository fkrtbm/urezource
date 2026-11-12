import { Stack, useRouter } from "expo-router";
import { useEffect } from "react";
import { api, authStore } from "@/src/api";
import { theme } from "@/src/theme";

export default function AppLayout() {
  const router = useRouter();
  useEffect(() => {
    // One-time gate: every account confirms a school email + phone with a code before using the app.
    api("/auth/me").then((u) => {
      authStore.saveUser(u);
      if (u?.needs_verification) router.replace("/(auth)/verify");
    }).catch(() => {});
  }, []); // eslint-disable-line react-hooks/exhaustive-deps
  return (
    <Stack screenOptions={{ headerShown: false, animation: "slide_from_right", contentStyle: { backgroundColor: theme.colors.surface } }}>
      <Stack.Screen name="(tabs)" />
      <Stack.Screen name="create-listing" options={{ presentation: "modal" }} />
      <Stack.Screen name="create-guide" options={{ presentation: "modal" }} />
      <Stack.Screen name="listing/[id]" />
      <Stack.Screen name="guide/[id]" />
      <Stack.Screen name="user/[id]" />
      <Stack.Screen name="my-listings" />
      <Stack.Screen name="saved" />
      <Stack.Screen name="ai-search" options={{ presentation: "modal" }} />
      <Stack.Screen name="conversation/[id]" />
      <Stack.Screen name="booking/[id]" />
      <Stack.Screen name="settings" />
      <Stack.Screen name="admin" />
      <Stack.Screen name="notifications" />
      <Stack.Screen name="leaderboard" />
    </Stack>
  );
}

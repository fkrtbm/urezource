import { Stack, useRouter } from "expo-router";
import * as SplashScreen from "expo-splash-screen";
import * as Notifications from "expo-notifications";
import * as Linking from "expo-linking";
import { useEffect, useState } from "react";
import { LogBox, Platform, StatusBar } from "react-native";
import AsyncStorage from "@react-native-async-storage/async-storage";
import { SafeAreaProvider } from "react-native-safe-area-context";
import { GestureHandlerRootView } from "react-native-gesture-handler";

import { useIconFonts } from "@/src/hooks/use-icon-fonts";
import { theme, themeStore } from "@/src/theme";
import { ToastProvider, toast } from "@/src/toast";
import { authStore } from "@/src/api";
import { AnimatedSplash } from "@/src/AnimatedSplash";

LogBox.ignoreAllLogs(true);
SplashScreen.preventAutoHideAsync();

// Foreground push handler — MODULE SCOPE (per push playbook)
if (Platform.OS !== "web") {
  Notifications.setNotificationHandler({
    handleNotification: async () => ({
      shouldShowAlert: true,
      shouldPlaySound: true,
      shouldSetBadge: true,
      shouldShowBanner: true,
      shouldShowList: true,
    }),
  });
}

// Android channel — MODULE SCOPE
if (Platform.OS === "android") {
  Notifications.setNotificationChannelAsync("default", {
    name: "Default",
    importance: Notifications.AndroidImportance.MAX,
    sound: "default",
  }).catch(() => {});
}

export default function RootLayout() {
  const [fontsLoaded, error] = useIconFonts();
  const [themeReady, setThemeReady] = useState(false);
  const [themeV, setThemeV] = useState(themeStore.getVersion());
  useEffect(() => {
    const unsub = themeStore.subscribe(setThemeV);
    themeStore.init().finally(() => setThemeReady(true));
    return unsub;
  }, []);
  const loaded = fontsLoaded && themeReady;
  const router = useRouter();

  // The AnimatedSplash overlay hides the native splash once it's painted (seamless hand-off); this is a safety net.
  useEffect(() => { if (loaded || error) { const t = setTimeout(() => SplashScreen.hideAsync().catch(() => {}), 2500); return () => clearTimeout(t); } }, [loaded, error]);

  // Expired/invalid session anywhere in the app → back to login
  useEffect(() => {
    authStore.onUnauthorized(() => { toast.error("Your session expired. Please log in again."); router.replace("/(auth)/login"); });
    return () => authStore.onUnauthorized(null);
  }, [router]);

  useEffect(() => {
    if (Platform.OS === "web") return;

    const tapSub = Notifications.addNotificationResponseReceivedListener((response) => {
      const data = (response.notification.request.content.data || {}) as any;
      const url = data.deeplink || data.action_url;
      if (!url) return;
      if (url.startsWith("http")) Linking.openURL(url);
      else router.push(url as any);
    });

    Notifications.getLastNotificationResponseAsync().then((response) => {
      if (!response) return;
      const data = (response.notification.request.content.data || {}) as any;
      const url = data.deeplink || data.action_url;
      if (url) {
        if (url.startsWith("http")) Linking.openURL(url);
        else router.push(url as any);
      }
    }).catch(() => {});

    // Weekly nudge for denied permissions
    (async () => {
      try {
        const { status, canAskAgain } = await Notifications.getPermissionsAsync();
        if (status !== "denied" || canAskAgain) return;
        const lastNudge = await AsyncStorage.getItem("pushNudgeAt");
        const oneWeek = 7 * 24 * 60 * 60 * 1000;
        if (lastNudge && Date.now() - Number(lastNudge) <= oneWeek) return;
        await AsyncStorage.setItem("pushNudgeAt", String(Date.now()));
      } catch {}
    })();

    return () => { tapSub.remove(); };
  }, [router]);

  if (!loaded && !error) return null;

  return (
    <GestureHandlerRootView style={{ flex: 1, backgroundColor: theme.colors.surface }}>
      <SafeAreaProvider>
        <ToastProvider>
        <StatusBar barStyle={theme.mode === "dark" ? "light-content" : "dark-content"} backgroundColor={theme.colors.surface} />
        <Stack key={`theme-${themeV}`} screenOptions={{ headerShown: false, contentStyle: { backgroundColor: theme.colors.surface } }}>
          <Stack.Screen name="index" />
          <Stack.Screen name="(auth)" />
          <Stack.Screen name="(app)" />
          <Stack.Screen name="listing/[id]" options={{ presentation: "card" }} />
        </Stack>
        </ToastProvider>
      </SafeAreaProvider>
      <AnimatedSplash ready={loaded || !!error} />
    </GestureHandlerRootView>
  );
}

import { Platform } from "react-native";
import * as Notifications from "expo-notifications";
import { api, authStore } from "./api";

export async function registerForPush(): Promise<void> {
  try {
    if (Platform.OS === "web") return;
    const user = await authStore.getUser();
    if (!user?.id) return;

    const { status, canAskAgain } = await Notifications.getPermissionsAsync();
    let finalStatus = status;
    if (status !== "granted" && canAskAgain) {
      const req = await Notifications.requestPermissionsAsync();
      finalStatus = req.status;
    }
    if (finalStatus !== "granted") return;

    const tokenResp = await Notifications.getDevicePushTokenAsync();
    if (!tokenResp?.data) return;
    await api("/register-push", {
      method: "POST",
      body: JSON.stringify({
        user_id: user.id,
        platform: Platform.OS,
        device_token: tokenResp.data,
      }),
    });
  } catch (e) {
    // Silently ignore in preview / Expo Go — no crash
    console.log("Push registration skipped:", (e as any)?.message || e);
  }
}

import { Alert, Linking, Platform } from "react-native";
import * as Notifications from "expo-notifications";
import AsyncStorage from "@react-native-async-storage/async-storage";
import { api, authStore } from "./api";

const PROMPT_COUNT_KEY = "pushPromptCount";
const MAX_PROMPTS = 2; // first ask + at most one re-ask after denial

async function sendTokenToBackend(): Promise<void> {
  const user = await authStore.getUser();
  if (!user?.id) return;
  const tokenResp = await Notifications.getDevicePushTokenAsync();
  if (!tokenResp?.data) return;
  await api("/register-push", {
    method: "POST",
    body: JSON.stringify({ user_id: user.id, platform: Platform.OS, device_token: tokenResp.data }),
  });
}

/** Silent: registers the device only if alerts were already allowed. Never shows a system prompt. */
export async function registerForPush(): Promise<void> {
  try {
    if (Platform.OS === "web") return;
    const { status } = await Notifications.getPermissionsAsync();
    if (status === "granted") await sendTokenToBackend();
  } catch (e) {
    console.log("Push registration skipped:", (e as any)?.message || e);
  }
}

function confirm(title: string, message: string, okLabel: string): Promise<boolean> {
  return new Promise((resolve) => {
    Alert.alert(title, message, [
      { text: "Not now", style: "cancel", onPress: () => resolve(false) },
      { text: okLabel, onPress: () => resolve(true) },
    ], { cancelable: true, onDismiss: () => resolve(false) });
  });
}

const sleep = (ms: number) => new Promise((r) => setTimeout(r, ms));
let asking = false; // one prompt at a time, never stacked

/** Contextual ask — call right after the student books or sends a message. */
export async function promptForPushAfterAction(reason: "booking" | "message"): Promise<void> {
  if (Platform.OS === "web" || asking) return;
  asking = true;
  try {
    await sleep(900); // let the screen change finish before asking
    const perm = await Notifications.getPermissionsAsync();
    if (perm.status === "granted") { await sendTokenToBackend(); return; }

    const count = Number((await AsyncStorage.getItem(PROMPT_COUNT_KEY)) || 0);
    if (count >= MAX_PROMPTS) return;
    await AsyncStorage.setItem(PROMPT_COUNT_KEY, String(count + 1));

    const why = reason === "booking"
      ? "Get an alert the moment your booking is confirmed, updated or messaged about."
      : "Get an alert as soon as they reply, so you never miss a deal.";

    if (!perm.canAskAgain) {
      const go = await confirm("Turn on alerts in Settings", `${why} Alerts are off for uRezource — you can turn them on in Settings.`, "Open Settings");
      if (go) Linking.openSettings();
      return;
    }

    const yes = await confirm("Stay in the loop?", why, "Turn on alerts");
    if (!yes) return;
    await sleep(400); // our dialog closes fully before the system one opens
    const req = await Notifications.requestPermissionsAsync();
    if (req.status === "granted") await sendTokenToBackend();
    else if (!req.canAskAgain) {
      const go = await confirm("Alerts are off", "You can turn on booking and message alerts anytime in Settings.", "Open Settings");
      if (go) Linking.openSettings();
    }
  } catch (e) {
    console.log("Push prompt skipped:", (e as any)?.message || e);
  } finally {
    asking = false;
  }
}

import { Platform } from "react-native";
import * as WebBrowser from "expo-web-browser";
import * as Linking from "expo-linking";
import * as AppleAuthentication from "expo-apple-authentication";
import { api, authStore } from "./api";

WebBrowser.maybeCompleteAuthSession();

const AUTH_URL = "https://auth.emergentagent.com/";
const usedSessionIds = new Set<string>();

export function extractSessionId(url?: string | null): string | null {
  if (!url) return null;
  const m = url.match(/[?#&]session_id=([^&#]+)/);
  return m ? decodeURIComponent(m[1]) : null;
}

/** Exchange a one-time Emergent session_id for our JWT. Guarded against double-sends. */
export async function exchangeSessionId(sessionId: string) {
  if (usedSessionIds.has(sessionId)) return null;
  usedSessionIds.add(sessionId);
  const data = await api("/auth/session", { method: "POST", body: JSON.stringify({ session_id: sessionId }) });
  return authStore.saveSession(data);
}

/** Start Google sign-in. On web this navigates away; on native it resolves with the user (or null if cancelled). */
export async function signInWithGoogle(): Promise<any | null> {
  if (Platform.OS === "web") {
    const redirect = window.location.origin + "/";
    window.location.href = `${AUTH_URL}?redirect=${encodeURIComponent(redirect)}`;
    return null;
  }
  const redirectUrl = Linking.createURL("");
  const authUrl = `${AUTH_URL}?redirect=${encodeURIComponent(redirectUrl)}`;
  let captured: string | null = null;
  const sub = Linking.addEventListener("url", (e) => { captured = captured || extractSessionId(e.url); });
  try {
    const result: any = await WebBrowser.openAuthSessionAsync(authUrl, redirectUrl);
    let sid = extractSessionId(result?.url) || captured;
    if (!sid) {
      await new Promise((r) => setTimeout(r, 400)); // Android may deliver the deep link slightly after dismiss
      sid = captured || extractSessionId(await Linking.getInitialURL());
    }
    if (!sid) return null;
    return exchangeSessionId(sid);
  } finally { sub.remove(); }
}

export async function appleAvailable(): Promise<boolean> {
  if (Platform.OS !== "ios") return false;
  try { return await AppleAuthentication.isAvailableAsync(); } catch { return false; }
}

/** Native Sign in with Apple (iOS only). Resolves with the user, or null if the user cancelled. */
export async function signInWithApple(roleMode?: string): Promise<any | null> {
  let cred: AppleAuthentication.AppleAuthenticationCredential;
  try {
    cred = await AppleAuthentication.signInAsync({
      requestedScopes: [AppleAuthentication.AppleAuthenticationScope.FULL_NAME, AppleAuthentication.AppleAuthenticationScope.EMAIL],
    });
  } catch (e: any) {
    if (e?.code === "ERR_REQUEST_CANCELED") return null;
    throw e;
  }
  if (!cred.identityToken) throw new Error("Apple did not return an identity token");
  const name = [cred.fullName?.givenName, cred.fullName?.familyName].filter(Boolean).join(" ") || null;
  const data = await api("/auth/apple", {
    method: "POST",
    body: JSON.stringify({ identity_token: cred.identityToken, full_name: name, email: cred.email || null, role_mode: roleMode || "rezourcer" }),
  });
  return authStore.saveSession(data);
}

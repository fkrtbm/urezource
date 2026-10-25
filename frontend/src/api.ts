import { Platform } from "react-native";
import * as SecureStore from "expo-secure-store";
import AsyncStorage from "@react-native-async-storage/async-storage";
import { themeStore } from "./theme";

const KEY = "urezource_token";
const USER_KEY = "urezource_user";
const ONBOARD_KEY = "urezource_onboarded";

async function get(key: string): Promise<string | null> {
  if (Platform.OS === "web") return AsyncStorage.getItem(key);
  return SecureStore.getItemAsync(key);
}
async function set(key: string, val: string): Promise<void> {
  if (Platform.OS === "web") await AsyncStorage.setItem(key, val);
  else await SecureStore.setItemAsync(key, val);
}
async function del(key: string): Promise<void> {
  if (Platform.OS === "web") await AsyncStorage.removeItem(key);
  else await SecureStore.deleteItemAsync(key);
}

let unauthorizedHandler: (() => void) | null = null;

export const authStore = {
  getToken: () => get(KEY),
  saveToken: (t: string) => set(KEY, t),
  clearToken: () => del(KEY),
  getUser: async () => {
    const v = await get(USER_KEY);
    return v ? JSON.parse(v) : null;
  },
  saveUser: (u: any) => { if (u?.theme) themeStore.setPref(u.theme); return set(USER_KEY, JSON.stringify(u)); },
  clearUser: () => del(USER_KEY),
  setOnboarded: () => set(ONBOARD_KEY, "1"),
  isOnboarded: async () => (await get(ONBOARD_KEY)) === "1",
  /** Persist a login/signup/social response and return the user. */
  saveSession: async (data: { access_token: string; user: any }) => {
    await set(KEY, data.access_token);
    await set(USER_KEY, JSON.stringify(data.user));
    return data.user;
  },
  signOut: async () => { await del(KEY); await del(USER_KEY); },
  /** Root layout registers a handler that routes to login when a request returns 401. */
  onUnauthorized: (fn: (() => void) | null) => { unauthorizedHandler = fn; },
};

const BASE = process.env.EXPO_PUBLIC_BACKEND_URL || "";

export class ApiError extends Error {
  status: number;
  constructor(message: string, status: number) { super(message); this.status = status; }
}

function detailToMessage(data: any, status: number): string {
  const d = data?.detail;
  if (typeof d === "string") return d;
  if (Array.isArray(d) && d.length) {
    const first = d[0];
    const field = Array.isArray(first?.loc) ? first.loc[first.loc.length - 1] : "";
    return field ? `${field}: ${first.msg}` : first.msg || "Invalid input";
  }
  if (d?.message) return d.message;
  if (status === 0) return "You appear to be offline. Check your connection and try again.";
  if (status >= 500) return "Something went wrong on our side. Please try again.";
  return `Request failed (${status})`;
}

export async function api(path: string, opts: RequestInit = {}) {
  const token = await authStore.getToken();
  const headers = new Headers(opts.headers);
  if (!(opts.body instanceof FormData)) headers.set("Content-Type", "application/json");
  if (token) headers.set("Authorization", `Bearer ${token}`);

  let res: Response;
  try {
    res = await fetch(`${BASE}/api${path}`, { ...opts, headers });
  } catch {
    throw new ApiError(detailToMessage(null, 0), 0);
  }
  const text = await res.text();
  let data: any = null;
  if (text) { try { data = JSON.parse(text); } catch { data = res.ok ? text : null; } }
  if (res.status === 401 && token) {
    await authStore.signOut();
    unauthorizedHandler?.();
  }
  if (!res.ok) throw new ApiError(detailToMessage(data, res.status), res.status);
  return data;
}

import { Platform } from "react-native";
import * as SecureStore from "expo-secure-store";
import AsyncStorage from "@react-native-async-storage/async-storage";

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

export const authStore = {
  getToken: () => get(KEY),
  saveToken: (t: string) => set(KEY, t),
  clearToken: () => del(KEY),
  getUser: async () => {
    const v = await get(USER_KEY);
    return v ? JSON.parse(v) : null;
  },
  saveUser: (u: any) => set(USER_KEY, JSON.stringify(u)),
  clearUser: () => del(USER_KEY),
  setOnboarded: () => set(ONBOARD_KEY, "1"),
  isOnboarded: async () => (await get(ONBOARD_KEY)) === "1",
};

const BASE = process.env.EXPO_PUBLIC_BACKEND_URL || "";

export async function api(path: string, opts: RequestInit = {}) {
  const token = await authStore.getToken();
  const headers = new Headers(opts.headers);
  if (!(opts.body instanceof FormData)) headers.set("Content-Type", "application/json");
  if (token) headers.set("Authorization", `Bearer ${token}`);
  const res = await fetch(`${BASE}/api${path}`, { ...opts, headers });
  const text = await res.text();
  const data = text ? JSON.parse(text) : null;
  if (!res.ok) throw new Error(data?.detail || `Request failed: ${res.status}`);
  return data;
}

import { Platform } from "react-native";
import * as ImagePicker from "expo-image-picker";
import { authStore } from "./api";

const BASE = process.env.EXPO_PUBLIC_BACKEND_URL || "";

export async function pickAndUploadImage(): Promise<{ id: string; url: string } | null> {
  const perm = await ImagePicker.requestMediaLibraryPermissionsAsync();
  if (!perm.granted) throw new Error("Photo library permission denied. Enable it in settings.");
  const result = await ImagePicker.launchImageLibraryAsync({
    mediaTypes: ["images"],
    allowsEditing: true,
    quality: 0.7,
  });
  if (result.canceled || !result.assets?.[0]) return null;
  const asset = result.assets[0];
  return uploadUri(asset.uri, asset.fileName || `photo-${Date.now()}.jpg`, asset.mimeType || "image/jpeg");
}

export async function uploadUri(uri: string, name: string, type: string, purpose: "public" | "dispute" | "chat" = "public"): Promise<{ id: string; url: string }> {
  const token = await authStore.getToken();
  const form = new FormData();
  if (Platform.OS === "web") {
    const blob = await (await fetch(uri)).blob();
    form.append("file", blob, name);
  } else {
    form.append("file", { uri, name, type } as any);
  }
  const res = await fetch(`${BASE}/api/uploads?purpose=${purpose}`, {
    method: "POST",
    body: form,
    headers: { Authorization: token ? `Bearer ${token}` : "" },
  });
  const text = await res.text();
  const data = text ? JSON.parse(text) : null;
  if (!res.ok) throw new Error(data?.detail || "Upload failed");
  return { id: data.id, url: `${BASE}${data.url}` };
}

export function fileUrl(idOrUrl: string): string {
  if (!idOrUrl) return "";
  if (idOrUrl.startsWith("http")) return idOrUrl;
  if (idOrUrl.startsWith("/api/")) return `${BASE}${idOrUrl}`;
  return `${BASE}/api/files/${idOrUrl}`;
}

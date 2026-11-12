import React, { createContext, useCallback, useContext, useEffect, useRef, useState } from "react";
import { Text, Pressable, Platform, View } from "react-native";
import Animated, { FadeInUp, FadeOutUp } from "react-native-reanimated";
import { useSafeAreaInsets } from "react-native-safe-area-context";
import Ionicons from "@react-native-vector-icons/ionicons";
import NetInfo from "@react-native-community/netinfo";
import { theme, themed } from "./theme";

type Kind = "success" | "error" | "info";
type ToastMsg = { id: number; text: string; kind: Kind };

let emit: ((text: string, kind: Kind) => void) | null = null;

/** Imperative API — safe to call from anywhere (screens, async handlers). */
export const toast = {
  show: (text: string, kind: Kind = "info") => emit?.(text, kind),
  success: (text: string) => emit?.(text, "success"),
  error: (text: string) => emit?.(text, "error"),
};

const Ctx = createContext<{ offline: boolean }>({ offline: false });
export const useNetwork = () => useContext(Ctx);

export function ToastProvider({ children }: { children: React.ReactNode }) {
  const insets = useSafeAreaInsets();
  const [items, setItems] = useState<ToastMsg[]>([]);
  const [offline, setOffline] = useState(false);
  const seq = useRef(0);

  const push = useCallback((text: string, kind: Kind) => {
    const id = ++seq.current;
    setItems((p) => [...p.slice(-2), { id, text, kind }]);
    setTimeout(() => setItems((p) => p.filter((t) => t.id !== id)), kind === "error" ? 4500 : 3000);
  }, []);

  useEffect(() => { emit = push; return () => { emit = null; }; }, [push]);

  useEffect(() => {
    const sub = NetInfo.addEventListener((s) => {
      const off = s.isConnected === false || (Platform.OS !== "web" && s.isInternetReachable === false);
      setOffline(off);
    });
    return () => sub();
  }, []);

  const top = Math.max(insets.top, 12) + 16; // clear the Dynamic Island / status bar and the back arrow row
  return (
    <Ctx.Provider value={{ offline }}>
      {children}
      {offline && (
        <Animated.View entering={FadeInUp} exiting={FadeOutUp} style={[styles.offline, { top }]} pointerEvents="none" testID="offline-banner">
          <Ionicons name="cloud-offline" size={14} color={theme.colors.onBrandSecondary} />
          <Text style={styles.offlineText}>You&apos;re offline — changes will fail until you reconnect</Text>
        </Animated.View>
      )}
      {items.map((t, i) => (
        <Animated.View key={t.id} entering={FadeInUp} exiting={FadeOutUp} style={[styles.toast, { top: top + (offline ? 44 : 0) + i * 56 }]} testID={`toast-${t.kind}`}>
          <Pressable onPress={() => setItems((p) => p.filter((x) => x.id !== t.id))} style={styles.toastInner} accessibilityLabel="Dismiss">
            <Ionicons name={t.kind === "success" ? "checkmark-circle" : t.kind === "error" ? "alert-circle" : "information-circle"} size={18}
              color={t.kind === "success" ? theme.colors.success : t.kind === "error" ? theme.colors.error : theme.colors.brandPrimary} />
            <Text style={styles.toastText} numberOfLines={3}>{t.text}</Text>
            <View style={styles.close}><Ionicons name="close" size={16} color={theme.colors.onSurfaceSecondary} /></View>
          </Pressable>
        </Animated.View>
      ))}
    </Ctx.Provider>
  );
}

const styles = themed(() => ({
  offline: { position: "absolute", left: 16, right: 16, height: 36, borderRadius: theme.radius.pill, backgroundColor: theme.colors.brandSecondary, flexDirection: "row", alignItems: "center", justifyContent: "center", gap: 6, zIndex: 1000 },
  offlineText: { fontSize: 12, fontWeight: "700", color: theme.colors.onBrandSecondary },
  toast: { position: "absolute", left: 24, right: 24, zIndex: 1001 },
  close: { width: 28, height: 28, borderRadius: 14, alignItems: "center", justifyContent: "center", backgroundColor: theme.colors.surfaceSecondary },
  toastInner: { flexDirection: "row", alignItems: "center", gap: 10, paddingHorizontal: 14, paddingVertical: 12, borderRadius: theme.radius.md, backgroundColor: theme.colors.surfaceTertiary, borderWidth: 1, borderColor: theme.colors.borderStrong },
  toastText: { flex: 1, fontSize: 13, fontWeight: "600", color: theme.colors.onSurface },
}));

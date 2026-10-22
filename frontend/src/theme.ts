// uRezource themes — true-black dark + warm off-white light, moss-green accents.
// `theme.colors` is mutated in place when the mode changes; the root layout re-keys the app so every
// screen re-renders, and `themed()` style sheets recompute lazily for the active palette.
import { Appearance, StyleSheet } from "react-native";
import AsyncStorage from "@react-native-async-storage/async-storage";

const dark = {
  surface: "#000000",
  onSurface: "#F5F3EE",
  surfaceSecondary: "#141414",
  onSurfaceSecondary: "#C9C7C1",
  surfaceTertiary: "#1E1E1E",
  onSurfaceTertiary: "#8A8985",
  surfaceInverse: "#F5F3EE",
  onSurfaceInverse: "#0A0A0A",
  brand: "#7BAF77",
  brandPrimary: "#7BAF77",
  onBrandPrimary: "#0A0A0A",
  brandSecondary: "#F1C576",
  onBrandSecondary: "#0A0A0A",
  brandTertiary: "#1E2D1D",
  onBrandTertiary: "#B2D1B0",
  success: "#5EBE72",
  warning: "#E8B255",
  warningSoft: "rgba(232,178,85,0.14)",
  error: "#E56666",
  errorSoft: "rgba(229,102,102,0.18)",
  border: "#1E1E1E",
  borderStrong: "#2C2C2C",
  divider: "#1E1E1E",
  muted: "#6E6E6B",
  glassLight: "rgba(20,20,20,0.72)",
  glassBorder: "rgba(255,255,255,0.08)",
  overlay: "rgba(0,0,0,0.5)",
};

const light: typeof dark = {
  surface: "#F7F6F2",
  onSurface: "#141414",
  surfaceSecondary: "#FFFFFF",
  onSurfaceSecondary: "#3A3A37",
  surfaceTertiary: "#ECEAE4",
  onSurfaceTertiary: "#6B6A66",
  surfaceInverse: "#141414",
  onSurfaceInverse: "#F5F3EE",
  brand: "#4E7F4A",
  brandPrimary: "#4E7F4A",
  onBrandPrimary: "#FFFFFF",
  brandSecondary: "#D9A23F",
  onBrandSecondary: "#1A1A1A",
  brandTertiary: "#E1ECDF",
  onBrandTertiary: "#2F5A2C",
  success: "#2F9E4A",
  warning: "#B7791F",
  warningSoft: "rgba(183,121,31,0.12)",
  error: "#C93C3C",
  errorSoft: "rgba(201,60,60,0.12)",
  border: "#E4E2DC",
  borderStrong: "#D2D0C9",
  divider: "#E4E2DC",
  muted: "#8A8984",
  glassLight: "rgba(255,255,255,0.78)",
  glassBorder: "rgba(0,0,0,0.08)",
  overlay: "rgba(0,0,0,0.35)",
};

export type ThemePref = "light" | "dark" | "system";
export type Mode = "light" | "dark";

export const theme = {
  mode: "dark" as Mode,
  colors: { ...dark },
  spacing: { xs: 4, sm: 8, md: 12, lg: 16, xl: 24, xxl: 32, xxxl: 48 },
  radius: { sm: 8, md: 14, lg: 22, xl: 28, pill: 999 },
  font: { sm: 12, base: 14, lg: 16, xl: 20, xxl: 24, xxxl: 32 },
};
export type Theme = typeof theme;

let pref: ThemePref = "system";
let version = 0;
const listeners = new Set<(v: number) => void>();

function resolve(p: ThemePref): Mode {
  if (p === "system") return Appearance.getColorScheme() === "light" ? "light" : "dark";
  return p;
}

function apply() {
  const mode = resolve(pref);
  if (mode === theme.mode && version > 0) return;
  theme.mode = mode;
  Object.assign(theme.colors, mode === "light" ? light : dark);
  version += 1;
  listeners.forEach((l) => l(version));
}

export const themeStore = {
  getPref: () => pref,
  getVersion: () => version,
  subscribe(l: (v: number) => void) { listeners.add(l); return () => { listeners.delete(l); }; },
  /** Load the locally cached preference before first paint (no wrong-colour flash). */
  async init() {
    try {
      const saved = (await AsyncStorage.getItem("themePref")) as ThemePref | null;
      if (saved === "light" || saved === "dark" || saved === "system") pref = saved;
    } catch {}
    apply();
    Appearance.addChangeListener(() => { if (pref === "system") apply(); });
  },
  async setPref(p?: string | null) {
    if (p !== "light" && p !== "dark" && p !== "system") return;
    pref = p;
    AsyncStorage.setItem("themePref", p).catch(() => {});
    apply();
  },
};

/** Lazily (re)computed StyleSheet bound to the active palette. Use exactly like a StyleSheet object. */
export function themed<T extends StyleSheet.NamedStyles<T>>(factory: () => T): T {
  let cacheV = -1;
  let cache: T;
  const get = () => {
    if (cacheV !== version) { cache = StyleSheet.create(factory()); cacheV = version; }
    return cache;
  };
  return new Proxy({} as T, {
    get: (_t, key) => (get() as any)[key],
    ownKeys: () => Reflect.ownKeys(get() as any),
    getOwnPropertyDescriptor: (_t, key) => ({ ...Object.getOwnPropertyDescriptor(get() as any, key), configurable: true }),
  });
}

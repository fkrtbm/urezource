// uRezource dark theme — true-black, iOS-modern, moss-green accents.
export const theme = {
  colors: {
    // Backgrounds — true black for OLED punch
    surface: "#000000",
    onSurface: "#F5F3EE",
    surfaceSecondary: "#141414",
    onSurfaceSecondary: "#C9C7C1",
    surfaceTertiary: "#1E1E1E",
    onSurfaceTertiary: "#8A8985",
    surfaceInverse: "#F5F3EE",
    onSurfaceInverse: "#0A0A0A",

    // Brand — moss green
    brand: "#7BAF77",
    brandPrimary: "#7BAF77",
    onBrandPrimary: "#0A0A0A",
    brandSecondary: "#F1C576",
    onBrandSecondary: "#0A0A0A",
    brandTertiary: "#1E2D1D",
    onBrandTertiary: "#B2D1B0",

    // Semantic
    success: "#5EBE72",
    warning: "#E8B255",
    error: "#E56666",

    // Divider + borders — subtle
    border: "#1E1E1E",
    borderStrong: "#2C2C2C",
    divider: "#1E1E1E",

    // Text muted
    muted: "#6E6E6B",

    // Glass tints for blur surfaces
    glassLight: "rgba(20,20,20,0.72)",
    glassBorder: "rgba(255,255,255,0.08)",
  },
  spacing: { xs: 4, sm: 8, md: 12, lg: 16, xl: 24, xxl: 32, xxxl: 48 },
  radius: { sm: 8, md: 14, lg: 22, xl: 28, pill: 999 },
  font: { sm: 12, base: 14, lg: 16, xl: 20, xxl: 24, xxxl: 32 },
};

export type Theme = typeof theme;

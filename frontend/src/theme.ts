export const theme = {
  colors: {
    surface: "#FDFBF7",
    onSurface: "#1C1D1A",
    surfaceSecondary: "#F3EFEA",
    onSurfaceSecondary: "#383A35",
    surfaceTertiary: "#E7E1D8",
    onSurfaceTertiary: "#5C5E57",
    surfaceInverse: "#2B2D29",
    onSurfaceInverse: "#FDFBF7",
    brand: "#577A55",
    brandPrimary: "#577A55",
    onBrandPrimary: "#FFFFFF",
    brandSecondary: "#EAB459",
    onBrandSecondary: "#1C1D1A",
    brandTertiary: "#DEE8DD",
    onBrandTertiary: "#324B30",
    success: "#448A54",
    warning: "#D99C3B",
    error: "#D14949",
    border: "#E7E1D8",
    borderStrong: "#C2BDB5",
    divider: "#E7E1D8",
    muted: "#8A8B85",
  },
  spacing: { xs: 4, sm: 8, md: 12, lg: 16, xl: 24, xxl: 32, xxxl: 48 },
  radius: { sm: 6, md: 12, lg: 20, pill: 999 },
  font: {
    sm: 12, base: 14, lg: 16, xl: 20, xxl: 24, xxxl: 32,
  },
};

export type Theme = typeof theme;

import React from "react";
import { View, Pressable, Text, ViewStyle, StyleProp, ActivityIndicator, Platform, Image } from "react-native";
import { BlurView } from "expo-blur";
import { theme, themed } from "./theme";

export function Button({
  title, onPress, variant = "primary", disabled, loading, style, testID,
}: {
  title: string; onPress: () => void;
  variant?: "primary" | "secondary" | "ghost" | "outline";
  disabled?: boolean; loading?: boolean;
  style?: StyleProp<ViewStyle>; testID?: string;
}) {
  const bg = variant === "primary" ? theme.colors.brandPrimary
    : variant === "secondary" ? theme.colors.brandSecondary
    : variant === "outline" ? "transparent"
    : "transparent";
  const fg = variant === "primary" ? theme.colors.onBrandPrimary
    : variant === "secondary" ? theme.colors.onBrandSecondary
    : theme.colors.onSurface;
  const border = variant === "outline" ? theme.colors.borderStrong : "transparent";
  return (
    <Pressable
      testID={testID}
      onPress={onPress}
      disabled={disabled || loading}
      style={({ pressed }) => [
        styles.btn,
        { backgroundColor: bg, borderColor: border, borderWidth: variant === "outline" ? 1 : 0, opacity: disabled ? 0.4 : pressed ? 0.85 : 1 },
        style,
      ]}
    >
      {loading ? <ActivityIndicator color={fg} /> : <Text style={[styles.btnText, { color: fg }]}>{title}</Text>}
    </Pressable>
  );
}

export function Card({ children, style, testID }: { children: React.ReactNode; style?: StyleProp<ViewStyle>; testID?: string }) {
  return <View style={[styles.card, style]} testID={testID}>{children}</View>;
}

export function Chip({
  label, active, onPress, testID,
}: { label: string; active?: boolean; onPress?: () => void; testID?: string }) {
  return (
    <Pressable
      testID={testID}
      onPress={onPress}
      style={[styles.chip, active && { backgroundColor: theme.colors.brandPrimary, borderColor: theme.colors.brandPrimary }]}
    >
      <Text style={[styles.chipText, active && { color: theme.colors.onBrandPrimary }]}>{label}</Text>
    </Pressable>
  );
}

export function Wordmark({ size = 28, color = theme.colors.onSurface }: { size?: number; color?: string }) {
  return (
    <Text style={{ fontSize: size, fontWeight: "800", color, letterSpacing: -0.5 }}>
      <Text style={{ color: theme.colors.brandPrimary }}>uR</Text>ezource
    </Text>
  );
}

const LOGO = require("../assets/images/icon.png");
export function BrandLogo({ size = 56 }: { size?: number }) {
  return <Image source={LOGO} style={{ width: size, height: size, borderRadius: size * 0.24 }} accessibilityLabel="uRezource logo" testID="brand-logo" />;
}

export function GlassBar({ children, style }: { children: React.ReactNode; style?: StyleProp<ViewStyle> }) {
  return (
    <BlurView intensity={70} tint={theme.mode} style={[styles.glassBar, style]}>
      {children}
    </BlurView>
  );
}

const styles = themed(() => ({
  btn: {
    height: 54,
    borderRadius: theme.radius.pill,
    alignItems: "center",
    justifyContent: "center",
    paddingHorizontal: theme.spacing.xl,
    flexShrink: 0,
  },
  btnText: { fontSize: 16, fontWeight: "700", letterSpacing: -0.2 },
  card: {
    backgroundColor: theme.colors.surfaceSecondary,
    borderRadius: theme.radius.lg,
    borderWidth: 1,
    borderColor: theme.colors.border,
    padding: theme.spacing.lg,
  },
  chip: {
    height: 36,
    paddingHorizontal: theme.spacing.lg,
    borderRadius: theme.radius.pill,
    backgroundColor: theme.colors.surfaceSecondary,
    borderWidth: 1,
    borderColor: theme.colors.border,
    alignItems: "center",
    justifyContent: "center",
    flexShrink: 0,
  },
  chipText: { fontSize: 13, fontWeight: "600", color: theme.colors.onSurface },
  glassBar: {
    borderRadius: theme.radius.pill,
    borderWidth: 1,
    borderColor: theme.colors.glassBorder,
    overflow: "hidden",
    backgroundColor: Platform.OS === "web" ? theme.colors.glassLight : theme.mode === "dark" ? "rgba(20,20,20,0.55)" : "rgba(255,255,255,0.6)",
  },
}));

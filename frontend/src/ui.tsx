import React from "react";
import { View, StyleSheet, Pressable, Text, ViewStyle, StyleProp, ActivityIndicator } from "react-native";
import { theme } from "./theme";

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
        { backgroundColor: bg, borderColor: border, borderWidth: variant === "outline" ? 1.5 : 0, opacity: disabled ? 0.5 : pressed ? 0.85 : 1 },
        style,
      ]}
    >
      {loading ? <ActivityIndicator color={fg} /> : <Text style={[styles.btnText, { color: fg }]}>{title}</Text>}
    </Pressable>
  );
}

export function Card({ children, style }: { children: React.ReactNode; style?: StyleProp<ViewStyle> }) {
  return <View style={[styles.card, style]}>{children}</View>;
}

export function Chip({
  label, active, onPress, testID,
}: { label: string; active?: boolean; onPress?: () => void; testID?: string }) {
  return (
    <Pressable
      testID={testID}
      onPress={onPress}
      style={[styles.chip, active && { backgroundColor: theme.colors.onSurface, borderColor: theme.colors.onSurface }]}
    >
      <Text style={[styles.chipText, active && { color: theme.colors.surface }]}>{label}</Text>
    </Pressable>
  );
}

export function Wordmark({ size = 28, color = theme.colors.onSurface }: { size?: number; color?: string }) {
  return (
    <Text style={{ fontSize: size, fontWeight: "800", color, letterSpacing: -0.5 }}>
      u<Text style={{ color: theme.colors.brandPrimary }}>Re</Text>zource
    </Text>
  );
}

const styles = StyleSheet.create({
  btn: {
    height: 52,
    borderRadius: theme.radius.pill,
    alignItems: "center",
    justifyContent: "center",
    paddingHorizontal: theme.spacing.xl,
    flexShrink: 0,
  },
  btnText: { fontSize: 16, fontWeight: "700" },
  card: {
    backgroundColor: theme.colors.surface,
    borderRadius: theme.radius.lg,
    borderWidth: 1,
    borderColor: theme.colors.border,
    padding: theme.spacing.lg,
  },
  chip: {
    height: 36,
    paddingHorizontal: theme.spacing.lg,
    borderRadius: theme.radius.pill,
    backgroundColor: theme.colors.surface,
    borderWidth: 1,
    borderColor: theme.colors.border,
    alignItems: "center",
    justifyContent: "center",
    flexShrink: 0,
  },
  chipText: { fontSize: 13, fontWeight: "600", color: theme.colors.onSurface },
});

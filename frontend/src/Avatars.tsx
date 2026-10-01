import React from "react";
import { View, Text, StyleSheet } from "react-native";
import { Image } from "expo-image";
import { theme } from "./theme";
import { fileUrl } from "./uploads";

export type Person = { id: string; display_name: string; avatar_url?: string | null };

export function Avatar({ person, size = 32 }: { person: Person; size?: number }) {
  const r = size / 2;
  if (person.avatar_url) {
    return <Image source={{ uri: fileUrl(person.avatar_url) }} style={{ width: size, height: size, borderRadius: r }} contentFit="cover" />;
  }
  return (
    <View style={[styles.fallback, { width: size, height: size, borderRadius: r }]}>
      <Text style={[styles.initial, { fontSize: size * 0.42 }]}>{(person.display_name || "?").charAt(0).toUpperCase()}</Text>
    </View>
  );
}

/** Overlapping avatar stack: primary author first, then co-authors. */
export function AvatarStack({ people, size = 28, max = 4 }: { people: Person[]; size?: number; max?: number }) {
  const shown = people.slice(0, max);
  const extra = people.length - shown.length;
  return (
    <View style={{ flexDirection: "row", alignItems: "center" }}>
      {shown.map((p, i) => (
        <View key={p.id} style={[styles.ring, { marginLeft: i === 0 ? 0 : -size * 0.3, borderRadius: size / 2 + 2 }]}>
          <Avatar person={p} size={size} />
        </View>
      ))}
      {extra > 0 ? <Text style={styles.extra}>+{extra}</Text> : null}
    </View>
  );
}

const styles = StyleSheet.create({
  fallback: { backgroundColor: theme.colors.brandTertiary, alignItems: "center", justifyContent: "center" },
  initial: { color: theme.colors.onBrandTertiary, fontWeight: "800" },
  ring: { borderWidth: 2, borderColor: theme.colors.surfaceSecondary },
  extra: { marginLeft: 6, fontSize: 12, fontWeight: "700", color: theme.colors.onSurfaceSecondary },
});

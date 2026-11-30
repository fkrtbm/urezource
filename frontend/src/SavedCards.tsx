import { useCallback, useState } from "react";
import { View, Text, Pressable } from "react-native";
import { useFocusEffect } from "expo-router";
import Ionicons from "@react-native-vector-icons/ionicons";

import { theme, themed } from "./theme";
import { Card } from "./ui";
import { api } from "./api";
import { toast } from "./toast";
import { confirmAction } from "./safety";

/** Profile card: cards the student chose to save at checkout, each removable. Hidden when there are none. */
export function SavedCards() {
  const [cards, setCards] = useState<any[]>([]);
  useFocusEffect(useCallback(() => { api("/payments/cards").then(setCards).catch(() => {}); }, []));

  const remove = (c: any) => confirmAction("Remove card", `Remove the card ending in ${c.last4}?`, "Remove", async () => {
    try {
      await api(`/payments/cards/${c.id}`, { method: "DELETE" });
      setCards((p) => p.filter((x) => x.id !== c.id));
      toast.success("Card removed");
    } catch (e: any) { toast.error(e.message); }
  });

  if (!cards.length) return null;
  return (
    <Card testID="saved-cards">
      <Text style={styles.title}>Saved cards</Text>
      {cards.map((c) => (
        <View key={c.id} style={styles.row} testID={`saved-card-${c.last4}`}>
          <Ionicons name="card" size={20} color={theme.colors.onSurfaceSecondary} />
          <Text style={styles.text}>{String(c.brand).toUpperCase()} •••• {c.last4} · {String(c.exp_month).padStart(2, "0")}/{String(c.exp_year).slice(-2)}</Text>
          <Pressable onPress={() => remove(c)} hitSlop={8} style={styles.remove} testID={`remove-card-${c.last4}`}>
            <Text style={styles.removeText}>Remove</Text>
          </Pressable>
        </View>
      ))}
    </Card>
  );
}

const styles = themed(() => ({
  title: { fontSize: 17, fontWeight: "700", color: theme.colors.onSurface },
  row: { flexDirection: "row", alignItems: "center", gap: theme.spacing.sm, minHeight: 48 },
  text: { flex: 1, color: theme.colors.onSurface, fontSize: 14 },
  remove: { minHeight: 44, minWidth: 64, alignItems: "center", justifyContent: "center" },
  removeText: { color: theme.colors.error, fontWeight: "700" },
}));

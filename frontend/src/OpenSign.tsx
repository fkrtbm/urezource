import { View, Text, StyleSheet, Platform } from "react-native";

// A shop-window LED sign: always a dark board with a glowing colour, the same in light and dark themes.
const BOARD = "#14161A";
const GLOW = { open: "#3DFFA2", closed: "#FF5A6E" };

/** Small "OPEN" / "CLOSED" LED sign. Renders nothing when the seller hasn't switched the sign on. */
export function OpenSign({ status, testID, center }: { status?: string | null; testID?: string; center?: boolean }) {
  if (status !== "open" && status !== "closed") return null;
  const c = GLOW[status];
  const glow = { textShadowColor: c, textShadowRadius: 6, textShadowOffset: { width: 0, height: 0 } };
  return (
    <View style={[styles.board, { borderColor: c, shadowColor: c }, center && { alignSelf: "center" }]} testID={testID}
      accessibilityLabel={status === "open" ? "Open: taking orders" : "Closed: not taking orders right now"}>
      <View style={[styles.dot, { backgroundColor: c, shadowColor: c }]} />
      <Text style={[styles.text, { color: c }, glow]}>{status === "open" ? "OPEN" : "CLOSED"}</Text>
    </View>
  );
}

const styles = StyleSheet.create({
  board: {
    flexDirection: "row", alignItems: "center", alignSelf: "flex-start", gap: 5,
    paddingHorizontal: 8, paddingVertical: 3, borderRadius: 6, borderWidth: 1.5, backgroundColor: BOARD,
    shadowOpacity: 0.55, shadowRadius: 5, shadowOffset: { width: 0, height: 0 }, elevation: 2,
  },
  dot: { width: 5, height: 5, borderRadius: 3, shadowOpacity: 1, shadowRadius: 3, shadowOffset: { width: 0, height: 0 } },
  text: { fontSize: 11, fontWeight: "800", letterSpacing: 2, fontFamily: Platform.select({ ios: "Menlo", default: "monospace" }) },
});

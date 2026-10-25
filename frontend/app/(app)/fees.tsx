import { View, Text, ScrollView, Pressable } from "react-native";
import { SafeAreaView } from "react-native-safe-area-context";
import { useRouter } from "expo-router";
import Ionicons from "@react-native-vector-icons/ionicons";
import { theme, themed } from "@/src/theme";

const ROWS = [
  ["Bookings up to $50", "15%"], ["$50.01 – $200", "12%"], ["Over $200", "10%"],
];

export default function Fees() {
  const router = useRouter();
  return (
    <SafeAreaView style={styles.safe} edges={["top"]} testID="fees-screen">
      <View style={styles.header}>
        <Pressable onPress={() => router.back()} hitSlop={10} testID="fees-back"><Ionicons name="chevron-back" size={24} color={theme.colors.onSurface} /></Pressable>
        <Text style={styles.title}>How fees work</Text>
        <View style={{ width: 24 }} />
      </View>
      <ScrollView contentContainerStyle={{ padding: theme.spacing.lg, gap: theme.spacing.lg }}>
        <Text style={styles.p}>Students pay exactly your listed price. uRezource takes a small cut from your payout, based on the booking price:</Text>
        <View style={styles.card}>
          {ROWS.map(([k, v]) => <View key={k} style={styles.row}><Text style={styles.k}>{k}</Text><Text style={styles.v}>{v}</Text></View>)}
        </View>
        <Text style={styles.h}>Processing</Text>
        <Text style={styles.p}>Card and wallet processing (about 2.9% + 30¢) is split 50/50 between you and uRezource.</Text>
        <Text style={styles.h}>Tips</Text>
        <Text style={styles.p}>No cut on tips. Only your half of the processing on the tip is deducted.</Text>
        <Text style={styles.h}>Getting paid</Text>
        <Text style={styles.p}>Money is held by uRezource Payment Protection until the booking is complete, then sent to your bank (about 2–3 business days, free). Or cash out instantly to a Canadian debit card for 1.5% (min $0.60).</Text>
        <Text style={styles.h}>Example</Text>
        <Text style={styles.p}>A $40 booking: 15% fee ($6.00) and your processing share ($0.73). You earn about $33.27.</Text>
      </ScrollView>
    </SafeAreaView>
  );
}

const styles = themed(() => ({
  safe: { flex: 1, backgroundColor: theme.colors.surface },
  header: { flexDirection: "row", alignItems: "center", justifyContent: "space-between", padding: theme.spacing.lg, borderBottomWidth: 1, borderBottomColor: theme.colors.border },
  title: { fontSize: 18, fontWeight: "800", color: theme.colors.onSurface },
  p: { color: theme.colors.onSurfaceSecondary, fontSize: 14, lineHeight: 21 },
  h: { color: theme.colors.onSurface, fontSize: 16, fontWeight: "800" },
  card: { borderRadius: theme.radius.lg, backgroundColor: theme.colors.surfaceSecondary, padding: theme.spacing.md },
  row: { flexDirection: "row", justifyContent: "space-between", paddingVertical: 10 },
  k: { color: theme.colors.onSurface, fontWeight: "600" },
  v: { color: theme.colors.brandPrimary, fontWeight: "800" },
}));

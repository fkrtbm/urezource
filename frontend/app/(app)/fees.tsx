import { View, Text, ScrollView, Pressable } from "react-native";
import { SafeAreaView } from "react-native-safe-area-context";
import { useRouter } from "expo-router";
import Ionicons from "@react-native-vector-icons/ionicons";
import { theme, themed } from "@/src/theme";

const ROWS = [
  ["Study guides & notes", "20%"], ["Services & tutoring", "18%"], ["Rentals & items", "15%"], ["uRezource Pro sellers", "8%"],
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
        <Text style={styles.p}>uRezource&apos;s fee depends on what you sell. Like Airbnb, it&apos;s shared: the buyer pays a 3% service fee at checkout and the rest comes out of your payout.</Text>
        <View style={styles.card}>
          {ROWS.map(([k, v]) => <View key={k} style={styles.row}><Text style={styles.k}>{k}</Text><Text style={styles.v}>{v}</Text></View>)}
        </View>
        <Text style={styles.h}>Example</Text>
        <Text style={styles.p}>A $50 tutoring session (18%): the buyer pays $51.50 ($50 + $1.50 service fee). You pay 15% ($7.50) and earn $42.50. uRezource keeps $9.00 and covers card processing.</Text>
        <Text style={styles.h}>Rentals</Text>
        <Text style={styles.p}>Buyers pay a flat $1.50 Trust &amp; Protection fee on every rental. It funds campus dispute help and accidental damage protection, and never comes out of your payout.</Text>
        <Text style={styles.h}>uRezource Pro</Text>
        <Text style={styles.p}>For $7.99/month, your fee drops to 8% on everything (3% paid by the buyer, 5% by you). You also get the Pro Rezourcer badge and your listings show above regular ones.</Text>
        <Text style={styles.h}>Boosts</Text>
        <Text style={styles.p}>Put a listing at the top of your campus and category feeds for 7 days for $2.99.</Text>
        <Text style={styles.h}>Tips</Text>
        <Text style={styles.p}>100% of tips go to you. No fee.</Text>
        <Text style={styles.h}>Getting paid</Text>
        <Text style={styles.p}>Add your bank details once under Profile → Get paid. No Stripe account needed. Your paid listings go live once that&apos;s done. When a buyer pays, your share goes straight to your payout account and reaches your bank on Stripe&apos;s regular schedule. If a booking is refunded, your share is taken back.</Text>
        <Text style={styles.h}>Promos</Text>
        <Text style={styles.p}>Student discounts and promo codes come out of uRezource&apos;s cut, never yours.</Text>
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

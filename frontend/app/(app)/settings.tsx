import { View, Text, StyleSheet, ScrollView, Pressable } from "react-native";
import { SafeAreaView } from "react-native-safe-area-context";
import { useRouter } from "expo-router";
import { Ionicons } from "@expo/vector-icons";
import { theme } from "@/src/theme";
import { Card } from "@/src/ui";

const rows = [
  { icon: "notifications", label: "Notifications", desc: "Push & email settings" },
  { icon: "lock-closed", label: "Privacy", desc: "Data & privacy controls" },
  { icon: "moon", label: "Appearance", desc: "Light / Dark / System" },
  { icon: "help-buoy", label: "Support", desc: "Get help & feedback" },
  { icon: "document-text", label: "Terms & Policies", desc: "Terms, Privacy Policy" },
];

export default function Settings() {
  const router = useRouter();
  return (
    <SafeAreaView style={styles.safe} edges={["top"]} testID="settings-screen">
      <View style={styles.header}>
        <Pressable onPress={() => router.back()}><Ionicons name="chevron-back" size={24} color={theme.colors.onSurface} /></Pressable>
        <Text style={styles.title}>Settings</Text>
        <View style={{ width: 24 }} />
      </View>
      <ScrollView contentContainerStyle={{ padding: theme.spacing.lg, gap: theme.spacing.sm }}>
        {rows.map((r) => (
          <View key={r.label} style={styles.row}>
            <View style={styles.iconBox}><Ionicons name={r.icon as any} size={18} color={theme.colors.onSurface} /></View>
            <View style={{ flex: 1 }}>
              <Text style={styles.label}>{r.label}</Text>
              <Text style={styles.desc}>{r.desc}</Text>
            </View>
          </View>
        ))}
      </ScrollView>
    </SafeAreaView>
  );
}

const styles = StyleSheet.create({
  safe: { flex: 1, backgroundColor: theme.colors.surface },
  header: { flexDirection: "row", alignItems: "center", justifyContent: "space-between", padding: theme.spacing.lg, borderBottomWidth: 1, borderBottomColor: theme.colors.border },
  title: { fontSize: 18, fontWeight: "800" },
  row: { flexDirection: "row", alignItems: "center", padding: theme.spacing.lg, backgroundColor: theme.colors.surface, borderRadius: theme.radius.lg, borderWidth: 1, borderColor: theme.colors.border, gap: theme.spacing.md },
  iconBox: { width: 36, height: 36, borderRadius: 18, backgroundColor: theme.colors.surfaceSecondary, alignItems: "center", justifyContent: "center" },
  label: { fontSize: 15, fontWeight: "700", color: theme.colors.onSurface },
  desc: { fontSize: 12, color: theme.colors.onSurfaceSecondary, marginTop: 2 },
});

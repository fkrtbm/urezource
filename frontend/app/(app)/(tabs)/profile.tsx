import { View, Text, StyleSheet, Pressable, ScrollView, ActivityIndicator } from "react-native";
import { SafeAreaView } from "react-native-safe-area-context";
import { useFocusEffect, useRouter } from "expo-router";
import { useCallback, useState } from "react";
import { Ionicons } from "@expo/vector-icons";

import { theme } from "@/src/theme";
import { Chip, Card, Button } from "@/src/ui";
import { api, authStore } from "@/src/api";

export default function Profile() {
  const router = useRouter();
  const [user, setUser] = useState<any>(null);
  const [myListings, setMyListings] = useState<any[]>([]);
  const [loading, setLoading] = useState(true);

  useFocusEffect(useCallback(() => {
    (async () => {
      try {
        const u = await api("/auth/me");
        setUser(u);
        await authStore.saveUser(u);
        const listings = await api("/my/listings");
        setMyListings(listings);
      } finally { setLoading(false); }
    })();
  }, []));

  const changeRole = async (mode: string) => {
    const u = await api("/auth/me", { method: "PATCH", body: JSON.stringify({ role_mode: mode }) });
    setUser(u);
    await authStore.saveUser(u);
  };

  const logout = async () => {
    await authStore.clearToken();
    await authStore.clearUser();
    router.replace("/(auth)/login");
  };

  if (loading || !user) return <SafeAreaView style={styles.safe}><ActivityIndicator color={theme.colors.brandPrimary} style={{ marginTop: 100 }} /></SafeAreaView>;

  return (
    <SafeAreaView style={styles.safe} edges={["top"]} testID="profile-screen">
      <ScrollView contentContainerStyle={{ padding: theme.spacing.lg, gap: theme.spacing.lg, paddingBottom: theme.spacing.xxxl }}>
        <View style={styles.banner}>
          <View style={styles.avatarLg}><Text style={styles.avatarTextLg}>{user.display_name[0]?.toUpperCase()}</Text></View>
          <Text style={styles.name}>{user.display_name}</Text>
          <Text style={styles.email}>{user.email}</Text>
          {user.institution_name && (
            <View style={styles.instBadge}>
              <Ionicons name="school" size={12} color={theme.colors.onBrandTertiary} />
              <Text style={styles.instText}>{user.institution_name}</Text>
              {user.verified_school && <Ionicons name="checkmark-circle" size={14} color={theme.colors.brandPrimary} />}
            </View>
          )}
        </View>

        <Card>
          <Text style={styles.sectionTitle}>Role Mode</Text>
          <Text style={styles.sectionSub}>You can switch anytime.</Text>
          <View style={{ flexDirection: "row", gap: theme.spacing.sm, marginTop: theme.spacing.md, flexWrap: "wrap" }}>
            <Chip label="Rezourcing" active={user.role_mode === "rezourcing"} onPress={() => changeRole("rezourcing")} testID="mode-rezourcing" />
            <Chip label="Rezourcer" active={user.role_mode === "rezourcer"} onPress={() => changeRole("rezourcer")} testID="mode-rezourcer" />
            <Chip label="Rezourceful" active={user.role_mode === "rezourceful"} onPress={() => changeRole("rezourceful")} testID="mode-rezourceful" />
          </View>
        </Card>

        <Card>
          <View style={{ flexDirection: "row", justifyContent: "space-between", alignItems: "center" }}>
            <Text style={styles.sectionTitle}>My Listings ({myListings.length})</Text>
            <Pressable testID="add-listing-profile" onPress={() => router.push("/(app)/create-listing")}>
              <Ionicons name="add-circle" size={26} color={theme.colors.brandPrimary} />
            </Pressable>
          </View>
          {myListings.length === 0 ? <Text style={styles.sectionSub}>You haven't posted any listings yet.</Text> :
            myListings.slice(0, 5).map((l) => (
              <Pressable key={l.id} onPress={() => router.push(`/listing/${l.id}`)} style={styles.myListing}>
                <View style={{ flex: 1 }}>
                  <Text style={styles.mlTitle}>{l.title}</Text>
                  <Text style={styles.mlMeta}>{l.rating_count} reviews · {l.status}</Text>
                </View>
                <Ionicons name="chevron-forward" size={18} color={theme.colors.muted} />
              </Pressable>
            ))
          }
        </Card>

        {user.role === "admin" && (
          <Pressable testID="admin-btn" onPress={() => router.push("/(app)/admin")} style={styles.settingsRow}>
            <View style={[styles.settingsIcon, { backgroundColor: "#EDE0F5" }]}>
              <Ionicons name="shield-checkmark" size={18} color="#6B4A9E" />
            </View>
            <Text style={styles.settingsLabel}>Admin Dashboard</Text>
            <Ionicons name="chevron-forward" size={18} color={theme.colors.muted} />
          </Pressable>
        )}

        <Pressable testID="settings-btn" onPress={() => router.push("/(app)/settings")} style={styles.settingsRow}>
          <View style={styles.settingsIcon}><Ionicons name="settings" size={18} color={theme.colors.onSurface} /></View>
          <Text style={styles.settingsLabel}>Settings</Text>
          <Ionicons name="chevron-forward" size={18} color={theme.colors.muted} />
        </Pressable>

        <Button title="Log out" variant="outline" onPress={logout} testID="logout-btn" />
      </ScrollView>
    </SafeAreaView>
  );
}

const styles = StyleSheet.create({
  safe: { flex: 1, backgroundColor: theme.colors.surface },
  banner: { alignItems: "center", padding: theme.spacing.xl, backgroundColor: theme.colors.brandTertiary, borderRadius: theme.radius.lg, gap: 6 },
  avatarLg: { width: 88, height: 88, borderRadius: 44, backgroundColor: theme.colors.brandPrimary, alignItems: "center", justifyContent: "center", marginBottom: theme.spacing.sm },
  avatarTextLg: { color: "#fff", fontSize: 34, fontWeight: "800" },
  name: { fontSize: 22, fontWeight: "800", color: theme.colors.onSurface },
  email: { fontSize: 13, color: theme.colors.onSurfaceSecondary },
  instBadge: { flexDirection: "row", alignItems: "center", gap: 4, backgroundColor: theme.colors.surface, paddingHorizontal: 10, paddingVertical: 4, borderRadius: theme.radius.pill, marginTop: theme.spacing.sm },
  instText: { fontSize: 12, fontWeight: "600", color: theme.colors.onSurface },
  sectionTitle: { fontSize: 17, fontWeight: "700", color: theme.colors.onSurface },
  sectionSub: { fontSize: 13, color: theme.colors.onSurfaceSecondary, marginTop: 4 },
  myListing: { flexDirection: "row", alignItems: "center", paddingVertical: theme.spacing.md, borderTopWidth: 1, borderTopColor: theme.colors.border, gap: theme.spacing.sm },
  mlTitle: { fontSize: 14, fontWeight: "600", color: theme.colors.onSurface },
  mlMeta: { fontSize: 12, color: theme.colors.onSurfaceSecondary, marginTop: 2 },
  settingsRow: { flexDirection: "row", alignItems: "center", gap: theme.spacing.md, padding: theme.spacing.lg, backgroundColor: theme.colors.surface, borderRadius: theme.radius.lg, borderWidth: 1, borderColor: theme.colors.border },
  settingsIcon: { width: 36, height: 36, borderRadius: 18, backgroundColor: theme.colors.surfaceSecondary, alignItems: "center", justifyContent: "center" },
  settingsLabel: { flex: 1, fontSize: 15, fontWeight: "600", color: theme.colors.onSurface },
});

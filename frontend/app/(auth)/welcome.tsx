import { View, Text, StyleSheet, Pressable, ScrollView } from "react-native";
import { SafeAreaView } from "react-native-safe-area-context";
import { useRouter } from "expo-router";
import { useState } from "react";
import { Image } from "expo-image";
import * as Haptics from "expo-haptics";
import Ionicons, { type IoniconsIconName } from "@react-native-vector-icons/ionicons";

import { theme, themed } from "@/src/theme";
import { Button, Wordmark, BrandLogo } from "@/src/ui";
import { authStore } from "@/src/api";

type Role = "rezourcing" | "rezourcer" | "rezourceful";

const ROLES: { key: Role; title: string; sub: string; icon: IoniconsIconName }[] = [
  { key: "rezourcing", title: "Rezourcing", sub: "I'm providing / lending services", icon: "briefcase" },
  { key: "rezourcer", title: "Rezourcer", sub: "I'm looking for services & gear", icon: "search" },
  { key: "rezourceful", title: "Rezourceful", sub: "I do both — provide & seek", icon: "sync" },
];

export default function Welcome() {
  const router = useRouter();
  const [selected, setSelected] = useState<Role | null>(null);

  const pickRole = async (r: Role) => {
    await Haptics.impactAsync(Haptics.ImpactFeedbackStyle.Medium);
    setSelected(r);
  };

  const onContinue = async () => {
    if (!selected) return;
    await authStore.setOnboarded();
    router.push({ pathname: "/(auth)/signup", params: { role: selected } });
  };

  return (
    <SafeAreaView style={styles.safe} testID="welcome-screen">
      <ScrollView contentContainerStyle={styles.container} showsVerticalScrollIndicator={false}>
        <View style={styles.hero}>
          <Image
            source={{ uri: "https://images.unsplash.com/photo-1562774053-701939374585?crop=entropy&cs=srgb&fm=jpg&w=940&h=650" }}
            style={styles.heroImg}
            contentFit="cover"
          />
          <View style={styles.scrim} />
          <View style={styles.heroContent}>
            <View style={{ flexDirection: "row", alignItems: "center", gap: 12 }}>
              <BrandLogo size={52} />
              <Wordmark size={36} color="#FDFBF7" />
            </View>
            <Text style={styles.tagline}>The trusted student marketplace, built for Canadian campuses.</Text>
          </View>
        </View>

        <Text style={styles.heading}>How will you rezource?</Text>
        <Text style={styles.subheading}>Pick a mode to get started. You can switch anytime in settings.</Text>

        <View style={{ gap: theme.spacing.md, marginTop: theme.spacing.lg }}>
          {ROLES.map((r) => (
            <Pressable
              key={r.key}
              testID={`role-${r.key}`}
              onPress={() => pickRole(r.key)}
              style={[styles.roleCard, selected === r.key && styles.roleCardActive]}
            >
              <View style={[styles.roleIcon, selected === r.key && { backgroundColor: theme.colors.brandPrimary }]}>
                <Ionicons name={r.icon} size={24} color={selected === r.key ? "#fff" : theme.colors.brandPrimary} />
              </View>
              <View style={{ flex: 1 }}>
                <Text style={styles.roleTitle}>{r.title}</Text>
                <Text style={styles.roleSub}>{r.sub}</Text>
              </View>
              {selected === r.key && <Ionicons name="checkmark-circle" size={26} color={theme.colors.brandPrimary} />}
            </Pressable>
          ))}
        </View>

        <View style={{ marginTop: theme.spacing.xl }}>
          <Button title="Continue" onPress={onContinue} disabled={!selected} testID="welcome-continue-btn" />
          <Pressable
            testID="welcome-login-link"
            onPress={async () => { await authStore.setOnboarded(); router.push("/(auth)/login"); }}
            style={{ marginTop: theme.spacing.md, alignItems: "center" }}
          >
            <Text style={{ color: theme.colors.onSurfaceSecondary, fontSize: 14 }}>
              Already have an account? <Text style={{ color: theme.colors.brandPrimary, fontWeight: "700" }}>Log in</Text>
            </Text>
          </Pressable>
        </View>
      </ScrollView>
    </SafeAreaView>
  );
}

const styles = themed(() => ({
  safe: { flex: 1, backgroundColor: theme.colors.surface },
  container: { padding: theme.spacing.lg, paddingBottom: theme.spacing.xxxl },
  hero: {
    height: 220, borderRadius: theme.radius.lg, overflow: "hidden",
    marginBottom: theme.spacing.xl, position: "relative",
  },
  heroImg: StyleSheet.absoluteFill,
  scrim: { position: "absolute", top: 0, left: 0, right: 0, bottom: 0, backgroundColor: "rgba(28,29,26,0.55)" },
  heroContent: { flex: 1, justifyContent: "flex-end", padding: theme.spacing.lg, gap: theme.spacing.sm },
  tagline: { color: "#FDFBF7", fontSize: 15, lineHeight: 20 },
  heading: { fontSize: 26, fontWeight: "800", color: theme.colors.onSurface, letterSpacing: -0.5 },
  subheading: { fontSize: 14, color: theme.colors.onSurfaceSecondary, marginTop: theme.spacing.xs, lineHeight: 20 },
  roleCard: {
    flexDirection: "row", alignItems: "center", gap: theme.spacing.md,
    padding: theme.spacing.lg, borderRadius: theme.radius.lg,
    backgroundColor: theme.colors.surface, borderWidth: 1.5, borderColor: theme.colors.border,
  },
  roleCardActive: { borderColor: theme.colors.brandPrimary, backgroundColor: theme.colors.brandTertiary },
  roleIcon: {
    width: 48, height: 48, borderRadius: 24, backgroundColor: theme.colors.brandTertiary,
    alignItems: "center", justifyContent: "center",
  },
  roleTitle: { fontSize: 17, fontWeight: "700", color: theme.colors.onSurface },
  roleSub: { fontSize: 13, color: theme.colors.onSurfaceSecondary, marginTop: 2 },
}));

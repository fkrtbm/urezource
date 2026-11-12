import { useEffect, useState } from "react";
import { View, Text, TextInput, ScrollView, Pressable, KeyboardAvoidingView, Platform } from "react-native";
import { SafeAreaView } from "react-native-safe-area-context";
import { useRouter } from "expo-router";
import Ionicons from "@react-native-vector-icons/ionicons";

import { theme, themed } from "@/src/theme";
import { Button, Chip } from "@/src/ui";
import { api, authStore } from "@/src/api";
import { toast } from "@/src/toast";

function Field({ label, value, onChange, max, multiline, testID, error, placeholder }: any) {
  return (
    <View style={{ gap: 6 }}>
      <View style={styles.labelRow}><Text style={styles.label}>{label}</Text>{max ? <Text style={styles.count}>{value.length}/{max}</Text> : null}</View>
      <TextInput style={[styles.input, multiline && { minHeight: 90, textAlignVertical: "top" }, error && { borderColor: theme.colors.error }]}
        value={value} onChangeText={onChange} maxLength={max} multiline={multiline} placeholder={placeholder}
        placeholderTextColor={theme.colors.muted} testID={testID} autoCapitalize={testID === "edit-website" ? "none" : "sentences"} />
      {error ? <Text style={styles.err} testID={`${testID}-error`}>{error}</Text> : null}
    </View>
  );
}

export default function EditProfile() {
  const router = useRouter();
  const [f, setF] = useState({ display_name: "", bio: "", offer: "", website: "" });
  const [skills, setSkills] = useState<string[]>([]);
  const [skill, setSkill] = useState("");
  const [err, setErr] = useState("");
  const [busy, setBusy] = useState(false);
  useEffect(() => {
    api("/auth/me").then((u) => { setF({ display_name: u.display_name || "", bio: u.bio || "", offer: u.offer || "", website: u.website || "" }); setSkills(u.skills || []); });
  }, []);
  const set = (k: string) => (v: string) => setF((p) => ({ ...p, [k]: v }));
  const save = async () => {
    setBusy(true); setErr("");
    try {
      const pending = skill.trim();
      const allSkills = pending && !skills.includes(pending) && skills.length < 5 ? [...skills, pending] : skills;
      const u = await api("/auth/me", { method: "PATCH", body: JSON.stringify({ ...f, skills: allSkills }) });
      await authStore.saveUser(u); toast.success("Profile saved"); router.back();
    } catch (e: any) { setErr(e.message); } finally { setBusy(false); }
  };
  return (
    <SafeAreaView style={styles.safe} edges={["top"]} testID="edit-profile-screen">
      <View style={styles.header}>
        <Pressable onPress={() => router.back()} hitSlop={10} testID="edit-profile-back"><Ionicons name="chevron-back" size={24} color={theme.colors.onSurface} /></Pressable>
        <Text style={styles.title}>Edit profile</Text>
        <View style={{ width: 24 }} />
      </View>
      <KeyboardAvoidingView style={{ flex: 1 }} behavior={Platform.OS === "ios" ? "padding" : undefined}>
      <ScrollView contentContainerStyle={{ padding: theme.spacing.lg, gap: theme.spacing.lg, paddingBottom: theme.spacing.xxxl }} keyboardShouldPersistTaps="handled">
        <Field label="Display name" value={f.display_name} onChange={set("display_name")} max={80} testID="edit-name" />
        <Text style={styles.hint}>You can change your name once every 30 days.</Text>
        <Field label="Bio" value={f.bio} onChange={set("bio")} max={300} multiline testID="edit-bio" placeholder="A little about you" />
        <Field label="What I offer" value={f.offer} onChange={set("offer")} max={600} multiline testID="edit-offer" placeholder="e.g. Calculus and physics tutoring, first and second year" />
        <View style={{ gap: 6 }}>
          <Text style={styles.label}>Skills or subjects ({skills.length}/5)</Text>
          <View style={styles.chips}>{skills.map((s) => <Chip key={s} label={`${s} ✕`} active onPress={() => setSkills(skills.filter((x) => x !== s))} testID={`skill-${s}`} />)}</View>
          {skills.length < 5 && (
            <TextInput style={styles.input} value={skill} onChangeText={setSkill} maxLength={30} placeholder="Add a skill and press enter" placeholderTextColor={theme.colors.muted}
              onSubmitEditing={() => { const s = skill.trim(); if (s && !skills.includes(s)) setSkills([...skills, s]); setSkill(""); }} testID="edit-skill-input" />
          )}
        </View>
        <Field label="Business website (optional)" value={f.website} onChange={set("website")} max={200} testID="edit-website" placeholder="https://your-site.ca" />
        {err ? <Text style={styles.err} testID="edit-profile-error">{err}</Text> : null}
        <Button title="Save profile" onPress={save} loading={busy} testID="edit-profile-save" />
      </ScrollView>
      </KeyboardAvoidingView>
    </SafeAreaView>
  );
}

const styles = themed(() => ({
  safe: { flex: 1, backgroundColor: theme.colors.surface },
  header: { flexDirection: "row", alignItems: "center", justifyContent: "space-between", padding: theme.spacing.lg, borderBottomWidth: 1, borderBottomColor: theme.colors.border },
  title: { fontSize: 18, fontWeight: "800", color: theme.colors.onSurface },
  labelRow: { flexDirection: "row", justifyContent: "space-between" },
  label: { fontWeight: "700", color: theme.colors.onSurface },
  count: { fontSize: 12, color: theme.colors.muted },
  hint: { fontSize: 12, color: theme.colors.onSurfaceSecondary, marginTop: -10 },
  input: { borderWidth: 1, borderColor: theme.colors.border, borderRadius: theme.radius.md, padding: theme.spacing.md, color: theme.colors.onSurface, backgroundColor: theme.colors.surfaceTertiary },
  err: { color: theme.colors.error, fontSize: 13, fontWeight: "600" },
  chips: { flexDirection: "row", flexWrap: "wrap", gap: 8 },
}));

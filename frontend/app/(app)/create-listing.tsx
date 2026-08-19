import { View, Text, StyleSheet, ScrollView, TextInput, KeyboardAvoidingView, Platform, Pressable, ActivityIndicator } from "react-native";
import { SafeAreaView } from "react-native-safe-area-context";
import { useRouter } from "expo-router";
import { useEffect, useState } from "react";
import { Ionicons } from "@expo/vector-icons";

import { theme } from "@/src/theme";
import { Button, Chip } from "@/src/ui";
import { api } from "@/src/api";

export default function CreateListing() {
  const router = useRouter();
  const [cats, setCats] = useState<any[]>([]);
  const [title, setTitle] = useState("");
  const [description, setDescription] = useState("");
  const [priceCad, setPriceCad] = useState("");
  const [ltype, setLtype] = useState<"service" | "rental" | "guide">("service");
  const [cat, setCat] = useState("");
  const [location, setLocation] = useState("");
  const [avail, setAvail] = useState("");
  const [saving, setSaving] = useState(false);
  const [err, setErr] = useState("");

  useEffect(() => { api("/categories").then(setCats); }, []);

  const submit = async () => {
    setErr("");
    if (!title || !description || !cat) { setErr("Title, description and category are required"); return; }
    setSaving(true);
    try {
      const priceCents = Math.round(parseFloat(priceCad || "0") * 100);
      const l = await api("/listings", {
        method: "POST",
        body: JSON.stringify({
          title, description, category_slug: cat, listing_type: ltype,
          price_cents: priceCents, currency: "cad",
          photos: [], location, availability: avail, cancellation_policy: "flexible",
        }),
      });
      router.replace(`/listing/${l.id}`);
    } catch (e: any) { setErr(e.message); } finally { setSaving(false); }
  };

  return (
    <SafeAreaView style={styles.safe} edges={["top"]} testID="create-listing-screen">
      <KeyboardAvoidingView style={{ flex: 1 }} behavior={Platform.OS === "ios" ? "padding" : undefined}>
        <View style={styles.header}>
          <Pressable onPress={() => router.back()}><Ionicons name="close" size={26} color={theme.colors.onSurface} /></Pressable>
          <Text style={styles.title}>New Listing</Text>
          <View style={{ width: 26 }} />
        </View>
        <ScrollView contentContainerStyle={{ padding: theme.spacing.lg, gap: theme.spacing.md, paddingBottom: 100 }} keyboardShouldPersistTaps="handled">
          <Text style={styles.label}>Type</Text>
          <View style={{ flexDirection: "row", gap: theme.spacing.sm }}>
            <Chip label="Service" active={ltype === "service"} onPress={() => setLtype("service")} testID="type-service" />
            <Chip label="Rental" active={ltype === "rental"} onPress={() => setLtype("rental")} testID="type-rental" />
            <Chip label="Guide" active={ltype === "guide"} onPress={() => setLtype("guide")} testID="type-guide" />
          </View>

          <Text style={styles.label}>Category</Text>
          <ScrollView horizontal showsHorizontalScrollIndicator={false} contentContainerStyle={{ gap: theme.spacing.sm, paddingVertical: 4 }}>
            {cats.filter((c) => ltype === "guide" ? c.kind === "guide" : c.kind === ltype).map((c) => (
              <Chip key={c.slug} label={c.name} active={cat === c.slug} onPress={() => setCat(c.slug)} testID={`create-cat-${c.slug}`} />
            ))}
          </ScrollView>

          <TextInput testID="create-title" style={styles.input} placeholder="Title" placeholderTextColor={theme.colors.muted} value={title} onChangeText={setTitle} />
          <TextInput testID="create-desc" style={[styles.input, { minHeight: 100, textAlignVertical: "top" }]} placeholder="Describe your offering" placeholderTextColor={theme.colors.muted} value={description} onChangeText={setDescription} multiline />
          <TextInput testID="create-price" style={styles.input} placeholder="Price CAD (0 for free)" placeholderTextColor={theme.colors.muted} value={priceCad} onChangeText={setPriceCad} keyboardType="numeric" />
          <TextInput testID="create-location" style={styles.input} placeholder="Location (optional)" placeholderTextColor={theme.colors.muted} value={location} onChangeText={setLocation} />
          <TextInput testID="create-avail" style={styles.input} placeholder="Availability (optional)" placeholderTextColor={theme.colors.muted} value={avail} onChangeText={setAvail} />
          {err ? <Text style={{ color: theme.colors.error, fontWeight: "600" }}>{err}</Text> : null}
          <Button title="Publish listing" onPress={submit} loading={saving} testID="create-submit-btn" />
        </ScrollView>
      </KeyboardAvoidingView>
    </SafeAreaView>
  );
}

const styles = StyleSheet.create({
  safe: { flex: 1, backgroundColor: theme.colors.surface },
  header: { flexDirection: "row", alignItems: "center", justifyContent: "space-between", padding: theme.spacing.lg, borderBottomWidth: 1, borderBottomColor: theme.colors.border },
  title: { fontSize: 18, fontWeight: "800" },
  label: { fontSize: 13, fontWeight: "700", color: theme.colors.onSurfaceSecondary, marginTop: theme.spacing.sm },
  input: { height: 54, borderRadius: theme.radius.md, backgroundColor: theme.colors.surfaceSecondary, paddingHorizontal: theme.spacing.lg, fontSize: 15, color: theme.colors.onSurface },
});

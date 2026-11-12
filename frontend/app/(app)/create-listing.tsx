import { View, Text, ScrollView, TextInput, KeyboardAvoidingView, Platform, Pressable, ActivityIndicator } from "react-native";
import { SafeAreaView } from "react-native-safe-area-context";
import { useLocalSearchParams, useRouter } from "expo-router";
import { useEffect, useState } from "react";
import Ionicons from "@react-native-vector-icons/ionicons";
import { Image } from "expo-image";

import { theme, themed } from "@/src/theme";
import { Button, Chip } from "@/src/ui";
import { api } from "@/src/api";
import { pickAndUploadImage, fileUrl } from "@/src/uploads";
import { toast } from "@/src/toast";
import { AvailabilityEditor } from "@/src/booking-ui";
import { PackagesEditor, QuestionsEditor, EarnPreview } from "@/src/market-ui";

export default function CreateListing() {
  const router = useRouter();
  const { id: editId } = useLocalSearchParams<{ id?: string }>();
  const isEdit = !!editId;
  const [cats, setCats] = useState<any[]>([]);
  const [title, setTitle] = useState("");
  const [description, setDescription] = useState("");
  const [priceCad, setPriceCad] = useState("");
  const [ltype, setLtype] = useState<"service" | "rental" | "guide">("service");
  const [cat, setCat] = useState("");
  const [location, setLocation] = useState("");
  const [avail, setAvail] = useState("");
  const [weekly, setWeekly] = useState<any>({ days: [0, 1, 2, 3, 4], start: "10:00", end: "18:00", slot_minutes: 60 });
  const [photos, setPhotos] = useState<string[]>([]);
  const [packages, setPackages] = useState<any[]>([]);
  const [questions, setQuestions] = useState<string[]>([]);
  const [uploading, setUploading] = useState(false);
  const [saving, setSaving] = useState(false);
  const [err, setErr] = useState("");

  useEffect(() => {
    api("/categories").then(setCats).catch(() => {});
    if (editId) {
      api(`/listings/${editId}`).then((l) => {
        setTitle(l.title); setDescription(l.description); setPriceCad(l.price_cents ? String(l.price_cents / 100) : "");
        setLtype(l.listing_type); setCat(l.category_slug); setLocation(l.location || ""); setAvail(l.availability || ""); setPhotos(l.photos || []);
        if (l.weekly_availability) setWeekly(l.weekly_availability);
        setPackages(l.packages || []); setQuestions(l.questions || []);
      }).catch((e) => { toast.error(e.message); router.back(); });
    }
  }, [editId]);

  const addPhoto = async () => {
    setErr(""); setUploading(true);
    try {
      const r = await pickAndUploadImage();
      if (r) setPhotos((p) => [...p, r.id]);
    } catch (e: any) { setErr(e.message); }
    finally { setUploading(false); }
  };
  const removePhoto = (id: string) => setPhotos((p) => p.filter((x) => x !== id));

  const submit = async () => {
    setErr("");
    if (!title || !description || !cat) { setErr("Title, description and category are required"); return; }
    setSaving(true);
    try {
      const priceCents = Math.round(parseFloat(priceCad || "0") * 100);
      if (Number.isNaN(priceCents) || priceCents < 0) { setErr("Enter a valid price"); return; }
      const payload = {
        title: title.trim(), description: description.trim(), category_slug: cat, listing_type: ltype,
        price_cents: priceCents, currency: "cad", photos, location, availability: avail, cancellation_policy: "flexible",
        ...(ltype === "service" ? { weekly_availability: weekly } : {}),
        packages: ltype === "guide" ? [] : packages.filter((p) => p.name.trim() && p.price_cents > 0),
        questions: questions.map((q) => q.trim()).filter(Boolean),
      };
      const l = isEdit
        ? await api(`/listings/${editId}`, { method: "PATCH", body: JSON.stringify(payload) })
        : await api("/listings", { method: "POST", body: JSON.stringify(payload) });
      if (l.status === "held") {
        toast.show("Thanks! Your listing is being reviewed by our team before it goes live.");
        router.replace("/(app)/my-listings" as any);
        return;
      }
      if (l.status === "pending_payouts") {
        toast.show("Saved! It goes live as soon as you finish payout setup in Profile → Get paid.");
        router.replace("/(app)/my-listings" as any);
        return;
      }
      toast.success(isEdit ? "Listing updated" : "Listing published");
      router.replace(`/listing/${l.id}`);
    } catch (e: any) { setErr(e.message); } finally { setSaving(false); }
  };

  return (
    <SafeAreaView style={styles.safe} edges={["top"]} testID="create-listing-screen">
      <KeyboardAvoidingView style={{ flex: 1 }} behavior={Platform.OS === "ios" ? "padding" : undefined}>
        <View style={styles.header}>
          <Pressable onPress={() => router.back()}><Ionicons name="close" size={26} color={theme.colors.onSurface} /></Pressable>
          <Text style={styles.title}>{isEdit ? "Edit Listing" : "New Listing"}</Text>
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
          <EarnPreview cents={Math.round(parseFloat(priceCad || "0") * 100) || 0} ltype={ltype} />
          <TextInput testID="create-location" style={styles.input} placeholder="Location (optional)" placeholderTextColor={theme.colors.muted} value={location} onChangeText={setLocation} />
          <TextInput testID="create-avail" style={styles.input} placeholder="Availability notes (optional)" placeholderTextColor={theme.colors.muted} value={avail} onChangeText={setAvail} />

          {ltype === "service" && (
            <>
              <Text style={styles.label}>Weekly availability — students pick an open slot</Text>
              <AvailabilityEditor value={weekly} onChange={setWeekly} />
            </>
          )}

          {ltype !== "guide" && (
            <>
              <Text style={styles.label}>Packages (optional) — Basic / Standard / Premium</Text>
              <PackagesEditor value={packages} onChange={setPackages} />
            </>
          )}
          <Text style={styles.label}>Questions for students before booking (optional)</Text>
          <QuestionsEditor value={questions} onChange={setQuestions} />

          <Text style={styles.label}>Photos ({photos.length})</Text>
          <ScrollView horizontal showsHorizontalScrollIndicator={false} contentContainerStyle={{ gap: theme.spacing.sm, paddingVertical: 4 }}>
            {photos.map((id) => (
              <Pressable key={id} onPress={() => removePhoto(id)} testID={`photo-${id}`}>
                <Image source={{ uri: fileUrl(id) }} style={styles.thumb} contentFit="cover" />
                <View style={styles.removeBadge}><Ionicons name="close" size={12} color="#FFFFFF" /></View>
              </Pressable>
            ))}
            <Pressable onPress={addPhoto} disabled={uploading} style={styles.addPhoto} testID="add-photo-btn">
              {uploading ? <ActivityIndicator color={theme.colors.brandPrimary} /> : <Ionicons name="camera" size={26} color={theme.colors.brandPrimary} />}
            </Pressable>
          </ScrollView>

          {err ? <Text style={{ color: theme.colors.error, fontWeight: "600" }}>{err}</Text> : null}
          <Button title={isEdit ? "Save changes" : "Publish listing"} onPress={submit} loading={saving} testID="create-submit-btn" />
        </ScrollView>
      </KeyboardAvoidingView>
    </SafeAreaView>
  );
}

const styles = themed(() => ({
  safe: { flex: 1, backgroundColor: theme.colors.surface },
  header: { flexDirection: "row", alignItems: "center", justifyContent: "space-between", padding: theme.spacing.lg, borderBottomWidth: 1, borderBottomColor: theme.colors.border },
  title: { fontSize: 18, fontWeight: "800", color: theme.colors.onSurface },
  label: { fontSize: 13, fontWeight: "700", color: theme.colors.onSurfaceSecondary, marginTop: theme.spacing.sm },
  input: { height: 54, borderRadius: theme.radius.md, backgroundColor: theme.colors.surfaceSecondary, paddingHorizontal: theme.spacing.lg, fontSize: 15, color: theme.colors.onSurface },
  thumb: { width: 84, height: 84, borderRadius: theme.radius.md },
  removeBadge: { position: "absolute", top: 4, right: 4, width: 20, height: 20, borderRadius: 10, backgroundColor: "rgba(0,0,0,0.6)", alignItems: "center", justifyContent: "center" },
  addPhoto: { width: 84, height: 84, borderRadius: theme.radius.md, borderWidth: 2, borderColor: theme.colors.brandPrimary, borderStyle: "dashed", alignItems: "center", justifyContent: "center" },
}));

import { View, Text, StyleSheet, ScrollView, TextInput, KeyboardAvoidingView, Platform, Pressable, FlatList } from "react-native";
import { SafeAreaView } from "react-native-safe-area-context";
import { useLocalSearchParams, useRouter } from "expo-router";
import { useEffect, useRef, useState } from "react";
import Ionicons from "@react-native-vector-icons/ionicons";

import { theme } from "@/src/theme";
import { api, authStore } from "@/src/api";
import { promptForPushAfterAction } from "@/src/push";
import { toast } from "@/src/toast";

export default function Conversation() {
  const { id } = useLocalSearchParams<{ id: string }>();
  const router = useRouter();
  const [msgs, setMsgs] = useState<any[]>([]);
  const [text, setText] = useState("");
  const [uid, setUid] = useState("");
  const [otherId, setOtherId] = useState("");
  const [otherName, setOtherName] = useState("Chat");
  const [sending, setSending] = useState(false);
  const listRef = useRef<FlatList>(null);

  const load = async () => {
    try {
      const [me, convs] = await Promise.all([authStore.getUser(), api("/conversations")]);
      setUid(me.id);
      const conv = convs.find((c: any) => c.id === id);
      if (conv) {
        const oid = conv.participants.find((p: string) => p !== me.id);
        setOtherId(oid); setOtherName(conv.participant_names?.[oid] || "Chat");
      }
      const m = await api(`/conversations/${id}/messages`);
      setMsgs(m);
      setTimeout(() => listRef.current?.scrollToEnd({ animated: false }), 100);
    } catch { /* polling — stay quiet */ }
  };
  const scamFromOther = msgs.some((m) => m.scam_warning && m.from_user_id !== uid);

  useEffect(() => { load(); const t = setInterval(load, 5000); return () => clearInterval(t); }, [id]);

  const send = async () => {
    if (!text.trim() || !otherId || sending) return;
    const t = text.trim();
    setText(""); setSending(true);
    try { await api("/messages", { method: "POST", body: JSON.stringify({ to_user_id: otherId, text: t }) }); await load(); promptForPushAfterAction("message"); }
    catch (e: any) { setText(t); toast.error(e.message); }
    finally { setSending(false); }
  };

  return (
    <SafeAreaView style={styles.safe} edges={["top"]} testID="conversation-screen">
      <KeyboardAvoidingView style={{ flex: 1 }} behavior={Platform.OS === "ios" ? "padding" : undefined}>
        <View style={styles.header}>
          <Pressable onPress={() => router.back()} testID="conv-back"><Ionicons name="chevron-back" size={24} color={theme.colors.onSurface} /></Pressable>
          <Pressable onPress={() => otherId && router.push(`/(app)/user/${otherId}` as any)} style={{ flex: 1 }} testID="conv-other-profile">
            <Text style={styles.title}>{otherName}</Text>
            {otherId ? <Text style={styles.subtitle}>View profile</Text> : null}
          </Pressable>
        </View>
        {scamFromOther && (
          <View style={styles.scamBanner} testID="scam-banner">
            <Ionicons name="shield-half" size={18} color={theme.colors.warning} />
            <Text style={styles.scamText}>Heads up: this chat mentions paying outside uRezource. Keep payments in-app so you're covered by refunds and support.</Text>
          </View>
        )}
        <FlatList
          ref={listRef}
          data={msgs}
          keyExtractor={(x) => x.id}
          contentContainerStyle={{ padding: theme.spacing.lg, gap: theme.spacing.sm, paddingBottom: 80 }}
          renderItem={({ item }) => {
            const mine = item.from_user_id === uid;
            return (
              <View style={[styles.bubble, mine ? styles.mine : styles.theirs, item.scam_warning && !mine && styles.flagged]}>
                <Text style={{ color: mine ? theme.colors.onBrandPrimary : theme.colors.onSurface }}>{item.text}</Text>
                {item.scam_warning && !mine && <Text style={styles.flagText}>⚠ Possible off-platform payment request</Text>}
              </View>
            );
          }}
        />
        <View style={styles.inputRow}>
          <TextInput testID="conv-input" style={styles.input} placeholder="Message..." placeholderTextColor={theme.colors.muted} value={text} onChangeText={setText} onSubmitEditing={send} returnKeyType="send" blurOnSubmit={false} />
          <Pressable onPress={send} disabled={sending} testID="conv-send" style={[styles.sendBtn, { opacity: sending ? 0.6 : 1 }]}><Ionicons name="send" size={18} color={theme.colors.onBrandPrimary} /></Pressable>
        </View>
      </KeyboardAvoidingView>
    </SafeAreaView>
  );
}

const styles = StyleSheet.create({
  safe: { flex: 1, backgroundColor: theme.colors.surface },
  header: { flexDirection: "row", alignItems: "center", gap: theme.spacing.md, padding: theme.spacing.lg, borderBottomWidth: 1, borderBottomColor: theme.colors.border },
  title: { fontSize: 18, fontWeight: "700", color: theme.colors.onSurface },
  subtitle: { fontSize: 12, color: theme.colors.brandPrimary, fontWeight: "600" },
  scamBanner: { flexDirection: "row", gap: 10, alignItems: "center", margin: theme.spacing.lg, marginBottom: 0, padding: theme.spacing.md, borderRadius: theme.radius.md, backgroundColor: "rgba(232,178,85,0.14)", borderWidth: 1, borderColor: theme.colors.warning },
  scamText: { flex: 1, fontSize: 12, color: theme.colors.onSurface, lineHeight: 17 },
  flagged: { borderWidth: 1, borderColor: theme.colors.warning },
  flagText: { fontSize: 11, color: theme.colors.warning, marginTop: 6, fontWeight: "600" },
  bubble: { maxWidth: "78%", padding: theme.spacing.md, borderRadius: theme.radius.lg },
  mine: { alignSelf: "flex-end", backgroundColor: theme.colors.brandPrimary },
  theirs: { alignSelf: "flex-start", backgroundColor: theme.colors.surfaceSecondary },
  inputRow: { flexDirection: "row", alignItems: "center", gap: theme.spacing.sm, padding: theme.spacing.md, borderTopWidth: 1, borderTopColor: theme.colors.border, backgroundColor: theme.colors.surface },
  input: { flex: 1, height: 44, backgroundColor: theme.colors.surfaceSecondary, borderRadius: theme.radius.pill, paddingHorizontal: theme.spacing.lg, fontSize: 14, color: theme.colors.onSurface },
  sendBtn: { width: 44, height: 44, borderRadius: 22, backgroundColor: theme.colors.brandPrimary, alignItems: "center", justifyContent: "center" },
});

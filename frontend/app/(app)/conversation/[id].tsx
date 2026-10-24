import { View, Text, ScrollView, TextInput, KeyboardAvoidingView, Platform, Pressable, FlatList } from "react-native";
import { SafeAreaView } from "react-native-safe-area-context";
import { useLocalSearchParams, useRouter } from "expo-router";
import { useEffect, useRef, useState } from "react";
import Ionicons from "@react-native-vector-icons/ionicons";

import { theme, themed } from "@/src/theme";
import { api, authStore } from "@/src/api";
import { promptForPushAfterAction } from "@/src/push";
import { toast } from "@/src/toast";
import { ReportSheet } from "@/src/safety";
import { MeetupSpotsSheet } from "@/src/booking-ui";

export default function Conversation() {
  const { id } = useLocalSearchParams<{ id: string }>();
  const router = useRouter();
  const [msgs, setMsgs] = useState<any[]>([]);
  const [text, setText] = useState("");
  const [uid, setUid] = useState("");
  const [otherId, setOtherId] = useState("");
  const [otherName, setOtherName] = useState("Chat");
  const [sending, setSending] = useState(false);
  const [spotsOpen, setSpotsOpen] = useState(false);
  const [report, setReport] = useState<{ type: "user" | "message"; id: string } | null>(null);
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

  const send = async (override?: string) => {
    const t = (override ?? text).trim();
    if (!t || !otherId || sending) return;
    setText(""); setSending(true);
    try { await api("/messages", { method: "POST", body: JSON.stringify({ to_user_id: otherId, text: t }) }); await load(); promptForPushAfterAction("message"); }
    catch (e: any) { if (!override) setText(t); toast.error(e.message); }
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
          <Pressable onPress={() => setSpotsOpen(true)} hitSlop={10} style={styles.headBtn} testID="conv-suggest-spot"><Ionicons name="location-outline" size={22} color={theme.colors.onSurface} /></Pressable>
          {otherId ? <Pressable onPress={() => setReport({ type: "user", id: otherId })} hitSlop={10} style={styles.headBtn} testID="conv-report"><Ionicons name="flag-outline" size={20} color={theme.colors.onSurface} /></Pressable> : null}
        </View>
        {scamFromOther && (
          <View style={styles.scamBanner} testID="scam-banner">
            <Ionicons name="shield-half" size={18} color={theme.colors.warning} />
            <Text style={styles.scamText}>Heads up: this chat mentions paying outside uRezource. Keep payments in-app so you&apos;re covered by refunds and support.</Text>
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
              <Pressable onLongPress={() => !mine && setReport({ type: "message", id: item.id })} delayLongPress={400}
                style={[styles.bubble, mine ? styles.mine : styles.theirs, (item.offapp_warning || (item.scam_warning && !mine)) && styles.flagged]} testID={`msg-${item.id}`}>
                <Text style={{ color: mine ? theme.colors.onBrandPrimary : theme.colors.onSurface }}>{item.text}</Text>
                {(item.offapp_warning || (item.scam_warning && !mine)) && (
                  <View style={styles.offapp} testID="offapp-warning">
                    <Ionicons name="warning" size={14} color={theme.colors.warning} />
                    <Text style={styles.flagText}>Payments made outside uRezource aren&apos;t protected.</Text>
                  </View>
                )}
              </Pressable>
            );
          }}
        />
        <View style={styles.inputRow}>
          <TextInput testID="conv-input" style={styles.input} placeholder="Message..." placeholderTextColor={theme.colors.muted} value={text} onChangeText={setText} onSubmitEditing={() => send()} returnKeyType="send" blurOnSubmit={false} />
          <Pressable onPress={() => send()} disabled={sending} testID="conv-send" style={[styles.sendBtn, { opacity: sending ? 0.6 : 1 }]}><Ionicons name="send" size={18} color={theme.colors.onBrandPrimary} /></Pressable>
        </View>
      </KeyboardAvoidingView>
      <MeetupSpotsSheet visible={spotsOpen} onClose={() => setSpotsOpen(false)} onPick={(sp) => { setSpotsOpen(false); send(`📍 Let's meet at ${sp.name} — a safe, public spot on campus.`); }} />
      {report && (
        <ReportSheet visible onClose={() => setReport(null)} targetType={report.type} targetId={report.id}
          userId={otherId} userName={otherName} onBlocked={() => router.back()} />
      )}
    </SafeAreaView>
  );
}

const styles = themed(() => ({
  safe: { flex: 1, backgroundColor: theme.colors.surface },
  header: { flexDirection: "row", alignItems: "center", gap: theme.spacing.md, padding: theme.spacing.lg, borderBottomWidth: 1, borderBottomColor: theme.colors.border },
  title: { fontSize: 18, fontWeight: "700", color: theme.colors.onSurface },
  subtitle: { fontSize: 12, color: theme.colors.brandPrimary, fontWeight: "600" },
  scamBanner: { flexDirection: "row", gap: 10, alignItems: "center", margin: theme.spacing.lg, marginBottom: 0, padding: theme.spacing.md, borderRadius: theme.radius.md, backgroundColor: theme.colors.warningSoft, borderWidth: 1, borderColor: theme.colors.warning },
  scamText: { flex: 1, fontSize: 12, color: theme.colors.onSurface, lineHeight: 17 },
  flagged: { borderWidth: 1, borderColor: theme.colors.warning },
  flagText: { flex: 1, fontSize: 11, color: theme.colors.warning, fontWeight: "700" },
  offapp: { flexDirection: "row", alignItems: "center", gap: 6, marginTop: 8, padding: 8, borderRadius: theme.radius.sm, backgroundColor: theme.colors.warningSoft },
  headBtn: { width: 44, height: 44, alignItems: "center", justifyContent: "center" },
  bubble: { maxWidth: "78%", padding: theme.spacing.md, borderRadius: theme.radius.lg },
  mine: { alignSelf: "flex-end", backgroundColor: theme.colors.brandPrimary },
  theirs: { alignSelf: "flex-start", backgroundColor: theme.colors.surfaceSecondary },
  inputRow: { flexDirection: "row", alignItems: "center", gap: theme.spacing.sm, padding: theme.spacing.md, borderTopWidth: 1, borderTopColor: theme.colors.border, backgroundColor: theme.colors.surface },
  input: { flex: 1, height: 44, backgroundColor: theme.colors.surfaceSecondary, borderRadius: theme.radius.pill, paddingHorizontal: theme.spacing.lg, fontSize: 14, color: theme.colors.onSurface },
  sendBtn: { width: 44, height: 44, borderRadius: 22, backgroundColor: theme.colors.brandPrimary, alignItems: "center", justifyContent: "center" },
}));

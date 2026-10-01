import { View, Text, StyleSheet, ScrollView, TextInput, KeyboardAvoidingView, Platform, Pressable, FlatList } from "react-native";
import { SafeAreaView } from "react-native-safe-area-context";
import { useLocalSearchParams, useRouter } from "expo-router";
import { useEffect, useRef, useState } from "react";
import { Ionicons } from "@expo/vector-icons";

import { theme } from "@/src/theme";
import { api, authStore } from "@/src/api";

export default function Conversation() {
  const { id } = useLocalSearchParams<{ id: string }>();
  const router = useRouter();
  const [msgs, setMsgs] = useState<any[]>([]);
  const [text, setText] = useState("");
  const [uid, setUid] = useState("");
  const [otherId, setOtherId] = useState("");
  const listRef = useRef<FlatList>(null);

  const load = async () => {
    const [me, convs] = await Promise.all([authStore.getUser(), api("/conversations")]);
    setUid(me.id);
    const conv = convs.find((c: any) => c.id === id);
    if (conv) setOtherId(conv.participants.find((p: string) => p !== me.id));
    const m = await api(`/conversations/${id}/messages`);
    setMsgs(m);
    setTimeout(() => listRef.current?.scrollToEnd({ animated: false }), 100);
  };

  useEffect(() => { load(); const t = setInterval(load, 5000); return () => clearInterval(t); }, [id]);

  const send = async () => {
    if (!text.trim() || !otherId) return;
    const t = text.trim();
    setText("");
    await api("/messages", { method: "POST", body: JSON.stringify({ to_user_id: otherId, text: t }) });
    await load();
  };

  return (
    <SafeAreaView style={styles.safe} edges={["top"]} testID="conversation-screen">
      <KeyboardAvoidingView style={{ flex: 1 }} behavior={Platform.OS === "ios" ? "padding" : undefined}>
        <View style={styles.header}>
          <Pressable onPress={() => router.back()} testID="conv-back"><Ionicons name="chevron-back" size={24} color={theme.colors.onSurface} /></Pressable>
          <Text style={styles.title}>Chat</Text>
        </View>
        <FlatList
          ref={listRef}
          data={msgs}
          keyExtractor={(x) => x.id}
          contentContainerStyle={{ padding: theme.spacing.lg, gap: theme.spacing.sm, paddingBottom: 80 }}
          renderItem={({ item }) => {
            const mine = item.from_user_id === uid;
            return (
              <View style={[styles.bubble, mine ? styles.mine : styles.theirs]}>
                <Text style={{ color: mine ? "#fff" : theme.colors.onSurface }}>{item.text}</Text>
              </View>
            );
          }}
        />
        <View style={styles.inputRow}>
          <TextInput testID="conv-input" style={styles.input} placeholder="Message..." placeholderTextColor={theme.colors.muted} value={text} onChangeText={setText} />
          <Pressable onPress={send} testID="conv-send" style={styles.sendBtn}><Ionicons name="send" size={18} color="#fff" /></Pressable>
        </View>
      </KeyboardAvoidingView>
    </SafeAreaView>
  );
}

const styles = StyleSheet.create({
  safe: { flex: 1, backgroundColor: theme.colors.surface },
  header: { flexDirection: "row", alignItems: "center", gap: theme.spacing.md, padding: theme.spacing.lg, borderBottomWidth: 1, borderBottomColor: theme.colors.border },
  title: { fontSize: 18, fontWeight: "700", color: theme.colors.onSurface },
  bubble: { maxWidth: "78%", padding: theme.spacing.md, borderRadius: theme.radius.lg },
  mine: { alignSelf: "flex-end", backgroundColor: theme.colors.brandPrimary },
  theirs: { alignSelf: "flex-start", backgroundColor: theme.colors.surfaceSecondary },
  inputRow: { flexDirection: "row", alignItems: "center", gap: theme.spacing.sm, padding: theme.spacing.md, borderTopWidth: 1, borderTopColor: theme.colors.border, backgroundColor: theme.colors.surface },
  input: { flex: 1, height: 44, backgroundColor: theme.colors.surfaceSecondary, borderRadius: theme.radius.pill, paddingHorizontal: theme.spacing.lg, fontSize: 14, color: theme.colors.onSurface },
  sendBtn: { width: 44, height: 44, borderRadius: 22, backgroundColor: theme.colors.brandPrimary, alignItems: "center", justifyContent: "center" },
});

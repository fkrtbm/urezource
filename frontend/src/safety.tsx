import { useState } from "react";
import { View, Text, TextInput, Pressable, Alert, Platform } from "react-native";
import AsyncStorage from "@react-native-async-storage/async-storage";
import Ionicons from "@react-native-vector-icons/ionicons";
import { theme, themed } from "./theme";
import { Sheet } from "./Sheet";
import { Button, Chip } from "./ui";
import { api } from "./api";
import { toast } from "./toast";

const REASONS = [
  { key: "scam", label: "Scam or fraud" },
  { key: "off_platform_payment", label: "Asked to pay outside the app" },
  { key: "inappropriate", label: "Inappropriate content" },
  { key: "harassment", label: "Harassment" },
  { key: "fake", label: "Fake or misleading" },
  { key: "other", label: "Other" },
];

export function confirmAction(title: string, msg: string, ok: string, onOk: () => void) {
  if (Platform.OS === "web") { if (window.confirm(`${title}\n\n${msg}`)) onOk(); return; }
  Alert.alert(title, msg, [{ text: "Cancel", style: "cancel" }, { text: ok, style: "destructive", onPress: onOk }]);
}

/** Report content and/or block its owner. */
export function ReportSheet({ visible, onClose, targetType, targetId, userId, userName, onBlocked }: {
  visible: boolean; onClose: () => void;
  targetType: "listing" | "guide" | "user" | "message" | "review"; targetId: string;
  userId?: string; userName?: string; onBlocked?: () => void;
}) {
  const [reason, setReason] = useState("");
  const [details, setDetails] = useState("");
  const [busy, setBusy] = useState(false);

  const submit = async () => {
    if (!reason) return toast.error("Pick a reason");
    setBusy(true);
    try {
      await api("/reports", { method: "POST", body: JSON.stringify({ target_type: targetType, target_id: targetId, reason, details }) });
      toast.success("Reported. Thanks for keeping uRezource safe.");
      setReason(""); setDetails(""); onClose();
    } catch (e: any) { toast.error(e.message); } finally { setBusy(false); }
  };

  const block = () => confirmAction(`Block ${userName || "this user"}?`,
    "You won't see their listings or guides, and they can't message or book you. They won't be notified.", "Block", async () => {
      try { await api("/blocks", { method: "POST", body: JSON.stringify({ user_id: userId }) }); toast.success("User blocked"); onClose(); onBlocked?.(); }
      catch (e: any) { toast.error(e.message); }
    });

  return (
    <Sheet visible={visible} onClose={onClose} title="Report a concern" testID="report-sheet">
      <Text style={styles.sub}>What&apos;s wrong? Reports are private.</Text>
      <View style={styles.chips}>
        {REASONS.map((r) => <Chip key={r.key} label={r.label} active={reason === r.key} onPress={() => setReason(r.key)} testID={`report-reason-${r.key}`} />)}
      </View>
      <TextInput style={styles.input} placeholder="Add details (optional)" placeholderTextColor={theme.colors.muted}
        value={details} onChangeText={setDetails} multiline maxLength={1000} testID="report-details" />
      <Button title="Submit report" onPress={submit} loading={busy} testID="report-submit" />
      {userId ? (
        <Pressable onPress={block} style={styles.blockRow} testID="block-user-btn">
          <Ionicons name="ban" size={18} color={theme.colors.error} />
          <Text style={styles.blockText}>Block {userName || "user"}</Text>
        </Pressable>
      ) : null}
    </Sheet>
  );
}

export const SAFETY_TIPS = [
  { icon: "shield-checkmark", text: "Pay only in uRezource — your money is held until the booking is complete." },
  { icon: "location", text: "Meet at a busy public spot on campus, like the library or student centre." },
  { icon: "sunny", text: "Meet during the day and tell a friend where you're going." },
  { icon: "chatbubbles", text: "Keep chats in the app so we can help if something goes wrong." },
  { icon: "flag", text: "Something feels off? Report it — you can also block anyone, anytime." },
] as const;

const TIPS_KEY = "safetyTipsSeen";
export const safetyTipsSeen = async () => (await AsyncStorage.getItem(TIPS_KEY)) === "1";

export function SafetyTipsSheet({ visible, onClose, onContinue }: { visible: boolean; onClose: () => void; onContinue: () => void }) {
  return (
    <Sheet visible={visible} onClose={onClose} title="Stay safe meeting up" testID="safety-tips-sheet">
      {SAFETY_TIPS.map((t) => (
        <View key={t.text} style={styles.tip}>
          <Ionicons name={t.icon} size={20} color={theme.colors.brandPrimary} />
          <Text style={styles.tipText}>{t.text}</Text>
        </View>
      ))}
      <Button title="Got it — continue" testID="safety-tips-continue" onPress={async () => { await AsyncStorage.setItem(TIPS_KEY, "1"); onContinue(); }} />
    </Sheet>
  );
}

const styles = themed(() => ({
  sub: { color: theme.colors.onSurfaceSecondary, fontSize: 14 },
  chips: { flexDirection: "row", flexWrap: "wrap", gap: theme.spacing.sm },
  input: { borderWidth: 1, borderColor: theme.colors.border, borderRadius: theme.radius.md, padding: theme.spacing.md, minHeight: 80, textAlignVertical: "top", color: theme.colors.onSurface, backgroundColor: theme.colors.surfaceTertiary },
  blockRow: { flexDirection: "row", alignItems: "center", justifyContent: "center", gap: 8, paddingVertical: theme.spacing.md, minHeight: 48 },
  blockText: { color: theme.colors.error, fontWeight: "700", fontSize: 15 },
  tip: { flexDirection: "row", gap: theme.spacing.md, alignItems: "flex-start" },
  tipText: { flex: 1, color: theme.colors.onSurface, fontSize: 14, lineHeight: 20 },
}));

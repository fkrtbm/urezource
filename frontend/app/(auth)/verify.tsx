import { useEffect, useRef, useState } from "react";
import { View, Text, TextInput, Pressable, ScrollView, KeyboardAvoidingView, Platform } from "react-native";
import { SafeAreaView } from "react-native-safe-area-context";
import { useRouter } from "expo-router";
import Ionicons from "@react-native-vector-icons/ionicons";

import { theme, themed } from "@/src/theme";
import { Button, BrandLogo } from "@/src/ui";
import { api, authStore } from "@/src/api";
import { toast } from "@/src/toast";

type Channel = "email" | "sms";

export default function Verify() {
  const router = useRouter();
  const [email, setEmail] = useState("");
  const [phone, setPhone] = useState("");
  const [channel, setChannel] = useState<Channel>("email");
  const [smsOk, setSmsOk] = useState(false);
  const [step, setStep] = useState<"form" | "code">("form");
  const [sentTo, setSentTo] = useState("");
  const [code, setCode] = useState("");
  const [wait, setWait] = useState(0);
  const [err, setErr] = useState("");
  const [busy, setBusy] = useState(false);
  const codeRef = useRef<TextInput>(null);

  useEffect(() => {
    api("/auth/verify/status").then((s) => {
      if (!s.needs_verification) { router.replace("/(app)/(tabs)/explore"); return; }
      setEmail(s.school_email || ""); setPhone((s.phone || "").replace(/^\+1/, "")); setSmsOk(s.sms_available);
      if (s.code_sent) { // resume: a code is already on its way
        setChannel(s.channel || "email"); setWait(s.resend_in || 0); setStep("code");
        setSentTo(s.channel === "sms" ? `your phone ending ${String(s.phone).slice(-4)}` : s.school_email);
      }
    }).catch(() => router.replace("/(auth)/login"));
  }, [router]);
  useEffect(() => {
    if (wait <= 0) return;
    const t = setTimeout(() => setWait((w) => w - 1), 1000);
    return () => clearTimeout(t);
  }, [wait]);

  const send = async (ch: Channel = channel) => {
    setErr(""); setBusy(true);
    try {
      const r = await api("/auth/verify/start", { method: "POST", body: JSON.stringify({ school_email: email.trim(), phone, channel: ch }) });
      setChannel(ch); setSentTo(r.sent_to); setWait(r.resend_in || 60); setCode(""); setStep("code");
      setTimeout(() => codeRef.current?.focus(), 300);
    } catch (e: any) { setErr(e.message); } finally { setBusy(false); }
  };
  const check = async (c = code) => {
    if (c.length !== 6) return;
    setErr(""); setBusy(true);
    try {
      const u = await api("/auth/verify/check", { method: "POST", body: JSON.stringify({ code: c }) });
      await authStore.saveUser(u); toast.success("You're verified 🎉");
      router.replace(u.institution_id ? "/(app)/(tabs)/explore" : "/(auth)/institution");
    } catch (e: any) { setErr(e.message); setCode(""); } finally { setBusy(false); }
  };
  const logout = async () => { await authStore.clearToken(); await authStore.clearUser(); router.replace("/(auth)/login"); };
  const other: Channel = channel === "email" ? "sms" : "email";

  return (
    <SafeAreaView style={styles.safe} testID="verify-screen">
      <KeyboardAvoidingView style={{ flex: 1 }} behavior={Platform.OS === "ios" ? "padding" : undefined}>
        <ScrollView contentContainerStyle={styles.container} keyboardShouldPersistTaps="handled">
          <BrandLogo size={56} />
          <Text style={styles.title}>{step === "form" ? "Verify you're a student" : "Enter your code"}</Text>
          {step === "form" ? (
            <>
              <Text style={styles.sub}>Confirm your school email and phone once. It keeps uRezource students-only and safe.</Text>
              <Text style={styles.label}>School email</Text>
              <TextInput style={styles.input} value={email} onChangeText={setEmail} placeholder="name@yourschool.ca" placeholderTextColor={theme.colors.muted}
                autoCapitalize="none" keyboardType="email-address" autoComplete="email" testID="verify-email" />
              <Text style={styles.label}>Mobile phone</Text>
              <TextInput style={styles.input} value={phone} onChangeText={setPhone} placeholder="(416) 555-0123" placeholderTextColor={theme.colors.muted}
                keyboardType="phone-pad" autoComplete="tel" maxLength={20} testID="verify-phone" />
              <Text style={styles.label}>Send my code by</Text>
              <View style={styles.row}>
                {(["email", "sms"] as Channel[]).map((c) => {
                  const disabled = c === "sms" && !smsOk;
                  return (
                    <Pressable key={c} disabled={disabled} onPress={() => setChannel(c)} testID={`verify-channel-${c}`}
                      style={[styles.choice, channel === c && styles.choiceOn, disabled && { opacity: 0.45 }]}>
                      <Ionicons name={c === "email" ? "mail" : "chatbubble"} size={18} color={channel === c ? theme.colors.onBrandPrimary : theme.colors.onSurface} />
                      <Text style={[styles.choiceText, channel === c && { color: theme.colors.onBrandPrimary }]}>{c === "email" ? "Email" : disabled ? "Text (soon)" : "Text message"}</Text>
                    </Pressable>
                  );
                })}
              </View>
              {err ? <Text style={styles.err} testID="verify-error">{err}</Text> : null}
              <Button title="Send code" onPress={() => send()} loading={busy} disabled={!email.trim() || !phone.trim()} testID="verify-send" style={{ marginTop: theme.spacing.md }} />
            </>
          ) : (
            <>
              <Text style={styles.sub} testID="verify-sent-to">We sent a 6-digit code to {sentTo}. It expires in 10 minutes.</Text>
              <Pressable onPress={() => codeRef.current?.focus()} style={styles.boxes} testID="verify-boxes">
                {Array.from({ length: 6 }).map((_, i) => (
                  <View key={i} style={[styles.box, code.length === i && styles.boxOn]}><Text style={styles.boxText}>{code[i] || ""}</Text></View>
                ))}
              </Pressable>
              <TextInput ref={codeRef} value={code} onChangeText={(t) => { const c = t.replace(/\D/g, "").slice(0, 6); setCode(c); if (c.length === 6) check(c); }}
                keyboardType="number-pad" textContentType="oneTimeCode" autoComplete={Platform.OS === "android" ? "sms-otp" : "one-time-code"}
                maxLength={6} style={styles.hidden} testID="verify-code-input" autoFocus />
              {err ? <Text style={styles.err} testID="verify-error">{err}</Text> : null}
              <Button title="Verify" onPress={() => check()} loading={busy} disabled={code.length !== 6} testID="verify-submit" style={{ marginTop: theme.spacing.md }} />
              <Pressable onPress={() => send()} disabled={wait > 0 || busy} style={styles.link} testID="verify-resend">
                <Text style={[styles.linkText, wait > 0 && { color: theme.colors.muted }]}>{wait > 0 ? `Resend code in ${wait}s` : "Resend code"}</Text>
              </Pressable>
              {(other === "email" || smsOk) && (
                <Pressable onPress={() => send(other)} disabled={wait > 0 || busy} style={styles.link} testID="verify-switch">
                  <Text style={[styles.linkText, wait > 0 && { color: theme.colors.muted }]}>{other === "email" ? "Use email instead" : "Use text instead"}</Text>
                </Pressable>
              )}
              <Pressable onPress={() => { setStep("form"); setErr(""); }} style={styles.link} testID="verify-edit">
                <Text style={styles.linkText}>Change email or phone</Text>
              </Pressable>
            </>
          )}
          <Pressable onPress={logout} style={styles.link} testID="verify-logout"><Text style={[styles.linkText, { color: theme.colors.onSurfaceSecondary }]}>Log out</Text></Pressable>
        </ScrollView>
      </KeyboardAvoidingView>
    </SafeAreaView>
  );
}

const styles = themed(() => ({
  safe: { flex: 1, backgroundColor: theme.colors.surface },
  container: { padding: theme.spacing.lg, gap: theme.spacing.sm, paddingBottom: theme.spacing.xxxl },
  title: { fontSize: 26, fontWeight: "800", color: theme.colors.onSurface, marginTop: theme.spacing.lg, letterSpacing: -0.5 },
  sub: { fontSize: 14, color: theme.colors.onSurfaceSecondary, lineHeight: 20 },
  label: { fontSize: 13, fontWeight: "700", color: theme.colors.onSurface, marginTop: theme.spacing.md },
  input: { height: 54, borderRadius: theme.radius.md, backgroundColor: theme.colors.surfaceSecondary, paddingHorizontal: theme.spacing.lg, fontSize: 16, color: theme.colors.onSurface },
  row: { flexDirection: "row", gap: theme.spacing.sm },
  choice: { flex: 1, minHeight: 52, flexDirection: "row", alignItems: "center", justifyContent: "center", gap: 8, borderRadius: theme.radius.md, borderWidth: 1, borderColor: theme.colors.border, backgroundColor: theme.colors.surfaceSecondary },
  choiceOn: { backgroundColor: theme.colors.brandPrimary, borderColor: theme.colors.brandPrimary },
  choiceText: { fontWeight: "700", color: theme.colors.onSurface },
  boxes: { flexDirection: "row", justifyContent: "space-between", marginTop: theme.spacing.lg },
  box: { width: 48, height: 58, borderRadius: theme.radius.md, borderWidth: 1.5, borderColor: theme.colors.border, backgroundColor: theme.colors.surfaceSecondary, alignItems: "center", justifyContent: "center" },
  boxOn: { borderColor: theme.colors.brandPrimary },
  boxText: { fontSize: 24, fontWeight: "800", color: theme.colors.onSurface },
  hidden: { position: "absolute", opacity: 0, height: 1, width: 1 },
  err: { color: theme.colors.error, fontWeight: "600", marginTop: theme.spacing.sm },
  link: { minHeight: 44, alignItems: "center", justifyContent: "center" },
  linkText: { color: theme.colors.brandPrimary, fontWeight: "700" },
}));

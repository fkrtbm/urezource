import React from "react";
import { Modal, View, Text, Pressable, ScrollView, KeyboardAvoidingView, Platform } from "react-native";
import { useSafeAreaInsets } from "react-native-safe-area-context";
import Ionicons from "@react-native-vector-icons/ionicons";
import { theme, themed } from "./theme";

/** Lightweight bottom sheet built on RN Modal (works on iOS, Android and web). */
export function Sheet({ visible, onClose, title, children, testID }: {
  visible: boolean; onClose: () => void; title: string; children: React.ReactNode; testID?: string;
}) {
  const insets = useSafeAreaInsets();
  return (
    <Modal visible={visible} transparent animationType="slide" onRequestClose={onClose}>
      <KeyboardAvoidingView style={{ flex: 1 }} behavior={Platform.OS === "ios" ? "padding" : undefined}>
        <Pressable style={styles.backdrop} onPress={onClose} testID={testID ? `${testID}-backdrop` : undefined} />
        <View style={[styles.sheet, { paddingBottom: insets.bottom + theme.spacing.lg }]} testID={testID}>
          <View style={styles.grabber} />
          <View style={styles.header}>
            <Text style={styles.title}>{title}</Text>
            <Pressable onPress={onClose} hitSlop={12} testID={testID ? `${testID}-close` : undefined}>
              <Ionicons name="close" size={22} color={theme.colors.onSurfaceSecondary} />
            </Pressable>
          </View>
          <ScrollView keyboardShouldPersistTaps="handled" contentContainerStyle={{ gap: theme.spacing.md }}>{children}</ScrollView>
        </View>
      </KeyboardAvoidingView>
    </Modal>
  );
}

const styles = themed(() => ({
  backdrop: { flex: 1, backgroundColor: theme.colors.overlay },
  sheet: { maxHeight: "85%", backgroundColor: theme.colors.surfaceSecondary, borderTopLeftRadius: theme.radius.xl, borderTopRightRadius: theme.radius.xl, paddingHorizontal: theme.spacing.lg, borderWidth: 1, borderColor: theme.colors.border },
  grabber: { alignSelf: "center", width: 40, height: 5, borderRadius: 3, backgroundColor: theme.colors.borderStrong, marginTop: theme.spacing.sm },
  header: { flexDirection: "row", alignItems: "center", justifyContent: "space-between", paddingVertical: theme.spacing.md },
  title: { fontSize: 18, fontWeight: "800", color: theme.colors.onSurface },
}));

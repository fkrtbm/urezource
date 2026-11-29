import { useEffect, useState } from "react";
import { View, Text, TextInput, Pressable } from "react-native";
import Ionicons from "@react-native-vector-icons/ionicons";
import { theme, themed } from "./theme";
import { api } from "./api";

export type School = { id: string; name: string };

/** Pick one or more schools (search + removable chips). Empty = every school. */
export function SchoolPicker({ value, onChange }: { value: School[]; onChange: (v: School[]) => void }) {
  const [q, setQ] = useState("");
  const [hits, setHits] = useState<School[]>([]);
  useEffect(() => {
    if (q.trim().length < 2) { setHits([]); return; }
    const t = setTimeout(() => api(`/institutions?q=${encodeURIComponent(q.trim())}&limit=6`).then(setHits).catch(() => {}), 250);
    return () => clearTimeout(t);
  }, [q]);
  const add = (s: School) => { if (!value.some((v) => v.id === s.id)) onChange([...value, { id: s.id, name: s.name }]); setQ(""); setHits([]); };

  return (
    <View>
      <Text style={styles.label}>Schools</Text>
      <View style={styles.chips}>
        {value.length === 0 ? <Text style={styles.all} testID="promo-schools-all">Every school</Text> : value.map((s) => (
          <Pressable key={s.id} onPress={() => onChange(value.filter((v) => v.id !== s.id))} style={styles.chip} testID={`promo-school-chip-${s.id}`}>
            <Text style={styles.chipText} numberOfLines={1}>{s.name}</Text>
            <Ionicons name="close" size={14} color={theme.colors.onSurface} />
          </Pressable>
        ))}
      </View>
      <TextInput style={styles.input} value={q} onChangeText={setQ} placeholder="Limit to a school (type to search)" placeholderTextColor={theme.colors.muted} testID="promo-school-search" />
      {hits.map((h) => (
        <Pressable key={h.id} onPress={() => add(h)} style={styles.hit} testID={`promo-school-hit-${h.id}`}>
          <Ionicons name="school-outline" size={16} color={theme.colors.onSurfaceSecondary} />
          <Text style={styles.hitText} numberOfLines={1}>{h.name}</Text>
        </Pressable>
      ))}
    </View>
  );
}

const styles = themed(() => ({
  label: { fontSize: 12, color: theme.colors.onSurfaceSecondary, marginTop: theme.spacing.sm, marginBottom: 4 },
  chips: { flexDirection: "row", flexWrap: "wrap", gap: 6 },
  all: { fontSize: 13, color: theme.colors.onSurface },
  chip: { flexDirection: "row", alignItems: "center", gap: 4, maxWidth: "100%", minHeight: 36, paddingHorizontal: 10, borderRadius: 999, backgroundColor: theme.colors.brandTertiary, borderWidth: 1, borderColor: theme.colors.brandPrimary },
  chipText: { fontSize: 12, fontWeight: "700", color: theme.colors.onSurface, flexShrink: 1 },
  input: { minHeight: 48, borderWidth: 1, borderColor: theme.colors.border, borderRadius: theme.radius.md, paddingHorizontal: theme.spacing.md, marginTop: theme.spacing.sm, color: theme.colors.onSurface, backgroundColor: theme.colors.surfaceTertiary },
  hit: { flexDirection: "row", alignItems: "center", gap: 8, minHeight: 44, paddingHorizontal: theme.spacing.sm, borderBottomWidth: 1, borderBottomColor: theme.colors.border },
  hitText: { fontSize: 14, color: theme.colors.onSurface, flex: 1 },
}));

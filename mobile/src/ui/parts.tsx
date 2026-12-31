import { type ReactNode, useState } from "react";
import { ActivityIndicator, Pressable, StyleSheet, Text, TextInput, type TextInputProps, type TextProps, View } from "react-native";
import { useSafeAreaInsets } from "react-native-safe-area-context";
import Svg, { Path } from "react-native-svg";
import { useUi } from "./phone";
import { type Colour, useTheme } from "./theme";

/** The type of names and places, like the dashboard's. Loaded in _layout.tsx. */
export const LABEL = "IBMPlexSansCondensed_600SemiBold";

/** The same drawings as the dashboard's (web/src/components/ui/Icon.tsx). */
const ICONS = {
  search: "M11 4a7 7 0 1 0 0 14 7 7 0 0 0 0-14zM20 20l-4.2-4.2",
  plus: "M12 5v14M5 12h14",
  pin: "M12 2a7 7 0 0 0-7 7c0 5.2 7 13 7 13s7-7.8 7-13a7 7 0 0 0-7-7zM12 6.5a2.5 2.5 0 1 0 0 5 2.5 2.5 0 0 0 0-5z",
  phone: "M8 2h8a1 1 0 0 1 1 1v18a1 1 0 0 1-1 1H8a1 1 0 0 1-1-1V3a1 1 0 0 1 1-1zM11 18.5h2",
  alert: "M12 3l10 18H2L12 3zM12 10v4M12 17.5h.01",
  camera: "M4 8h3l2-3h6l2 3h3a1 1 0 0 1 1 1v10a1 1 0 0 1-1 1H4a1 1 0 0 1-1-1V9a1 1 0 0 1 1-1zM12 10a3.5 3.5 0 1 0 0 7 3.5 3.5 0 0 0 0-7z",
  arrow: "M9 6l6 6-6 6",
  catalog: "M4 3h16v18H4zM12 3v18M9 11v2M15 11v2",
  home: "M3 11l9-8 9 8M5 9.5V20h5v-6h4v6h5V9.5",
  check: "M5 12l5 5L20 7",
} as const;
export type IconName = keyof typeof ICONS;

export function Icon({ name, colour = "ink-2", size = 22 }: { name: IconName; colour?: Colour; size?: number }) {
  const t = useTheme();
  return (
    <Svg width={size} height={size} viewBox="0 0 24 24" fill="none" stroke={t[colour]} strokeWidth={2} strokeLinecap="round" strokeLinejoin="round">
      <Path d={ICONS[name]} />
    </Svg>
  );
}

export function T({ kind = "body", colour = "ink", style, ...rest }: TextProps & { kind?: "title" | "head" | "body" | "small"; colour?: Colour }) {
  const t = useTheme();
  return <Text {...rest} style={[styles[kind], { color: t[colour] }, style]} />;
}

export function Button({ label, onPress, kind = "plain", icon, busy, disabled }: {
  label: string; onPress: () => void; kind?: "main" | "plain" | "quiet"; icon?: IconName; busy?: boolean; disabled?: boolean;
}) {
  const t = useTheme(), main = kind === "main";
  return (
    <Pressable accessibilityRole="button" accessibilityState={{ disabled: !!disabled, busy: !!busy }} disabled={disabled || busy} onPress={onPress}
      style={({ pressed }) => [styles.button, {
        backgroundColor: main ? t.accent : pressed ? t["surface-2"] : kind === "plain" ? t.surface : "transparent",
        borderColor: main || kind === "quiet" ? "transparent" : t.control, opacity: disabled ? 0.45 : pressed && main ? 0.85 : 1,
      }]}>
      {busy ? <ActivityIndicator color={main ? t["on-accent"] : t.accent} /> : icon && <Icon name={icon} colour={main ? "on-accent" : "ink"} />}
      <T colour={main ? "on-accent" : "ink"} style={styles.strong}>{label}</T>
    </Pressable>
  );
}

export function Field({ label, ...rest }: TextInputProps & { label: string }) {
  const t = useTheme(), [on, setOn] = useState(false);
  return (
    <View style={{ gap: 6 }}>
      <T kind="small" colour="ink-2">{label}</T>
      <TextInput accessibilityLabel={label} placeholderTextColor={t["ink-3"]} {...rest}
        onFocus={(e) => { setOn(true); rest.onFocus?.(e); }} onBlur={(e) => { setOn(false); rest.onBlur?.(e); }}
        style={[styles.field, { color: t.ink, backgroundColor: t.surface, borderColor: on ? t.accent : t.control }, rest.multiline && styles.tall, rest.style]} />
    </View>
  );
}

export function Card({ children }: { children: ReactNode }) {
  const t = useTheme();
  return <View style={[styles.card, { backgroundColor: t.surface, borderColor: t.line }]}>{children}</View>;
}

export function Note({ children, tone = "warn" }: { children: ReactNode; tone?: "warn" | "crit" }) {
  const t = useTheme();
  return (
    <View accessibilityRole="alert" style={[styles.note, { backgroundColor: tone === "warn" ? t["warn-soft"] : t["crit-soft"] }]}>
      <Icon name="alert" colour={tone === "warn" ? "warn" : "crit-ink"} />
      <View style={{ flex: 1, gap: 8 }}>{typeof children === "string" ? <T kind="small">{children}</T> : children}</View>
    </View>
  );
}

/** A line in a list that opens something. */
export function Row({ title, detail, aside, onPress, hint, picture }: { title: string; detail?: string; aside?: string; onPress: () => void; hint?: string; picture?: ReactNode }) {
  const t = useTheme();
  return (
    <Pressable accessibilityRole="button" accessibilityHint={hint} onPress={onPress}
      style={({ pressed }) => [styles.row, { borderColor: t.line, backgroundColor: pressed ? t["surface-2"] : t.surface }]}>
      {picture}
      <View style={{ flex: 1, gap: 2 }}>
        <T style={styles.strong} numberOfLines={2}>{title}</T>
        {detail ? <T kind="small" colour="ink-2" numberOfLines={2}>{detail}</T> : null}
      </View>
      {aside ? <T kind="small" colour="ink-3">{aside}</T> : null}
    </Pressable>
  );
}

export function ToastBar() {
  const { toast } = useUi(), t = useTheme(), { bottom } = useSafeAreaInsets();
  if (!toast) return null;
  return (
    <View pointerEvents="box-none" style={[styles.toastPlace, { bottom: bottom + 12 }]}>
      <View style={[styles.toast, { backgroundColor: t.ink }]}>
        <T kind="small" colour="surface" style={{ flex: 1 }}>{toast.text}</T>
        {toast.undo && (
          <Pressable accessibilityRole="button" onPress={toast.undo} hitSlop={12}><T colour="toast-action" style={styles.strong}>Undo</T></Pressable>
        )}
      </View>
    </View>
  );
}

const styles = StyleSheet.create({
  choice: { minHeight: 44, borderRadius: 22, borderWidth: 1, paddingHorizontal: 16, flexDirection: "row", alignItems: "center", gap: 6 },
  title: { fontSize: 30, lineHeight: 34, fontFamily: LABEL },
  head: { fontSize: 20, lineHeight: 25, fontFamily: LABEL },
  body: { fontSize: 16, lineHeight: 23 },
  small: { fontSize: 14, lineHeight: 20 },
  strong: { fontWeight: "600" },
  button: { minHeight: 48, borderRadius: 8, borderWidth: 1, paddingHorizontal: 16, paddingVertical: 10, flexDirection: "row", alignItems: "center", justifyContent: "center", gap: 8 },
  field: { minHeight: 48, borderRadius: 8, borderWidth: 1, paddingHorizontal: 12, fontSize: 16 },
  tall: { minHeight: 96, paddingTop: 12, textAlignVertical: "top" },
  card: { borderRadius: 12, borderWidth: 1, padding: 16, gap: 12 },
  note: { borderRadius: 8, padding: 12, flexDirection: "row", gap: 10 },
  row: { minHeight: 60, paddingHorizontal: 16, paddingVertical: 10, borderBottomWidth: StyleSheet.hairlineWidth, flexDirection: "row", alignItems: "center", gap: 12 },
  toastPlace: { position: "absolute", left: 12, right: 12, alignItems: "center" },
  toast: { borderRadius: 8, paddingHorizontal: 16, paddingVertical: 14, flexDirection: "row", alignItems: "center", gap: 16, width: "100%", maxWidth: 480 },
});

/** A choice you can switch on and off. */
export function Choice({ label, on, onPress, icon }: { label: string; on?: boolean; onPress: () => void; icon?: IconName }) {
  const t = useTheme();
  return (
    <Pressable accessibilityRole="button" accessibilityState={{ selected: !!on }} onPress={onPress}
      style={[styles.choice, { backgroundColor: on ? t["accent-soft"] : t.surface, borderColor: on ? t.accent : t["line-strong"] }]}>
      {icon ? <Icon name={icon} size={18} colour={on ? "accent-ink" : "ink-2"} /> : null}
      <T kind="small" colour={on ? "accent-ink" : "ink"} style={styles.strong}>{label}</T>
    </Pressable>
  );
}

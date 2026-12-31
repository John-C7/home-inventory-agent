import { router } from "expo-router";
import { useMemo, useRef, useState } from "react";
import { Pressable, ScrollView, View } from "react-native";
import { thingsByPlace, under } from "../../core/places";
import type { Item, Place } from "../../core/types";
import { Button, Field, Icon, T } from "../../ui/parts";
import { usePhone, useUi } from "../../ui/phone";
import { Plate } from "../../ui/Thing";
import { useTheme } from "../../ui/theme";

const SHOWN = 5;

/** Your rooms and what's in them. You know a drawer by what's in it. */
export default function Places() {
  const s = usePhone(), t = useTheme(), at = useMemo(() => thingsByPlace(Object.values(s.items)), [s.items]);
  const rooms = s.places.filter((p) => p.kind === "room"), away = s.places.filter((p) => p.kind === "virtual" && (p.id !== "elsewhere" || at.has(p.id)));
  const box = { borderWidth: 1, borderColor: t.line, borderRadius: 12, backgroundColor: t.surface, overflow: "hidden" as const };
  return (
    <ScrollView contentContainerStyle={{ padding: 16, gap: 16, paddingBottom: 48 }} keyboardShouldPersistTaps="handled" automaticallyAdjustKeyboardInsets>
      {rooms.map((room) => (
        <View key={room.id} style={box}>
          <Line place={room} things={at.get(room.id) ?? []} head />
          {s.places.filter((p) => p.parent === room.id).map((zone) => <Line key={zone.id} place={zone} things={under(s.places, zone.id).flatMap((p) => at.get(p) ?? [])} />)}
        </View>
      ))}
      {away.length > 0 && <View style={box}><T kind="head" style={{ padding: 16, paddingBottom: 4 }}>Away from home</T>{away.map((p) => <Line key={p.id} place={p} things={at.get(p.id) ?? []} />)}</View>}
      <NewPlace label="New room" is="room" parent="home" />
      <NewPlace label="New place away from home" is="virtual" parent="home" />
    </ScrollView>
  );
}

function Line({ place, things, head }: { place: Place; things: Item[]; head?: boolean }) {
  const t = useTheme();
  return (
    <Pressable accessibilityRole="button" accessibilityLabel={`${place.name}, ${things.length === 1 ? "1 thing" : `${things.length} things`}`}
      onPress={() => router.push(`/place/${encodeURIComponent(place.id)}`)} style={{ padding: 16, paddingVertical: 12, gap: 8, borderTopWidth: head ? 0 : 1, borderColor: t.line }}>
      <View style={{ flexDirection: "row", alignItems: "center", gap: 8 }}>
        <T kind={head ? "head" : "body"} style={[{ flex: 1 }, head ? null : { fontWeight: "600" }]}>{place.name}</T><Icon name="arrow" size={18} />
      </View>
      {things.length > 0 && (
        <View style={{ flexDirection: "row", gap: 6, alignItems: "center" }}>
          {things.slice(0, SHOWN).map((i) => <Plate key={i.id} item={i} size={46} />)}
          {things.length > SHOWN && <T kind="small" colour="ink-2">+{things.length - SHOWN}</T>}
        </View>
      )}
    </Pressable>
  );
}

/** A button that becomes a field. */
export function NewPlace({ label, is, parent }: { label: string; is: "room" | "zone" | "spot" | "virtual"; parent: string }) {
  const { act } = useUi(), [name, setName] = useState<string | null>(null), busy = useRef(false);
  if (name === null) return <Button icon="plus" label={label} onPress={() => setName("")} />;
  const ok = name.trim().length > 0;
  return (
    <View style={{ gap: 8 }}>
      <Field label={label} value={name} onChangeText={setName} maxLength={60} autoFocus onSubmitEditing={() => ok && void save()} />
      <View style={{ flexDirection: "row", gap: 8 }}><Button kind="main" label="Add" disabled={!ok} onPress={() => void save()} /><Button kind="quiet" label="Cancel" onPress={() => setName(null)} /></View>
    </View>
  );
  async function save() {
    if (busy.current) return;
    busy.current = true;
    if (await act({ kind: "place", name: name!.trim(), is, parent }, `Added ${name!.trim()}.`)) setName(null);
    busy.current = false;
  }
}

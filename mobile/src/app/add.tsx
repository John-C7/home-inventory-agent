import { router, useLocalSearchParams } from "expo-router";
import { useState } from "react";
import { View } from "react-native";
import { Button, Field, T } from "../ui/parts";
import { useUi } from "../ui/phone";
import { PlaceList } from "../ui/PlaceList";

/** A new thing: its name, and where it is. The computer works out the rest, like its category. */
export default function Add() {
  const { act } = useUi(), given = useLocalSearchParams<{ name?: string }>().name ?? "";
  const [name, setName] = useState(given), ok = name.trim().length > 0;
  async function add(place: string | null) {
    if (!ok) return;
    const id = await act({ kind: "add", name: name.trim(), place }, `Added ${name.trim()}.`);
    if (id) router.back();
  }
  return (
    <View style={{ flex: 1 }}>
      <View style={{ padding: 16, paddingBottom: 0, gap: 12 }}>
        <Field label="What is it?" value={name} onChangeText={setName} maxLength={80} autoFocus={!given} placeholder="Blue umbrella" />
        <T kind="small" colour="ink-2">{ok ? "Tap where it is, and it's added." : "Give it a name first."}</T>
        <Button label="Add it without a place" disabled={!ok} onPress={() => void add(null)} />
      </View>
      <View style={{ flex: 1, opacity: ok ? 1 : 0.4 }} pointerEvents={ok ? "auto" : "none"}><PlaceList onChoose={(p) => void add(p)} /></View>
    </View>
  );
}

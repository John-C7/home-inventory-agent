import { router, Stack, useLocalSearchParams } from "expo-router";
import { useMemo, useState } from "react";
import { FlatList, Pressable, useWindowDimensions, View } from "react-native";
import { type CollectionId, COLLECTIONS, inCollections } from "../../core/collections";
import { search } from "../../core/search";
import { ago, phrase } from "../../core/words";
import { Button, Field, T } from "../../ui/parts";
import { usePhone } from "../../ui/phone";
import { Plate } from "../../ui/Thing";

/** One collection, a picture for each thing. */
export default function CollectionScreen() {
  const s = usePhone(), { id } = useLocalSearchParams<{ id: CollectionId }>(), words = COLLECTIONS.find((c) => c.id === id), [q, setQ] = useState("");
  const all = useMemo(() => inCollections(Object.values(s.items), s.copy?.categories ?? [])[id] ?? [], [s.items, s.copy?.categories, id]);
  const found = useMemo(() => (q.trim() ? search(all, q, s.copy?.categories) : all), [all, q, s.copy?.categories]);
  const { width } = useWindowDimensions(), columns = Math.max(3, Math.floor(width / 150)), each = (width - 32 - (columns - 1) * 12) / columns;
  if (!words) return <View style={{ padding: 24 }}><Button label="Back to everything" onPress={() => router.dismissTo("/")} /></View>;
  return <>
    <Stack.Screen options={{ title: words.name }} />
    <FlatList key={columns} data={found} numColumns={columns} keyExtractor={(i) => i.id} keyboardShouldPersistTaps="handled"
      contentContainerStyle={{ padding: 16, paddingBottom: 48, gap: 20 }} columnWrapperStyle={{ gap: 12 }}
      ListHeaderComponent={<View style={{ gap: 12 }}>
        <T colour="ink-2">{words.count(all.length)}</T>
        <Button icon="camera" label="Add one" onPress={() => router.push({ pathname: "/add", params: { collection: id } })} />
        {all.length > 8 && <Field label={`Find in ${words.name.toLowerCase()}`} value={q} onChangeText={setQ} autoCorrect={false} placeholder="Name or colour" />}
      </View>}
      renderItem={({ item: i }) => (
        <Pressable accessibilityRole="button" onPress={() => router.push(`/item/${encodeURIComponent(i.id)}`)} style={{ width: each, gap: 4 }}>
          <Plate item={i} garment={id !== "desk"} />
          <T kind="small" style={{ fontWeight: "600" }} numberOfLines={2}>{i.name}</T>
          <T kind="small" colour="ink-2" numberOfLines={2} style={{ fontSize: 12, lineHeight: 16 }}>{i.last_seen ? `${phrase(s.places, i.last_seen.location)}, ${ago(i.last_seen.at)}` : "Never seen"}</T>
        </Pressable>
      )}
      ListEmptyComponent={<T colour="ink-2">{q ? `Nothing like “${q.trim()}”.` : words.empty}</T>} />
  </>;
}

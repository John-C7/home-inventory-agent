import { router } from "expo-router";
import { useMemo } from "react";
import { Pressable, ScrollView, View } from "react-native";
import { type CollectionId, COLLECTIONS, inCollections } from "../../core/collections";
import type { Item } from "../../core/types";
import { Button, Icon, T } from "../../ui/parts";
import { usePhone } from "../../ui/phone";
import { ThingPicture } from "../../ui/Thing";
import { useTheme } from "../../ui/theme";

/** The cabinet (specs 062, 064): clothes on a rail, shoes on a rack, and what's on the desk. */
export default function Catalog() {
  const s = usePhone(), t = useTheme();
  const all = useMemo(() => inCollections(Object.values(s.items), s.copy?.categories ?? []), [s.items, s.copy?.categories]);
  return (
    <ScrollView contentContainerStyle={{ padding: 16, paddingBottom: 48 }}>
      <View style={{ borderWidth: 1, borderColor: t["line-strong"], borderRadius: 12, overflow: "hidden", backgroundColor: t.surface }}>
        {COLLECTIONS.map((c, n) => <Part key={c.id} id={c.id} name={c.name} empty={c.empty} count={c.count} items={all[c.id]} first={!n} />)}
      </View>
    </ScrollView>
  );
}

const SHOWN = 8;

function Part({ id, name, empty, count, items, first }: { id: CollectionId; name: string; empty: string; count: (n: number) => string; items: Item[]; first: boolean }) {
  const t = useTheme(), rail = id === "wardrobe";
  return (
    <View style={{ borderTopWidth: first ? 0 : 1, borderColor: t["line-strong"] }}>
      <Pressable accessibilityRole="button" accessibilityLabel={`${name}, ${count(items.length)}`} onPress={() => router.push(`/collection/${id}`)}
        style={{ flexDirection: "row", alignItems: "center", paddingHorizontal: 16, paddingVertical: 14 }}>
        <View style={{ flex: 1 }}><T kind="head">{name}</T><T kind="small" colour="ink-2">{count(items.length)}</T></View>
        <Icon name="arrow" />
      </Pressable>
      {items.length ? (
        <View style={{ backgroundColor: t.plate, borderColor: t["plate-line"], borderTopWidth: rail ? 5 : 0, borderBottomWidth: rail ? 0 : 6 }}>
          <ScrollView horizontal showsHorizontalScrollIndicator={false} contentContainerStyle={{ paddingHorizontal: 16, gap: 16, alignItems: "flex-end" }}>
            {items.slice(0, SHOWN).map((i) => (
              <Pressable key={i.id} accessibilityRole="button" accessibilityLabel={i.name} onPress={() => router.push(`/item/${encodeURIComponent(i.id)}`)} style={{ paddingTop: rail ? 0 : 14, paddingBottom: rail ? 14 : 0 }}>
                {rail && <View style={{ width: 2, height: 16, backgroundColor: t["plate-line"], alignSelf: "center" }} />}
                <View style={{ width: 84, height: 84, marginBottom: id === "shoes" ? -14 : 0 }}><ThingPicture item={i} garment={id !== "desk"} /></View>
              </Pressable>
            ))}
          </ScrollView>
        </View>
      ) : <View style={{ paddingHorizontal: 16, paddingBottom: 16, gap: 12 }}><T colour="ink-2">{empty}</T></View>}
      <View style={{ padding: 12 }}><Button kind="quiet" icon="camera" label="Add one" onPress={() => router.push({ pathname: "/add", params: { collection: id } })} /></View>
    </View>
  );
}

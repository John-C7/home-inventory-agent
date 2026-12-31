import { router, Stack, useLocalSearchParams } from "expo-router";
import { useMemo } from "react";
import { ScrollView, View } from "react-native";
import { names } from "../../core/copy";
import { thingsByPlace } from "../../core/places";
import { ago, path } from "../../core/words";
import { Button, Row, T } from "../../ui/parts";
import { usePhone } from "../../ui/phone";
import { Plate } from "../../ui/Thing";
import { useTheme } from "../../ui/theme";
import { NewPlace } from "../(tabs)/places";

/** One place: what's there, spot by spot. */
export default function PlaceScreen() {
  const s = usePhone(), t = useTheme(), { id: asked } = useLocalSearchParams<{ id: string }>(), id = names(s.ids)(asked), place = s.places.find((p) => p.id === id);
  const at = useMemo(() => thingsByPlace(Object.values(s.items)), [s.items]);
  if (!place) return <View style={{ padding: 24, gap: 16 }}><T>That place isn't here any more.</T><Button label="Back to everything" onPress={() => router.dismissTo("/")} /></View>;
  const inside = s.places.filter((p) => p.parent === id), rows = (where: string) => (at.get(where) ?? []).map((i) => (
    <Row key={i.id} title={i.name} detail={ago(i.last_seen!.at)} picture={<Plate item={i} size={46} />} onPress={() => router.push(`/item/${encodeURIComponent(i.id)}`)} />
  ));
  const box = { borderWidth: 1, borderColor: t.line, borderRadius: 12, backgroundColor: t.surface, overflow: "hidden" as const };
  const here = rows(id);
  return (
    <ScrollView contentContainerStyle={{ padding: 16, gap: 16, paddingBottom: 48 }} keyboardShouldPersistTaps="handled" automaticallyAdjustKeyboardInsets>
      <Stack.Screen options={{ title: place.name }} />
      {place.path.length > 2 && <T colour="ink-2">{path(place)}</T>}
      {here.length > 0 && <View style={box}>{here}</View>}
      {inside.map((p) => (
        <View key={p.id} style={box}>
          <Row title={p.name} detail={(at.get(p.id) ?? []).length ? undefined : "Nothing here"} onPress={() => router.push(`/place/${encodeURIComponent(p.id)}`)} />
          {rows(p.id)}
        </View>
      ))}
      {!here.length && !inside.length && <T colour="ink-2">Nothing was last seen here.</T>}
      <Button icon="plus" label="Add a thing here" onPress={() => router.push({ pathname: "/add", params: { place: id } })} />
      {place.kind === "room" && <NewPlace label="New furniture or shelf" is="zone" parent={id} />}
      {place.kind === "zone" && <NewPlace label="New drawer or spot" is="spot" parent={id} />}
    </ScrollView>
  );
}

import { router, Stack, useLocalSearchParams } from "expo-router";
import { useState } from "react";
import { ScrollView, View } from "react-native";
import { keepsProducts, names } from "../../core/copy";
import { ago, path, phrase } from "../../core/words";
import { Button, Card, Field, Icon, T } from "../../ui/parts";
import { files } from "../../ui/files";
import { usePhone, useUi } from "../../ui/phone";
import { takePhoto } from "../../ui/photo";
import { ProductCard } from "../../ui/Product";
import { Plate } from "../../ui/Thing";

/** One thing: where it was last seen, and saying where it is now. */
export default function ItemScreen() {
  const s = usePhone(), { act, say } = useUi(), { id: asked } = useLocalSearchParams<{ id: string }>();
  const [notes, setNotes] = useState<string | null>(null), [was, setWas] = useState("");       // `was`: what they said when you began
  const id = names(s.ids)(asked), item = s.items[id], places = s.places;
  if (!item) return <View style={{ padding: 24, gap: 16 }}><T>That thing isn't here any more.</T><Button label="Back to everything" onPress={() => router.dismissTo("/")} /></View>;
  const at = item.last_seen, place = at && places.find((p) => p.id === at.location), mine = item.id.startsWith("new:");
  const about = [item.brand, item.model, item.color, s.copy?.categories.find((c) => c.id === item.category)?.name].filter(Boolean).join(" · ");

  async function save() {
    const said = (notes ?? "").trim();
    if (said !== was && !await act({ kind: "edit", item: id, fields: { notes: said }, was: { notes: was } }, "Notes saved.")) return;       // not written down: your words stay
    setNotes(null);
  }
  async function photo(from: "camera" | "gallery") {
    const r = await takePhoto(from).catch(() => "That didn't work. Try the other button.");
    if (typeof r === "string") say(r);
    else if (r) await files.take(r.uri).then((file) => act({ kind: "photo", item: id, file }, `${item!.name} has a new photo.`)).catch(() => say("The photo couldn't be kept on this phone. Is its storage full?"));
  }
  return (
    <ScrollView contentContainerStyle={{ padding: 16, gap: 16, paddingBottom: 120 }} keyboardShouldPersistTaps="handled" automaticallyAdjustKeyboardInsets>
      <Stack.Screen options={{ title: item.name }} />
      <View style={{ flexDirection: "row", gap: 16, alignItems: "center" }}>
        <Plate item={item} size={128} />
        <View style={{ flex: 1, gap: 4 }}><T kind="title" accessibilityRole="header">{item.name}</T>{about ? <T colour="ink-2">{about}</T> : null}</View>
      </View>
      <Card>
        <View style={{ flexDirection: "row", gap: 10, alignItems: "flex-start" }}>
          <Icon name="pin" colour="pin" size={26} />
          <View style={{ flex: 1, gap: 2 }}>
            <T kind="head">{at ? phrase(places, at.location) : "Never seen"}</T>
            {place && place.path.length > 2 ? <T kind="small" colour="ink-2">{path(place)}</T> : null}
            {at ? <T kind="small" colour="ink-2">Last seen {ago(at.at)}</T> : null}
          </View>
        </View>
        <Button kind="main" label={at ? "It's somewhere else" : "Say where it is"} onPress={() => router.push({ pathname: "/put", params: { item: id } })} />
        {at && place && place.kind !== "person" && <>
          <Button label="It's still here" onPress={() => void act({ kind: "seen", item: id, place: at.location }, `${item.name}: still ${phrase(places, at.location)}`)} />
          <Button label="I looked, it's not here" onPress={() => void act({ kind: "not-here", item: id, place: at.location }, `${item.name}: not at ${phrase(places, at.location)}`)} />
        </>}
      </Card>
      {keepsProducts(s.copy) && <ProductCard key={item.id} item={item} />}
      <Card>
        {notes === null ? <>
          <T kind="head">Notes</T>
          <T colour={item.notes ? "ink" : "ink-3"}>{item.notes || "None"}</T>
          <Button label={item.notes ? "Change" : "Add a note"} onPress={() => { setWas(item.notes ?? ""); setNotes(item.notes ?? ""); }} />
        </> : <>
          <Field label="Notes" value={notes} onChangeText={setNotes} multiline maxLength={1000} autoFocus />
          <View style={{ flexDirection: "row", gap: 8 }}><Button kind="main" label="Save" onPress={() => void save()} /><Button kind="quiet" label="Cancel" onPress={() => setNotes(null)} /></View>
        </>}
      </Card>
      <Card>
        <T kind="head">Photo</T>
        <View style={{ flexDirection: "row", flexWrap: "wrap", gap: 8 }}>
          <Button icon="camera" label={item.photo ? "Take a new one" : "Take a photo"} onPress={() => void photo("camera")} />
          <Button label="Choose one" onPress={() => void photo("gallery")} />
        </View>
      </Card>
      <Button kind="quiet" label="I don't have this any more" onPress={() => void act({ kind: "edit", item: id, fields: { archived: true }, was: {} }, `Removed ${item.name}.`).then((done) => done && router.dismissTo("/"))} />
      {mine && !s.local && <T kind="small" colour="ink-3">Added on this phone. Your computer doesn't have it yet.</T>}
    </ScrollView>
  );
}

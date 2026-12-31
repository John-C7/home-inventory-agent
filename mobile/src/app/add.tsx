import { router, Stack, useLocalSearchParams } from "expo-router";
import { useRef, useState } from "react";
import { Image, ScrollView, View } from "react-native";
import { type CollectionId, COLLECTIONS } from "../core/collections";
import { keepsProducts } from "../core/copy";
import { typed } from "../core/product";
import { guess } from "../core/start";
import { phrase } from "../core/words";
import { Button, Field, Note, T } from "../ui/parts";
import { files } from "../ui/files";
import { phone, usePhone, useUi } from "../ui/phone";
import { takePhoto } from "../ui/photo";
import { PlaceList } from "../ui/PlaceList";
import { type Draft, EMPTY, ProductFields } from "../ui/Product";

/** A new thing: its name, a photo if you like, and where it is. The computer works out the rest, like its category. */
export default function Add() {
  const { act, say } = useUi(), busy = useRef(false), s = usePhone(), given = useLocalSearchParams<{ name?: string; place?: string; collection?: CollectionId }>();
  const into = COLLECTIONS.find((c) => c.id === given.collection), here = given.place && s.places.some((p) => p.id === given.place) ? given.place : null;
  const [name, setName] = useState(given.name ?? ""), ok = name.trim().length > 0, [uri, setUri] = useState<string | null>(null);
  const [problem, setProblem] = useState<string | null>(null);       // said here too: on an iPhone this screen covers the message below
  const [draft, setDraft] = useState<Draft>(EMPTY), [detailing, setDetailing] = useState(false);
  const said = Object.values(draft).filter((v) => v.trim()).length, which = typed(draft.code, draft.link);
  async function photo(from: "camera" | "gallery") {
    const r = await takePhoto(from).catch(() => "That didn't work. Try the other button.");
    if (typeof r === "string") setProblem(r); else if (r) { setUri(r.uri); setProblem(null); }
  }
  async function add(place: string | null) {
    if (!ok || busy.current) return;                                  // a second tap would add it twice
    if ("problem" in which) return setProblem(which.problem);
    busy.current = true;
    // "Tee" under Shoe rack is a shoe because you said so; "Hoodie" under Wardrobe has a better category than "Clothing".
    const kind = into?.id === "desk" ? into.add : into && guess(name) === "other" ? into.add : into?.id === "shoes" ? into.add : {};
    const id = await act({ kind: "add", name: name.trim(), place, ...kind,
      ...(draft.brand.trim() && { brand: draft.brand.trim() }), ...(draft.model.trim() && { model: draft.model.trim() }), ...which }, `Added ${name.trim()}.`);
    if (!id) { busy.current = false; return setProblem("It couldn't be written down on this phone. Is its storage full?"); }
    if (uri) await files.take(uri).then((file) => phone.do({ kind: "photo", item: `new:${id}`, file })).catch(() => say(`Added ${name.trim()}, but its photo couldn't be kept.`));
    router.back();
  }
  if (detailing) return (
    <ScrollView contentContainerStyle={{ padding: 16, gap: 16, paddingBottom: 120 }} keyboardShouldPersistTaps="handled" automaticallyAdjustKeyboardInsets>
      <T kind="small" colour="ink-2">All of it is optional, and you can change it later.</T>
      <ProductFields value={draft} onChange={setDraft} />
      {"problem" in which && <Note tone="crit">{which.problem}</Note>}
      <Button kind="main" label="Done" onPress={() => setDetailing(false)} />
    </ScrollView>
  );
  return (
    <View style={{ flex: 1 }}>
      <Stack.Screen options={{ title: into ? `Add to ${into.name.toLowerCase()}` : "Add a thing" }} />
      <View style={{ padding: 16, paddingBottom: 0, gap: 12 }}>
        <View style={{ flexDirection: "row", gap: 12, alignItems: "flex-end" }}>
          {uri && <Image source={{ uri }} accessibilityLabel="The photo" style={{ width: 74, height: 74, borderRadius: 8 }} />}
          <View style={{ flex: 1 }}><Field label="What is it?" value={name} onChangeText={setName} maxLength={80} autoFocus={!given.name} placeholder={into?.id === "shoes" ? "White sneakers" : into?.id === "wardrobe" ? "Navy hoodie" : "Blue umbrella"} /></View>
        </View>
        <View style={{ flexDirection: "row", flexWrap: "wrap", gap: 8 }}>
          <Button icon="camera" label={uri ? "Another photo" : "Take a photo"} onPress={() => void photo("camera")} />
          <Button label="Choose one" onPress={() => void photo("gallery")} />
          {keepsProducts(s.copy) && <Button label={said ? `Product details (${said})` : "Product details"} onPress={() => setDetailing(true)} />}
        </View>
        {problem && <Note tone="crit">{problem}</Note>}
        {here ? <Button kind="main" label={`Add it: ${phrase(s.places, here)}`} disabled={!ok} onPress={() => void add(here)} />
          : <T kind="small" colour="ink-2">{ok ? "Tap where it is, and it's added." : "Give it a name first."}</T>}
        <Button kind="quiet" label="Add it without a place" disabled={!ok} onPress={() => void add(null)} />
      </View>
      {!here && <View style={{ flex: 1, opacity: ok ? 1 : 0.4 }} pointerEvents={ok ? "auto" : "none"}><PlaceList onChoose={(p) => void add(p)} /></View>}
    </View>
  );
}

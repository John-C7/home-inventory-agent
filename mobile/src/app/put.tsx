import { router, Stack, useLocalSearchParams } from "expo-router";
import { names } from "../core/copy";
import { phrase } from "../core/words";
import { usePhone, useUi } from "../ui/phone";
import { PlaceList } from "../ui/PlaceList";

/** "It's here": one tap on a place saves it, with Undo. */
export default function Put() {
  const s = usePhone(), { act } = useUi(), { item } = useLocalSearchParams<{ item: string }>();
  const id = names(s.ops)(item), name = s.items[id]?.name ?? "It";
  return <>
    <Stack.Screen options={{ title: `Where is it? ${name}` }} />
    <PlaceList onChoose={(place) => {
      void act({ kind: "seen", item: id, place }, `${name}: ${phrase(s.copy?.places ?? [], place)}`);
      router.back();
    }} />
  </>;
}

import { useMemo, useState } from "react";
import { FlatList, View } from "react-native";
import { recentPlaces, searchPlaces } from "../core/search";
import { path } from "../core/words";
import { Field, Row, T } from "./parts";
import { usePhone } from "./phone";
import { useTheme } from "./theme";

/** Choose a place: the ones you used last are on top. */
export function PlaceList({ onChoose }: { onChoose: (place: string) => void }) {
  const s = usePhone(), t = useTheme(), [q, setQ] = useState("");
  const recent = useMemo(() => recentPlaces(Object.values(s.items)), [s.items]);
  const found = useMemo(() => searchPlaces(s.copy?.places ?? [], q, recent), [s.copy?.places, q, recent]);
  return (
    <FlatList data={found} keyExtractor={(p) => p.id} keyboardShouldPersistTaps="handled" style={{ backgroundColor: t.surface }}
      contentContainerStyle={{ paddingBottom: 48 }}
      ListHeaderComponent={<View style={{ padding: 16, backgroundColor: t.paper }}><Field label="Find a place" value={q} onChangeText={setQ} autoCorrect={false} placeholder="desk, hall, bag" /></View>}
      renderItem={({ item: p }) => <Row title={p.name} detail={path(p) === p.name ? undefined : path(p)} onPress={() => onChoose(p.id)} />}
      ListEmptyComponent={<T colour="ink-2" style={{ padding: 24, textAlign: "center" }}>No place like that. New places are made on the computer.</T>} />
  );
}

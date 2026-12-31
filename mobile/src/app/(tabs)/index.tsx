import { router } from "expo-router";
import { useMemo, useState } from "react";
import { FlatList, RefreshControl, View } from "react-native";
import { search } from "../../core/search";
import { ago, phrase } from "../../core/words";
import { Button, Field, Note, Row, T } from "../../ui/parts";
import { phone, usePhone } from "../../ui/phone";
import { Plate } from "../../ui/Thing";
import { useTheme } from "../../ui/theme";

/** Find: everything you have, and where it was last seen. Works without the computer. */
export default function Find() {
  // Everything when nothing is typed: the list only draws what's on the screen.
  const s = usePhone(), t = useTheme(), [q, setQ] = useState("");
  const places = s.places;
  const found = useMemo(() => search(Object.values(s.items), q, s.copy?.categories, q.trim() ? 50 : Infinity), [s.items, s.copy?.categories, q]);
  const waiting = s.ops.filter((o) => o.state === "waiting").length, refused = s.ops.filter((o) => o.state === "refused").length;
  const add = () => router.push({ pathname: "/add", params: q.trim() ? { name: q.trim() } : {} });
  return (
    <View style={{ flex: 1 }}>
      <View style={{ paddingHorizontal: 16, paddingBottom: 12, gap: 12 }}>
        {s.unpaired && <Note tone="crit"><T kind="small">Your computer doesn't know this phone any more.</T><Button label="Pair again" onPress={() => router.push("/pair")} /></Note>}
        {refused > 0 && <Note tone="crit"><T kind="small">{refused === 1 ? "One change needs" : `${refused} changes need`} you.</T><Button label="Look at it" onPress={() => router.push("/this-phone")} /></Note>}
        <Field label="Where did I last see…" value={q} onChangeText={setQ} autoCorrect={false} autoCapitalize="none" returnKeyType="search" clearButtonMode="while-editing" placeholder="keys, passport, blue jacket" />
        <T kind="small" colour="ink-3" accessibilityLiveRegion="polite">
          {s.local ? `${found.length} ${found.length === 1 ? "thing" : "things"}, kept on this phone` : waiting ? `${waiting} ${waiting === 1 ? "change waits" : "changes wait"} for your computer · ` : ""}
          {s.local ? "" : s.copy ? `As of ${ago(s.copy.syncedAt)}` : s.syncing ? "Getting your things…" : s.problem ?? ""}
        </T>
      </View>
      <FlatList data={found} keyExtractor={(i) => i.id} keyboardShouldPersistTaps="handled" style={{ backgroundColor: t.surface }}
        contentContainerStyle={{ paddingBottom: 96 }}
        refreshControl={<RefreshControl enabled={!s.local} refreshing={s.syncing} onRefresh={() => void phone.sync()} tintColor={t.accent} colors={[t.accent]} />}
        renderItem={({ item }) => (
          <Row title={item.name} picture={<Plate item={item} size={52} />} detail={item.last_seen ? phrase(places, item.last_seen.location) : "Never seen"}
            aside={item.last_seen ? ago(item.last_seen.at) : undefined} onPress={() => router.push(`/item/${encodeURIComponent(item.id)}`)} />
        )}
        ListEmptyComponent={s.copy ? (
          <View style={{ padding: 24, gap: 16 }}>
            <T colour="ink-2" style={{ textAlign: "center" }}>{q ? `Nothing called “${q.trim()}”.` : "Nothing here yet."}</T>
            <Button label={q ? `Add “${q.trim()}”` : "Add a thing"} icon="plus" onPress={add} />
          </View>
        ) : undefined} />
      <View style={{ position: "absolute", right: 16, bottom: 16 }}>
        <Button label="Add a thing" icon="plus" kind="main" onPress={add} />
      </View>
    </View>
  );
}

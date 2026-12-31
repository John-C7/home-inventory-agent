import { router } from "expo-router";
import { useState } from "react";
import { ScrollView, View } from "react-native";
import { useSafeAreaInsets } from "react-native-safe-area-context";
import { ROOMS } from "../core/start";
import { Button, Choice, Icon, Note, T } from "../ui/parts";
import { phone } from "../ui/phone";

/** The first screen: begin on this phone, or join a lastseen that's already on a computer. */
export default function Start() {
  const { top } = useSafeAreaInsets(), [rooms, setRooms] = useState<string[]>(["Bedroom", "Living room", "Kitchen", "Hall"]);
  const [choosing, setChoosing] = useState(false), [failed, setFailed] = useState(false);
  const flip = (r: string) => setRooms(rooms.includes(r) ? rooms.filter((x) => x !== r) : [...rooms, r]);
  const begin = () => void phone.begin(ROOMS.filter((r) => rooms.includes(r))).then(() => router.replace("/"), () => setFailed(true));
  return (
    <ScrollView contentContainerStyle={{ padding: 24, paddingTop: top + 48, gap: 24 }}>
      <Icon name="pin" colour="pin" size={44} />
      {choosing ? <>
        <View style={{ gap: 8 }}>
          <T kind="title" accessibilityRole="header">Which rooms do you have?</T>
          <T colour="ink-2">Each starts with some furniture. You can add and remove places at any time.</T>
        </View>
        <View style={{ flexDirection: "row", flexWrap: "wrap", gap: 8 }}>
          {ROOMS.map((r) => <Choice key={r} label={r} on={rooms.includes(r)} onPress={() => flip(r)} />)}
        </View>
        {failed && <Note tone="crit">It couldn't be written down on this phone. Is its storage full?</Note>}
        <Button kind="main" label="Start" onPress={begin} />
        <Button kind="quiet" label="Back" onPress={() => setChoosing(false)} />
      </> : <>
        <View style={{ gap: 8 }}>
          <T kind="title" accessibilityRole="header">Know where you last saw it</T>
          <T colour="ink-2">Your things and their places, in pictures. All of it is kept on this phone, and works without the internet.</T>
        </View>
        <View style={{ gap: 12 }}>
          <Button kind="main" label="Start on this phone" onPress={() => setChoosing(true)} />
          <Button label="I use lastseen on a computer" onPress={() => router.push("/pair")} />
        </View>
        <T kind="small" colour="ink-3">You can join a computer later. Everything you did here goes along.</T>
      </>}
    </ScrollView>
  );
}

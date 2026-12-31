import { useSyncExternalStore } from "react";
import { Image, StyleSheet, View } from "react-native";
import Svg, { Path } from "react-native-svg";
import { colourHex, colourIn, isDark } from "../art/colours";
import { artFor } from "../art/thingArt";
import { shownPicture } from "../core/pictures";
import type { Item } from "../core/types";
import { pictures } from "./phone";
import { useTheme } from "./theme";

/** A thing as you'd see it on a shelf (specs 062, 064): its picture when it's on this phone, else a drawing in its colour. Its name is
 *  always written beside it, so a screen reader skips this. */
export function ThingPicture({ item, garment }: { item: Item; garment?: boolean }) {
  useSyncExternalStore(pictures.subscribe, pictures.get, pictures.get);
  const t = useTheme(), uri = pictures.uri(shownPicture(item));
  if (uri) return <Image source={{ uri }} style={styles.fill} resizeMode={item.picture ? "contain" : "cover"} accessible={false} />;
  const { art } = artFor(item.name, item.category, garment), hex = colourHex(item.color) ?? colourIn(item.name), dark = !!hex && isDark(hex);
  const line = dark ? "rgba(255,255,255,0.45)" : "rgba(20,30,34,0.4)";
  return (
    <Svg viewBox="0 0 100 100" style={styles.fill} accessible={false}>
      <Path d={art.body} fillRule="evenodd" fill={hex ?? t.plate} stroke={t["plate-line"]} strokeWidth={1.4} strokeLinejoin="round" />
      {art.shade ? <Path d={art.shade} fillRule="evenodd" fill={dark ? "#000" : "#101a1e"} fillOpacity={dark ? 0.28 : 0.16} /> : null}
      {art.seams ? <Path d={art.seams} fill="none" stroke={line} strokeWidth={1.8} strokeLinecap="round" strokeLinejoin="round" /> : null}
    </Svg>
  );
}

/** On its plate: light in both themes, so black and white both show. */
export function Plate({ item, size, garment }: { item: Item; size?: number; garment?: boolean }) {
  const t = useTheme(), whole = !item.picture && !!pictures.uri(shownPicture(item));
  return (
    <View style={[styles.plate, { backgroundColor: t.plate }, size ? { width: size, height: size } : { width: "100%", aspectRatio: 1 }]}>
      <View style={whole ? styles.fill : styles.inside}><ThingPicture item={item} garment={garment} /></View>
    </View>
  );
}

const styles = StyleSheet.create({ fill: { width: "100%", height: "100%" },
  // Not padding: a share of that is of the parent's width, which leaves nothing of a small plate in a wide row.
  inside: { position: "absolute", top: "9%", right: "9%", bottom: "9%", left: "9%" }, plate: { borderRadius: 8, overflow: "hidden" } });

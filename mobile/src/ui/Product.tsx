import { CameraView, useCameraPermissions } from "expo-camera";
import { useState } from "react";
import { Linking, Share, StyleSheet, View } from "react-native";
import { cleanUrl, linkOf, type Product, readScan, searchUrl, shareText, shopOf, tidy, withLink } from "../core/product";
import type { Editable, Item } from "../core/types";
import { Button, Card, Field, Note, T } from "./parts";
import { usePhone, useUi } from "./phone";

/** Read a barcode, or the code of a shop's page (spec 067). */
export function Scan({ onRead }: { onRead: (found: { url: string } | { code: string }) => void }) {
  const [allowed, ask] = useCameraPermissions(), [on, setOn] = useState(false), [problem, setProblem] = useState<string | null>(null);
  async function start() {
    setProblem(null);
    const p = allowed?.granted ? allowed : await ask();
    if (p.granted) setOn(true); else setProblem("lastseen may not use the camera. Allow it in the phone's settings, or type the number.");
  }
  return (
    <View style={{ gap: 8 }}>
      {problem && <Note tone="crit">{problem}</Note>}
      {on ? <>
        <View style={styles.camera}>
          <CameraView style={StyleSheet.absoluteFill} facing="back" barcodeScannerSettings={{ barcodeTypes: ["ean13", "ean8", "upc_a", "upc_e", "code128", "code39", "qr"] }}
            onBarcodeScanned={({ data }) => {
              const found = readScan(data);
              if (!found) return setProblem("That code isn't a product's. Try the one with the number under it.");
              setOn(false); setProblem(null);
              onRead(found);
            }} />
        </View>
        <Button label="Stop" onPress={() => setOn(false)} />
      </> : <Button icon="camera" label="Scan the barcode" onPress={() => void start()} />}
    </View>
  );
}

export interface Draft { brand: string; model: string; code: string; link: string }
export const EMPTY: Draft = { brand: "", model: "", code: "", link: "" };

export function ProductFields({ value, onChange, not }: { value: Draft; onChange: (next: (old: Draft) => Draft) => void; not?: string }) {
  const s = usePhone(), set = (part: Partial<Draft>) => onChange((old) => ({ ...old, ...part }));
  const code = value.code.trim().toLowerCase();
  const have = code && Object.values(s.items).find((i) => i.id !== not && !i.archived && i.product?.code?.toLowerCase() === code);
  return (
    <View style={{ gap: 12 }}>
      <Field label="Brand" value={value.brand} onChangeText={(brand) => set({ brand })} maxLength={80} />
      <Field label="Model" value={value.model} onChangeText={(model) => set({ model })} maxLength={80} />
      <Field label="Product code" value={value.code} onChangeText={(c) => set({ code: c })} maxLength={40} placeholder="On the label or barcode" autoCorrect={false} autoCapitalize="characters" />
      {have ? <Note>{`You already have this one: ${have.name}.`}</Note> : null}
      <Scan onRead={(f) => set("url" in f ? { link: f.url } : { code: f.code })} />
      <Field label="Shop link" value={value.link} onChangeText={(link) => set({ link })} maxLength={2000} placeholder="https://…" autoCapitalize="none" autoCorrect={false} keyboardType="url" />
    </View>
  );
}

/** An address is looked at once more before it's opened: only a web page ever is. */
const open = (url: string) => { const ok = cleanUrl(url); if (ok) void Linking.openURL(ok).catch(() => undefined); };

/** Which product a thing is: buy it again, send it to a friend, and change the details. */
export function ProductCard({ item }: { item: Item }) {
  const { act, say } = useUi(), [draft, setDraft] = useState<Draft | null>(null), [was, setWas] = useState<Partial<Editable>>({}), [problem, setProblem] = useState<string | null>(null);
  const p = item.product, links = p?.links ?? [], buy = linkOf(p), first = links.find((l) => !l.similar)?.url;

  async function save() {
    const d = draft!, url = d.link.trim() ? cleanUrl(d.link) : null;
    if (d.link.trim() && !url) return setProblem("That link isn't a web address. It looks like https://shop.com/the-thing.");
    const old = was.product, linked = url ? withLink(old, { url }) : old;
    if (url && !linked) return setProblem("A thing holds up to 6 links. Remove one first.");
    const product: Product = { ...(tidy(d.code) && { code: tidy(d.code) }), ...(linked?.links?.length && { links: linked.links }) };
    const now: Partial<Editable> = { brand: tidy(d.brand), model: tidy(d.model), product: Object.keys(product).length ? product : null };
    const keys = (["brand", "model", "product"] as const).filter((k) => JSON.stringify(now[k] || null) !== JSON.stringify(was[k] || null));
    const only = (from: Partial<Editable>) => Object.fromEntries(keys.map((k) => [k, from[k] ?? null]));
    if (keys.length && !await act({ kind: "edit", item: item.id, fields: only(now), was: only(was) }, `Saved the product details of ${item.name}.`)) return;       // your words stay
    setDraft(null); setProblem(null);
  }
  const remove = (url: string) => {
    const left = links.filter((l) => l.url !== url), product = p?.code || left.length ? { ...(p?.code && { code: p.code }), ...(left.length && { links: left }) } : null;
    void act({ kind: "edit", item: item.id, fields: { product }, was: { product: p ?? null } }, `Removed the link to ${shopOf(url)}.`);
  };
  const share = () => void Share.share({ message: shareText(item) }).catch(() => say("Sharing didn't work on this phone."));

  if (draft) return (
    <Card>
      <T kind="head">The product</T>
      <ProductFields value={draft} not={item.id} onChange={(next) => { setDraft((d) => d && next(d)); setProblem(null); }} />
      {problem && <Note tone="crit">{problem}</Note>}
      <View style={{ flexDirection: "row", gap: 8 }}><Button kind="main" label="Save details" onPress={() => void save()} /><Button kind="quiet" label="Cancel" onPress={() => { setDraft(null); setProblem(null); }} /></View>
    </Card>
  );
  return (
    <Card>
      <T kind="head">The product</T>
      {p?.code ? <T colour="ink-2">Product code {p.code}</T> : null}
      {links.map((l) => (
        <View key={l.url} style={{ gap: 4 }}>
          <T>{l.title ? `${l.title}, ${shopOf(l.url)}` : shopOf(l.url)}{l.similar ? " (similar)" : ""}</T>
          <View style={{ flexDirection: "row", flexWrap: "wrap", gap: 8 }}>
            <Button kind={l.url === first ? "main" : "plain"} label={l.url === first ? "Buy again" : `Open ${shopOf(l.url)}`} onPress={() => open(l.url)} />
            <Button kind="quiet" label={`Remove ${shopOf(l.url)}`} onPress={() => remove(l.url)} />
          </View>
        </View>
      ))}
      <View style={{ flexDirection: "row", flexWrap: "wrap", gap: 8 }}>
        <Button label="Share" onPress={share} />
        {!buy && <Button label="Search the web" onPress={() => open(searchUrl(item))} />}
        <Button label={item.brand || item.model || p ? "Change details" : "Add details"} onPress={() => {
          setWas({ brand: item.brand ?? "", model: item.model ?? "", product: p ?? null });
          setDraft({ brand: item.brand ?? "", model: item.model ?? "", code: p?.code ?? "", link: "" });
        }} />
      </View>
    </Card>
  );
}

const styles = StyleSheet.create({ camera: { height: 220, borderRadius: 10, overflow: "hidden" } });

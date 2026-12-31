import { router } from "expo-router";
import { useState } from "react";
import { ScrollView, View } from "react-native";
import { names } from "../../core/copy";
import { type Product, productWords } from "../../core/product";
import type { Op } from "../../core/types";
import { ago, said } from "../../core/words";
import { Button, Card, Note, T } from "../../ui/parts";
import { phone, usePhone, useUi } from "../../ui/phone";

const value = (v: unknown) => (v === null || v === undefined || v === "" ? "nothing" : `“${Array.isArray(v) ? v.join(", ") : typeof v === "object" ? productWords(v as Product) : String(v)}”`);

/** What waits for the computer, what needs you, and which computer this is. */
export default function ThisPhone() {
  const s = usePhone(), { say, act } = useUi(), [sure, setSure] = useState(false), [showing, setShowing] = useState(false);
  const removed = Object.values(s.items).filter((i) => i.archived).sort((a, b) => a.name.localeCompare(b.name));
  const words = (o: Op) => said(o.change, s.items, s.places, names(s.ids));
  const unwritten = () => say("It couldn't be written down on this phone. Is its storage full?");
  const refused = s.ops.filter((o) => o.state === "refused"), waiting = s.ops.filter((o) => o.state === "waiting");
  return (
    <ScrollView contentContainerStyle={{ padding: 16, gap: 16, paddingBottom: 120 }}>
      {refused.map((o) => (
        <Note key={o.id} tone="crit">
          <T style={{ fontWeight: "600" }}>{words(o)}</T>
          {o.clashes ? <>
            <T kind="small">It was changed on another device too. Which one stays?</T>
            {Object.entries(o.clashes).map(([field, c]) => (
              <View key={field} style={{ gap: 2 }}><T kind="small">Now: {value(c.now)}</T><T kind="small">Yours: {value(c.yours)}</T></View>
            ))}
            <Button label="Keep mine" onPress={() => void phone.keepMine(o.id).catch(unwritten)} />
            <Button label="Keep what's there" onPress={() => void phone.dismiss(o.id).catch(unwritten)} />
          </> : <>
            <T kind="small">{o.unsure ? `Your computer had a problem with this, so it may or may not have it. It said: ${o.why}` : o.why}</T>
            {o.unsure && <Button label="Try again" onPress={() => void phone.retry(o.id).catch(unwritten)} />}
            <Button label={o.unsure ? "Leave it as it is" : "OK, leave it out"} onPress={() => void phone.dismiss(o.id).catch(unwritten)} />
          </>}
        </Note>
      ))}
      {s.aside > 0 && <Note><T kind="small">{s.aside === 1 ? "One entry" : `${s.aside} entries`} on this phone couldn't be read and {s.aside === 1 ? "was" : "were"} set aside.{s.local ? "" : " Your computer sends what it has of it again."}</T></Note>}
      {s.unpaired && <Note tone="crit"><T kind="small">This phone has no key to your computer any more.</T><Button label="Pair again" onPress={() => router.push("/pair")} /></Note>}
      {s.local ? <>
        <Card>
          <T kind="head">Your home is on this phone</T>
          <T colour="ink-2">Nothing leaves it, and it works without the internet. There's no other copy yet, so if you lose the phone, it's gone.</T>
          <T colour="ink-2">Join lastseen on a computer to have a copy there, with the map, outfits and history. Everything you did here goes along.</T>
          <Button kind="main" label="Use with a computer" onPress={() => router.push("/pair")} />
        </Card>
        <Card>
          <T kind="head">Start over</T>
          {sure ? <><T>This removes everything lastseen keeps on this phone. It can't be undone.</T><Button label="Yes, remove everything" onPress={() => void phone.leave().catch(unwritten)} /><Button kind="quiet" label="Cancel" onPress={() => setSure(false)} /></>
            : <Button label="Remove everything here" onPress={() => setSure(true)} />}
        </Card>
      </> : <>
      <Card>
        <T kind="head">Waiting for your computer</T>
        {waiting.length ? waiting.map((o) => <T key={o.id}>{words(o)}<T kind="small" colour="ink-3">  {ago(o.at)}</T></T>) : <T colour="ink-2">Nothing. It has everything you did here.</T>}
      </Card>
      <Card>
        <T kind="head">Your computer</T>
        {s.computer && <T selectable colour="ink-2">{s.computer.address}</T>}
        <T colour="ink-2">{s.copy ? `This phone's copy is from ${ago(s.copy.syncedAt)}.` : "No copy yet."}</T>
        {s.problem ? <Note>{s.problem}</Note> : null}
        <Button label="Sync now" busy={s.syncing} onPress={() => void phone.sync()} />
        <T kind="small" colour="ink-3">What you do here is signed “{s.computer?.name}”. Rename this phone on the computer.</T>
      </Card>
      <Card>
        <T kind="head">Leave</T>
        <T colour="ink-2">Forgets the computer and removes everything lastseen keeps on this phone{waiting.length ? `, ${waiting.length === 1 ? "the change" : `the ${waiting.length} changes`} it's still waiting to send too` : ""}. Remove the phone on the computer as well.</T>
        {sure ? <><Button label="Yes, forget everything here" onPress={() => void phone.leave().catch(unwritten)} /><Button kind="quiet" label="Cancel" onPress={() => setSure(false)} /></>
          : <Button label="Forget this computer" onPress={() => setSure(true)} />}
      </Card>
      </>}
      {removed.length > 0 && <Card>
        <T kind="head">Removed things</T>
        {showing ? removed.map((i) => <Button key={i.id} label={`Put ${i.name} back`} onPress={() => void act({ kind: "edit", item: i.id, fields: { archived: false }, was: {} }, `${i.name} is back.`)} />)
          : <Button label={removed.length === 1 ? "Show the one" : `Show all ${removed.length}`} onPress={() => setShowing(true)} />}
      </Card>}
    </ScrollView>
  );
}

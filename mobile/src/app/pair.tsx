import { CameraView, useCameraPermissions } from "expo-camera";
import Constants from "expo-constants";
import { router } from "expo-router";
import { useRef, useState } from "react";
import { ScrollView, StyleSheet, View } from "react-native";
import { pair, readAddress, readLink } from "../core/client";
import { Button, Card, Field, Note, T } from "../ui/parts";
import { phone } from "../ui/phone";

/** Pair with the code on the computer's "Your phone" page: scan it, or type it. */
export default function Pair() {
  const [allowed, ask] = useCameraPermissions();
  const [scanning, setScanning] = useState(false), [address, setAddress] = useState(""), [code, setCode] = useState("");
  const [problem, setProblem] = useState<string | null>(null), [busy, setBusy] = useState(false), once = useRef(false);

  async function go(at: string, with_: string) {
    if (once.current) return;                                    // the camera sees the same code many times a second
    once.current = true;
    setBusy(true); setScanning(false); setProblem(null);
    const r = await pair(at, with_, Constants.deviceName ?? "Phone");
    if ("computer" in r) {
      try {
        await phone.use(r.computer);
        router.dismissTo("/");
        return;
      } catch { setProblem("This phone couldn't keep its key. Try again, with a new code."); }
    } else setProblem(r.problem);
    setBusy(false);
    once.current = false;
  }
  const typed = () => {
    const link = readLink(address), at = link?.address ?? readAddress(address), with_ = (link?.code ?? code).trim();
    if (!at) setProblem("That isn't an address lastseen can have. It starts with https and ends with ts.net.");
    else if (!with_) setProblem("Type the code too.");
    else void go(at, with_);
  };
  async function scan() {
    setProblem(null);
    const p = allowed?.granted ? allowed : await ask();
    if (p.granted) setScanning(true);
    else setProblem("lastseen may not use the camera. Allow it in the phone's settings, or type the address and the code.");
  }
  return (
    <ScrollView contentContainerStyle={{ padding: 16, gap: 16, paddingBottom: 120 }} keyboardShouldPersistTaps="handled">
      <T>On your computer, open lastseen, then <T style={{ fontWeight: "600" }}>More</T> and <T style={{ fontWeight: "600" }}>Your phone</T>. Follow the steps there until it shows a code.</T>
      {problem && <Note tone="crit">{problem}</Note>}
      <Card>
        {scanning ? <>
          <View style={styles.camera}>
            <CameraView style={StyleSheet.absoluteFill} facing="back" barcodeScannerSettings={{ barcodeTypes: ["qr"] }}
              onBarcodeScanned={({ data }) => {
                const link = readLink(data);
                if (link && readAddress(link.address)) void go(link.address, link.code);
                else setProblem("That's a code, but not lastseen's pairing code.");
              }} />
          </View>
          <Button label="Stop" onPress={() => setScanning(false)} />
        </> : <Button kind="main" icon="camera" label="Scan the code" busy={busy} onPress={() => void scan()} />}
      </Card>
      <Card>
        <T kind="head">Or type it</T>
        <Field label="Address" value={address} onChangeText={setAddress} autoCapitalize="none" autoCorrect={false} keyboardType="url" placeholder="https://my-computer.tail1234.ts.net" />
        <Field label="Code" value={code} onChangeText={setCode} autoCapitalize="characters" autoCorrect={false} placeholder="ABCD-EFGH" />
        <Button label="Pair" busy={busy} onPress={typed} />
      </Card>
    </ScrollView>
  );
}

const styles = StyleSheet.create({ camera: { height: 320, borderRadius: 10, overflow: "hidden" } });

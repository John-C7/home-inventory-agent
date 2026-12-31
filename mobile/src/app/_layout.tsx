import { IBMPlexSansCondensed_600SemiBold } from "@expo-google-fonts/ibm-plex-sans-condensed/600SemiBold";
import { useFonts } from "expo-font";
import { Redirect, Stack, useSegments } from "expo-router";
import { StatusBar } from "expo-status-bar";
import { View } from "react-native";
import { SafeAreaProvider } from "react-native-safe-area-context";
import { Button, LABEL, T, ToastBar } from "../ui/parts";
import { phone, PhoneProvider, usePhone } from "../ui/phone";
import { useTheme } from "../ui/theme";

export default function Layout() {
  return <SafeAreaProvider><PhoneProvider><Screens /></PhoneProvider></SafeAreaProvider>;
}

function Screens() {
  const t = useTheme(), s = usePhone(), [first] = useSegments(), [fonts, noFonts] = useFonts({ [LABEL]: IBMPlexSansCondensed_600SemiBold });
  if (!s.ready || !(fonts || noFonts)) return (
    <View style={{ flex: 1, backgroundColor: t.paper, justifyContent: "center", padding: 24, gap: 16 }}>
      {s.problem ? <><T>{s.problem}</T><Button label="Try again" onPress={() => void phone.open().then(() => phone.sync(), () => undefined)} /></> : null}
    </View>
  );
  return (
    <View style={{ flex: 1, backgroundColor: t.paper }}>
      <StatusBar style={t.dark ? "light" : "dark"} />
      <Stack screenOptions={{
        headerStyle: { backgroundColor: t.surface }, headerTintColor: t.ink, headerShadowVisible: false, headerTitleStyle: { fontFamily: LABEL, fontSize: 20 },
        contentStyle: { backgroundColor: t.paper }, headerBackButtonDisplayMode: "minimal",
      }}>
        <Stack.Screen name="(tabs)" options={{ headerShown: false, title: "lastseen" }} />
        <Stack.Screen name="start" options={{ headerShown: false }} />
        <Stack.Screen name="item/[id]" options={{ title: "" }} />
        <Stack.Screen name="collection/[id]" options={{ title: "" }} />
        <Stack.Screen name="place/[id]" options={{ title: "" }} />
        <Stack.Screen name="put" options={{ title: "Where is it?", presentation: "modal" }} />
        <Stack.Screen name="add" options={{ title: "Add a thing", presentation: "modal" }} />
        <Stack.Screen name="pair" options={{ title: "Use with a computer" }} />
      </Stack>
      {!s.computer && !s.copy && first !== "pair" && first !== "start" && <Redirect href="/start" />}
      <ToastBar />
    </View>
  );
}

import { Tabs } from "expo-router/js-tabs";
import { useSafeAreaInsets } from "react-native-safe-area-context";
import { Icon, type IconName, LABEL } from "../../ui/parts";
import { usePhone } from "../../ui/phone";
import { useTheme } from "../../ui/theme";

/** The four places to be: find a thing, look at what you have, look at where things are, and this phone itself. */
export default function TabsLayout() {
  const t = useTheme(), { bottom } = useSafeAreaInsets(), s = usePhone(), needsYou = s.unpaired || s.ops.some((o) => o.state === "refused");
  const icon = (name: IconName) => ({ focused }: { focused: boolean }) => <Icon name={name} colour={focused ? "accent-ink" : "ink-2"} />;
  return (
    <Tabs screenOptions={{
      headerStyle: { backgroundColor: t.paper }, headerTintColor: t.ink, headerShadowVisible: false, headerTitleAlign: "left", headerTitleStyle: { fontFamily: LABEL, fontSize: 28 },
      sceneStyle: { backgroundColor: t.paper }, tabBarStyle: { backgroundColor: t.surface, borderTopColor: t.line, height: 64 + bottom, paddingTop: 6 },
      tabBarActiveTintColor: t["accent-ink"], tabBarInactiveTintColor: t["ink-2"], tabBarLabelStyle: { fontSize: 12, fontWeight: "600" },
    }}>
      <Tabs.Screen name="index" options={{ title: "lastseen", tabBarLabel: "Find", tabBarIcon: icon("search") }} />
      <Tabs.Screen name="catalog" options={{ title: "Catalog", tabBarIcon: icon("catalog") }} />
      <Tabs.Screen name="places" options={{ title: "Places", tabBarIcon: icon("home") }} />
      <Tabs.Screen name="this-phone" options={{ title: "This phone", tabBarIcon: icon("phone"), tabBarBadge: needsYou ? "!" : undefined, tabBarBadgeStyle: { backgroundColor: t["crit-soft"], color: t["crit-ink"] } }} />
    </Tabs>
  );
}

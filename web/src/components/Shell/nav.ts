import type { IconName } from "../ui/Icon";

export interface NavLink { hash: string; label: string; icon: IconName }

/** The menu down the side of a computer (spec 063): every page is one click away, in three groups. */
export const NAV: { id: string; label: string | null; links: NavLink[] }[] = [
  { id: "main", label: null, links: [
    { hash: "#/", label: "Find", icon: "search" },
    { hash: "#/today", label: "Today", icon: "today" },
    { hash: "#/catalog", label: "Catalog", icon: "catalog" },
    { hash: "#/items", label: "All things", icon: "box" },
    { hash: "#/places", label: "Places", icon: "home" },
    { hash: "#/map", label: "Map", icon: "map" },
  ] },
  { id: "plan", label: "Keep in order", links: [
    { hash: "#/organise", label: "Organise", icon: "sparkle" },
    { hash: "#/lists", label: "Lists", icon: "list" },
    { hash: "#/events", label: "Events", icon: "event" },
    { hash: "#/categories", label: "Categories", icon: "tag" },
    { hash: "#/labels", label: "Labels", icon: "tag" },
  ] },
  { id: "records", label: "Records and devices", links: [
    { hash: "#/history", label: "History", icon: "history" },
    { hash: "#/report", label: "Contents report", icon: "copy" },
    { hash: "#/assistant", label: "AI Agent", icon: "chat" },
    { hash: "#/phone", label: "Your phone", icon: "phone" },
    { hash: "#/settings", label: "Settings", icon: "gear" },
    { hash: "#/start", label: "Get started", icon: "flag" },
  ] },
];

/** The pages a phone's bottom bar has no room for, behind More. */
const ON_THE_BAR = ["#/", "#/catalog", "#/items"];
export const MORE_ON_PHONE: NavLink[] = NAV.flatMap((g) => g.links).filter((n) => !ON_THE_BAR.includes(n.hash));

/** Which menu entry a route belongs to: an item page is under Items, a place under Places. */
export function activeHash(path: string): string {
  if (["#/wardrobe", "#/shoes", "#/desk"].includes(path)) return "#/catalog";
  if (path.startsWith("#/item/")) return "#/items";
  if (path.startsWith("#/place/") || path.startsWith("#/places/")) return "#/places";
  if (path.startsWith("#/lost/")) return "#/";           // lost mode is part of Find (spec 033)
  return path;
}

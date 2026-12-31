import type { IconName } from "../ui/Icon";

export interface NavLink { hash: string; label: string; icon: IconName }

/** Desktop: core inventory pages in the bar, secondary & graphics views under More ▾.
 * Phones: Find, Catalog, Log, All things, More. */
export const EVERYDAY: NavLink[] = [
  { hash: "#/", label: "Find", icon: "search" },
  { hash: "#/catalog", label: "Catalog", icon: "catalog" },
  { hash: "#/items", label: "All things", icon: "box" },
  { hash: "#/places", label: "Places", icon: "home" },
  { hash: "#/organise", label: "Organise", icon: "sparkle" },
  { hash: "#/today", label: "Today", icon: "today" },
  { hash: "#/assistant", label: "AI Agent", icon: "chat" },
];

export const CATALOGUE: NavLink[] = [
  { hash: "#/lists", label: "Lists", icon: "list" },
  { hash: "#/events", label: "Events", icon: "event" },
  { hash: "#/categories", label: "Categories", icon: "tag" },
  { hash: "#/history", label: "History", icon: "history" },
  { hash: "#/map", label: "Map", icon: "map" },
  { hash: "#/labels", label: "Labels", icon: "tag" },
  { hash: "#/report", label: "Contents report", icon: "copy" },
  { hash: "#/phone", label: "Your phone", icon: "phone" },
  { hash: "#/settings", label: "Settings", icon: "gear" },
  { hash: "#/start", label: "Get started", icon: "flag" },
];

/** The pages behind More on a phone. */
export const MORE_ON_PHONE: NavLink[] = [
  ...EVERYDAY.filter((n) => ["#/today", "#/places", "#/organise", "#/assistant"].includes(n.hash)),
  ...CATALOGUE,
];

/** Which menu entry a route belongs to: an item page is under Items, a place under Places. */
export function activeHash(path: string): string {
  if (["#/wardrobe", "#/shoes", "#/desk"].includes(path)) return "#/catalog";
  if (path.startsWith("#/item/")) return "#/items";
  if (path.startsWith("#/place/") || path.startsWith("#/places/")) return "#/places";
  if (path.startsWith("#/lost/")) return "#/";           // lost mode is part of Find (spec 033)
  return path;
}

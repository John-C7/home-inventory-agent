import { ART_KINDS, type Art, garmentArt, garmentKind } from "./garmentArt";

/** Flat drawings of everything that isn't clothing (spec 062), in the same hand as garmentArt.ts: one closed shape in the
 * thing's own colour, a darker part, a few lines. 100 × 100 units. */
const THINGS = {
  laptop: { body: "M20 20 H80 C83 20 85 22 85 25 V64 H94 V69 C94 73 91 76 87 76 H13 C9 76 6 73 6 69 V64 H15 V25 C15 22 17 20 20 20 Z",
    seams: "M22 27 H78 V64 H22 Z M42 64 C42 67 44 68 46 68 H54 C56 68 58 67 58 64",
    shade: "M22 27 H78 V64 H22 Z" },
  monitor: { body: "M10 16 H90 C93 16 95 18 95 21 V67 C95 70 93 72 90 72 H57 L59 82 H70 C73 82 74 84 74 88 H26 C26 84 27 82 30 82 H41 L43 72 H10 C7 72 5 70 5 67 V21 C5 18 7 16 10 16 Z",
    seams: "M11 22 H89 V62 H11 Z M50 67 H50.1",
    shade: "M11 22 H89 V62 H11 Z" },
  keyboard: { body: "M9 34 H91 C94 34 96 36 96 39 V65 C96 68 94 70 91 70 H9 C6 70 4 68 4 65 V39 C4 36 6 34 9 34 Z",
    seams: "M12 43 H88 M12 52 H88 M28 61 H72 M20 39 V56 M30 39 V56 M40 39 V56 M50 39 V56 M60 39 V56 M70 39 V56 M80 39 V56" },
  mouse: { body: "M50 12 C68 12 76 26 76 44 V58 C76 76 66 88 50 88 C34 88 24 76 24 58 V44 C24 26 32 12 50 12 Z",
    seams: "M24 46 H76 M50 12 V46 M50 24 V34",
    shade: "M46 22 H54 V36 H46 Z" },
  headphones: { body: "M50 12 C74 12 90 30 90 54 V74 C90 82 85 87 78 87 H72 C69 87 67 85 67 82 V60 C67 57 69 55 72 55 H79 C79 36 67 23 50 23 C33 23 21 36 21 55 H28 C31 55 33 57 33 60 V82 C33 85 31 87 28 87 H22 C15 87 10 82 10 74 V54 C10 30 26 12 50 12 Z",
    seams: "M24 62 V80 M76 62 V80",
    shade: "M67 60 C67 57 69 55 72 55 H79 C86 55 90 58 90 62 V74 C90 82 85 87 78 87 H72 C69 87 67 85 67 82 Z M33 60 C33 57 31 55 28 55 H21 C14 55 10 58 10 62 V74 C10 82 15 87 22 87 H28 C31 87 33 85 33 82 Z" },
  earbuds: { body: "M28 14 C38 14 45 21 45 31 C45 38 42 43 37 46 V78 C37 82 34 85 31 85 C28 85 25 82 25 78 V48 C17 47 12 40 12 31 C12 21 19 14 28 14 Z M72 14 C81 14 88 21 88 31 C88 40 83 47 75 48 V78 C75 82 72 85 69 85 C66 85 63 82 63 78 V46 C58 43 55 38 55 31 C55 21 62 14 72 14 Z",
    seams: "M20 28 C22 23 27 21 31 23 M80 28 C78 23 73 21 69 23 M25 74 H37 M63 74 H75" },
  charger: { body: "M34 8 H40 V24 H60 V8 H66 V24 H70 C75 24 78 27 78 32 V74 C78 82 73 87 65 87 H35 C27 87 22 82 22 74 V32 C22 27 25 24 30 24 H34 Z",
    seams: "M22 38 H78 M43 78 H57",
    shade: "M34 8 H40 V24 H34 Z M60 8 H66 V24 H60 Z" },
  cable: { body: "M20 10 H36 V30 H33 V52 C33 60 38 65 46 65 C54 65 59 60 59 52 V40 C59 30 65 24 73 24 C81 24 87 30 87 40 V70 H90 V90 H76 V70 H79 V40 C79 35 77 32 73 32 C69 32 67 35 67 40 V52 C67 65 58 73 46 73 C34 73 25 65 25 52 V30 H20 Z",
    seams: "M20 24 H36 M76 76 H90",
    shade: "M20 10 H36 V24 H20 Z M76 76 H90 V90 H76 Z" },
  powerbank: { body: "M34 8 H66 C71 8 74 11 74 16 V84 C74 89 71 92 66 92 H34 C29 92 26 89 26 84 V16 C26 11 29 8 34 8 Z",
    seams: "M42 15 H58 M42 82 H42.1 M48 82 H48.1 M54 82 H54.1 M60 82 H60.1 M52 36 L43 52 H57 L48 67" },
  lamp: { body: "M62 10 L88 36 C82 42 74 44 67 41 L60 48 L42 30 L49 23 C52 17 56 13 62 10 Z M44 32 L50 38 L30 58 L46 80 H60 C64 80 66 83 66 88 H20 C20 83 22 80 26 80 H37 L20 57 Z",
    seams: "M50 24 L68 42 M27 57 L31 61",
    shade: "M20 88 C20 83 22 80 26 80 H60 C64 80 66 83 66 88 Z" },
  notebook: { body: "M24 8 H76 C80 8 82 10 82 14 V86 C82 90 80 92 76 92 H24 C20 92 18 90 18 86 V14 C18 10 20 8 24 8 Z",
    seams: "M30 8 V92 M68 8 V92 M40 26 H60 V38 H40 Z",
    shade: "M18 14 C18 10 20 8 24 8 H30 V92 H24 C20 92 18 90 18 86 Z" },
  book: { body: "M20 12 C31 8 42 9 50 15 C58 9 69 8 80 12 L92 14 V84 L80 82 C69 79 58 80 50 87 C42 80 31 79 20 82 L8 84 V14 Z",
    seams: "M50 15 V87 M18 28 C27 26 35 26 42 30 M18 40 C27 38 35 38 42 42 M82 28 C73 26 65 26 58 30 M82 40 C73 38 65 38 58 42" },
  pen: { body: "M74 8 L92 26 L40 78 L16 90 C12 92 9 89 10 85 L22 60 Z",
    seams: "M66 16 L84 34 M22 60 L40 78 M12 88 L26 74",
    shade: "M74 8 L92 26 L84 34 L66 16 Z M22 60 L40 78 L16 90 C12 92 9 89 10 85 Z" },
  mug: { body: "M16 22 H70 V32 H78 C88 32 94 39 94 49 C94 61 86 69 72 69 H69 C67 78 62 84 54 84 H32 C22 84 16 76 16 66 Z M70 41 V60 H73 C81 60 85 56 85 49 C85 44 82 41 78 41 Z",
    seams: "M16 32 H70 M26 42 V64",
    shade: "M16 22 H70 V32 H16 Z" },
  phone: { body: "M34 6 H66 C71 6 74 9 74 14 V86 C74 91 71 94 66 94 H34 C29 94 26 91 26 86 V14 C26 9 29 6 34 6 Z",
    seams: "M31 15 H69 V82 H31 Z M45 88 H55 M46 10.5 H54",
    shade: "M31 15 H69 V82 H31 Z" },
  tablet: { body: "M22 6 H78 C83 6 86 9 86 14 V86 C86 91 83 94 78 94 H22 C17 94 14 91 14 86 V14 C14 9 17 6 22 6 Z",
    seams: "M20 13 H80 V84 H20 Z M46 89 H54",
    shade: "M20 13 H80 V84 H20 Z" },
  speaker: { body: "M32 6 H68 C74 6 78 10 78 16 V84 C78 90 74 94 68 94 H32 C26 94 22 90 22 84 V16 C22 10 26 6 32 6 Z",
    seams: "M50 46 C61 46 69 54 69 64 C69 74 61 82 50 82 C39 82 31 74 31 64 C31 54 39 46 50 46 Z M50 57 C54 57 57 60 57 64 C57 68 54 71 50 71 C46 71 43 68 43 64 C43 60 46 57 50 57 Z M50 17 C55 17 59 21 59 26 C59 31 55 35 50 35 C45 35 41 31 41 26 C41 21 45 17 50 17 Z",
    shade: "M50 46 C61 46 69 54 69 64 C69 74 61 82 50 82 C39 82 31 74 31 64 C31 54 39 46 50 46 Z M50 17 C55 17 59 21 59 26 C59 31 55 35 50 35 C45 35 41 31 41 26 C41 21 45 17 50 17 Z" },
  camera: { body: "M30 24 H37 L42 14 H60 L65 24 H88 C92 24 95 27 95 31 V78 C95 82 92 85 88 85 H12 C8 85 5 82 5 78 V31 C5 27 8 24 12 24 Z",
    seams: "M50 36 C60 36 68 44 68 54 C68 64 60 72 50 72 C40 72 32 64 32 54 C32 44 40 36 50 36 Z M50 45 C55 45 59 49 59 54 C59 59 55 63 50 63 C45 63 41 59 41 54 C41 49 45 45 50 45 Z M80 34 H86",
    shade: "M50 36 C60 36 68 44 68 54 C68 64 60 72 50 72 C40 72 32 64 32 54 C32 44 40 36 50 36 Z" },
  bottle: { body: "M40 5 H60 V17 C68 21 72 27 72 36 V86 C72 91 69 94 64 94 H36 C31 94 28 91 28 86 V36 C28 27 32 21 40 17 Z",
    seams: "M40 17 H60 M28 42 H72 M28 74 H72",
    shade: "M40 5 H60 V17 H40 Z" },
  glasses: { body: "M8 38 L20 34 H36 C43 34 47 38 47 44 H53 C53 38 57 34 64 34 H80 L92 38 V46 L88 48 C88 62 82 70 72 70 C61 70 54 62 53 51 H47 C46 62 39 70 28 70 C18 70 12 62 12 48 L8 46 Z M20 42 C20 55 23 62 29 62 C36 62 39 55 39 47 C39 43 38 42 35 42 Z M80 42 C80 55 77 62 71 62 C64 62 61 55 61 47 C61 43 62 42 65 42 Z" },
  keys: { body: "M34 12 C48 12 58 22 58 35 C58 39 57 43 55 46 L90 81 V92 H77 V84 H69 V76 H61 L45 56 C42 58 38 59 34 59 C20 59 10 49 10 35 C10 22 20 12 34 12 Z M30 24 C25 24 21 28 21 33 C21 38 25 42 30 42 C35 42 39 38 39 33 C39 28 35 24 30 24 Z",
    seams: "M52 50 L84 82" },
  wallet: { body: "M14 22 H82 C87 22 90 25 90 30 V40 H93 V62 H90 V74 C90 79 87 82 82 82 H14 C10 82 7 79 7 75 V29 C7 25 10 22 14 22 Z",
    seams: "M12 30 H84 M93 40 H72 C66 40 62 45 62 51 C62 57 66 62 72 62 H93 M74 51 H74.1",
    shade: "M93 40 H72 C66 40 62 45 62 51 C62 57 66 62 72 62 H93 Z" },
  card: { body: "M12 22 H88 C92 22 95 25 95 29 V71 C95 75 92 78 88 78 H12 C8 78 5 75 5 71 V29 C5 25 8 22 12 22 Z",
    seams: "M14 60 H40 M14 68 H30 M74 66 H86",
    shade: "M5 34 H95 V46 H5 Z" },
  passport: { body: "M24 6 H76 C80 6 83 9 83 13 V87 C83 91 80 94 76 94 H24 C20 94 17 91 17 87 V13 C17 9 20 6 24 6 Z",
    seams: "M50 26 C60 26 67 33 67 43 C67 53 60 60 50 60 C40 60 33 53 33 43 C33 33 40 26 50 26 Z M33 43 H67 M50 26 C42 34 42 52 50 60 C58 52 58 34 50 26 M36 74 H64 M42 82 H58" },
  bag: { body: "M36 20 C36 10 42 5 50 5 C58 5 64 10 64 20 C76 22 82 30 82 42 V84 C82 90 79 93 73 93 H27 C21 93 18 90 18 84 V42 C18 30 24 22 36 20 Z M42 19 H58 C58 14 55 11 50 11 C45 11 42 14 42 19 Z",
    seams: "M28 58 H72 V84 H28 Z M28 66 H72 M34 34 H66 M46 66 V72 H54 V66",
    shade: "M28 58 H72 V84 H28 Z" },
  umbrella: { body: "M47 8 H53 V13 C76 14 92 30 94 52 C88 46 80 46 74 52 C69 46 61 45 53 49 V80 C53 89 47 95 39 95 C31 95 26 89 26 82 H32 C32 86 35 89 39 89 C44 89 47 86 47 80 V49 C39 45 31 46 26 52 C20 46 12 46 6 52 C8 30 24 14 47 13 Z",
    seams: "M50 13 C36 22 28 36 26 52 M50 13 C64 22 72 36 74 52" },
  screwdriver: { body: "M70 6 L94 30 L70 54 C66 58 60 58 57 55 L54 58 L28 84 L20 92 L8 80 L16 72 L42 46 L45 43 C42 40 42 34 46 30 Z",
    seams: "M62 22 L78 38 M54 30 L70 46 M42 46 L54 58",
    shade: "M42 46 L54 58 L20 92 L8 80 Z" },
  racket: { body: "M64 5 C80 4 94 18 94 34 C94 52 78 66 61 66 C54 66 49 64 45 61 L40 68 L44 72 L22 94 L8 80 L30 58 L34 62 L40 56 C36 52 35 46 35 40 C35 22 48 6 64 5 Z",
    seams: "M46 28 L74 58 M54 16 L86 48 M68 10 L90 30 M44 46 L78 10 M54 58 L90 22 M70 62 L92 40 M30 58 L44 72",
    shade: "M30 58 L44 72 L22 94 L8 80 Z" },
  ball: { body: "M50 10 C72 10 90 28 90 50 C90 72 72 90 50 90 C28 90 10 72 10 50 C10 28 28 10 50 10 Z",
    seams: "M22 22 C38 36 38 64 22 78 M78 22 C62 36 62 64 78 78" },
  plant: { body: "M52 58 V64 H74 L69 92 H31 L26 64 H48 V58 C34 58 24 50 20 36 C32 34 42 38 48 46 C46 30 52 16 64 7 C72 20 71 34 60 46 C66 41 74 39 82 41 C78 52 68 58 52 58 Z",
    seams: "M50 62 C50 44 54 28 63 14 M27 70 H73 M48 56 C42 48 34 42 25 39",
    shade: "M26 64 H74 L69 92 H31 Z" },
  box: { body: "M50 8 L90 26 V72 L50 92 L10 72 V26 Z",
    seams: "M10 26 L50 45 L90 26 M50 45 V92 M30 17 L70 36 V48",
    shade: "M10 26 L50 45 V92 L10 72 Z" },
} satisfies Record<string, Art>;
export type ThingKind = keyof typeof THINGS;
export const THING_KINDS = Object.keys(THINGS) as ThingKind[];

/** What a thing's name calls it, most specific first. */
const WORDS: [RegExp, ThingKind][] = [
  [/\b(power ?banks?|battery pack)\b/, "powerbank"], [/\b(cables?|cords?|hdmi|lightning|extension leads?)\b/, "cable"], [/\b(chargers?|adapters?|plugs?|dongles?|hubs?|docks?)\b/, "charger"],
  [/\b(airpods|earbuds?|earphones|buds)\b/, "earbuds"], [/\b(headphones?|headset)\b/, "headphones"], [/\b(speakers?|soundbar)\b/, "speaker"],
  [/\b(laptops?|macbook|chromebook|thinkpad)\b/, "laptop"], [/\b(monitors?|screens?|displays?|tv|television)\b/, "monitor"], [/\bkeyboards?\b/, "keyboard"], [/\b(mouse|mice|trackball)\b/, "mouse"],
  [/\b(webcams?|cameras?|gopro)\b/, "camera"], [/\b(ipad|tablets?|kindle|e-?reader|trackpad)\b/, "tablet"], [/\b((?:smart|i)?phones?|pixel)\b/, "phone"],
  [/\b(lamps?|lantern|torch|flashlight|desk light)\b/, "lamp"], [/\b(notebooks?|diary|planner|journal|folders?|binder)\b/, "notebook"], [/\b(passports?)\b/, "passport"], [/\bbooks?\b/, "book"],
  [/\b(pens?|pencils?|markers?|highlighters?|stylus|brush)\b/, "pen"], [/\b(mugs?|cups?|tumbler)\b/, "mug"], [/\b(bottles?|flasks?|thermos|perfume)\b/, "bottle"],
  [/\b(glasses|sunglasses|spectacles|shades|goggles)\b/, "glasses"], [/\b(cards?|badge|licen[cs]e|visa)\b/, "card"], [/\b(keys?|fob)\b/, "keys"], [/\b(wallets?|purse)\b/, "wallet"],
  [/\b(bags?|backpacks?|tote|suitcase|duffel|pouch|rucksack)\b/, "bag"], [/\bumbrellas?\b/, "umbrella"], [/\b(screwdrivers?|hammers?|drills?|pliers|wrench|tools?)\b/, "screwdriver"],
  [/\b(rackets?|racquets?|paddles?)\b/, "racket"], [/\bballs?\b/, "ball"], [/\b(plants?|succulent|cactus)\b/, "plant"],
];
const BY_CATEGORY: Record<string, ThingKind> = {
  "chargers-cables": "charger", audio: "headphones", computing: "laptop", electronics: "charger", eyewear: "glasses", "wallets-cards": "wallet", bags: "bag",
  "keys-access": "keys", documents: "passport", tools: "screwdriver", stationery: "pen", kitchen: "mug", sports: "ball", "personal-care": "bottle",
};

/** The drawing for any thing: clothes from garmentArt, the rest from here. Nothing fits: a box. */
export function artFor(name: string, category?: string | null, garment?: boolean): { kind: string; art: Art } {
  const cloth = garmentKind(name, category);
  if (garment) return { kind: cloth ?? "hanger", art: garmentArt(cloth ?? "hanger") };
  if (/\b(watch|watches|smartwatch)\b/i.test(name)) return { kind: "watch", art: garmentArt("watch") };
  const text = name.toLowerCase(), named = WORDS.find(([re]) => re.test(text))?.[1];
  if (named) return { kind: named, art: THINGS[named] };
  if (cloth && garment === undefined) return { kind: cloth, art: garmentArt(cloth) };
  const kind = BY_CATEGORY[category ?? ""] ?? "box";
  return { kind, art: THINGS[kind] };
}
export const allArt = (): Record<string, Art> => ({ ...Object.fromEntries(ART_KINDS.map((k) => [k, garmentArt(k)])), ...THINGS });

/** Flat drawings of clothes (spec 053), for garments without a picture yet. One closed shape in the garment's own colour
 * and a few seam lines: enough to tell a polo from a hoodie, and nothing a slow computer notices. 100 × 100 units. */
export interface Art { body: string; seams?: string; /** parts filled a little darker: a sole, a waistband */ shade?: string }

const ART = {
  tee: { body: "M36 15 L15 26 L8 45 L23 50 L27 43 V87 H73 V43 L77 50 L92 45 L85 26 L64 15 C61 23 39 23 36 15 Z",
    seams: "M36 15 C39 27 61 27 64 15 M27 43 L29 32 M73 43 L71 32" },
  polo: { body: "M36 15 L15 26 L8 45 L23 50 L27 43 V87 H73 V43 L77 50 L92 45 L85 26 L64 15 L60 12 H40 Z",
    seams: "M36 15 L43 28 L50 20 L57 28 L64 15 M50 20 V40 M27 43 L29 32 M73 43 L71 32", shade: "M36 15 L43 28 L50 20 L57 28 L64 15 L60 12 H40 Z" },
  shirt: { body: "M37 13 L18 21 L7 74 L19 77 L28 45 V88 H72 V45 L81 77 L93 74 L82 21 L63 13 L59 10 H41 Z",
    seams: "M37 13 L42 27 L50 19 L58 27 L63 13 M50 19 V88 M28 45 L30 32 M72 45 L70 32 M57 42 H66 V52 H57 Z", shade: "M37 13 L42 27 L50 19 L58 27 L63 13 L59 10 H41 Z" },
  sweater: { body: "M37 14 L19 22 L7 75 L20 79 L28 46 V86 H72 V46 L80 79 L93 75 L81 22 L63 14 C60 21 40 21 37 14 Z",
    seams: "M37 14 C39 25 61 25 64 14 M28 80 H72 M9 69 L22 73 M91 69 L78 73 M28 46 L30 33 M72 46 L70 33" },
  hoodie: { body: "M35 20 C33 6 67 6 65 20 L82 26 L93 77 L80 81 L72 50 V87 H28 V50 L20 81 L7 77 L18 26 Z",
    seams: "M35 20 C40 33 60 33 65 20 M45 28 V42 M55 28 V42 M36 80 L40 62 H60 L64 80 M28 50 L30 36 M72 50 L70 36", shade: "M40 20 C40 12 60 12 60 20 C57 28 43 28 40 20 Z" },
  tank: { body: "M35 12 H43 C43 30 57 30 57 12 H65 C64 30 68 37 74 40 V88 H26 V40 C32 37 36 30 35 12 Z", seams: "M31 82 H69" },
  kurta: { body: "M37 9 L20 16 L9 60 L21 63 L29 38 L25 93 H75 L71 38 L79 63 L91 60 L80 16 L63 9 C60 15 40 15 37 9 Z",
    seams: "M37 9 C40 19 60 19 63 9 M50 16 V44 M46 44 H54 M29 38 L31 27 M71 38 L69 27 M31 93 L33 72 M69 93 L67 72" },
  jacket: { body: "M37 13 L18 21 L7 74 L20 78 L28 47 V87 H72 V47 L80 78 L93 74 L82 21 L63 13 L59 8 H41 Z",
    seams: "M50 21 V87 M28 81 H72 M33 60 L41 56 M67 60 L59 56 M28 47 L30 33 M72 47 L70 33", shade: "M37 13 L40 21 H60 L63 13 L59 8 H41 Z" },
  blazer: { body: "M38 11 L19 19 L9 74 L21 77 L28 46 L25 88 H75 L72 46 L79 77 L91 74 L81 19 L62 11 L50 16 Z",
    seams: "M38 11 L34 27 L41 30 L38 34 L50 58 L62 34 L59 30 L66 27 L62 11 M50 58 V88 M31 66 H42 M58 66 H69 M28 46 L30 32 M72 46 L70 32", shade: "M38 11 L50 58 L62 11 L50 16 Z" },
  coat: { body: "M38 7 L20 14 L10 62 L22 65 L29 40 L24 94 H76 L71 40 L78 65 L90 62 L80 14 L62 7 L50 11 Z",
    seams: "M38 7 L35 21 L50 44 L65 21 L62 7 M50 44 V94 M31 60 L40 57 M69 60 L60 57 M29 40 L31 27 M71 40 L69 27", shade: "M38 7 L50 44 L62 7 L50 11 Z" },
  trousers: { body: "M31 8 H69 L77 93 H57 L50 38 L43 93 H23 Z", seams: "M30 15 H70 M50 15 V38 M34 15 C34 23 31 26 28 27 M66 15 C66 23 69 26 72 27", shade: "M31 8 H69 L69.7 15 H30.3 Z" },
  shorts: { body: "M27 22 H73 L83 74 H55 L50 50 L45 74 H17 Z", seams: "M25 30 H75 M50 30 V50 M32 30 C32 38 28 41 23 42 M68 30 C68 38 72 41 77 42", shade: "M27 22 H73 L74.5 30 H25.5 Z" },
  skirt: { body: "M34 14 H66 L84 84 C62 91 38 91 16 84 Z", seams: "M32 22 H68 M42 22 L34 87 M58 22 L66 87", shade: "M34 14 H66 L68 22 H32 Z" },
  dress: { body: "M37 8 H43 C43 20 57 20 57 8 H63 C62 22 66 28 70 31 L64 46 L82 90 C62 96 38 96 18 90 L36 46 L30 31 C34 28 38 22 37 8 Z", seams: "M36 46 H64 M44 46 L36 92 M56 46 L64 92" },
  sneaker: { body: "M9 36 C16 40 26 39 32 32 C41 44 53 52 72 55 C86 57 93 62 93 72 V77 H7 V52 C7 46 8 41 9 36 Z",
    seams: "M36 37 L31 44 M43 43 L38 50 M50 47 L46 55 M72 55 C68 60 67 65 68 70", shade: "M7 70 H93 V77 C93 80 91 82 88 82 H12 C9 82 7 80 7 77 Z" },
  boot: { body: "M24 11 H56 V48 C64 54 78 54 87 62 C91 66 92 71 92 85 H58 L55 82 H44 V88 H22 L23 77 C25 56 26 34 24 11 Z",
    seams: "M24 19 H56 M46 27 H56 M47 35 H56 M48 43 H56 M56 48 C52 54 46 58 38 59", shade: "M23 77 H92 V85 H58 L55 82 H44 V88 H22 Z" },
  sandal: { body: "M12 64 C22 58 34 60 46 64 C60 68 76 66 88 66 C93 66 94 74 89 76 H14 C8 76 7 67 12 64 Z", seams: "M22 61 C26 40 46 40 50 65 M58 66 C62 50 78 50 82 66", shade: "M9 71 H92 C92 74 91 76 89 76 H14 C10 76 8 74 9 71 Z" },
  heel: { body: "M12 30 C20 27 26 34 34 44 C46 58 62 66 84 69 C91 70 93 76 90 79 H62 C46 77 34 66 25 57 L23 84 H17 C18 64 11 48 12 30 Z", seams: "M34 44 C31 50 28 54 25 57" },
  cap: { body: "M17 60 C15 31 36 20 52 21 C71 22 82 39 81 57 C90 60 95 65 95 71 C78 66 50 66 17 60 Z", seams: "M52 21 C46 34 44 48 45 62 M81 57 C66 55 40 56 17 60" },
  beanie: { body: "M18 66 C15 28 34 15 50 15 C66 15 85 28 82 66 V82 H18 Z", seams: "M34 22 C30 36 30 50 31 65 M50 15 V65 M66 22 C70 36 70 50 69 65", shade: "M16 65 H84 V83 H16 Z" },
  scarf: { body: "M30 16 C42 8 58 8 70 16 L66 34 C62 40 60 42 58 44 L66 88 H46 L42 52 L36 78 H20 L32 42 C28 34 28 24 30 16 Z", seams: "M34 30 C44 38 56 38 66 30 M48 82 H65 M22 72 H37" },
  gloves: { body: "M30 90 V62 L14 48 C10 43 17 37 22 41 L32 49 V22 C32 15 41 15 41 22 V16 C41 9 50 9 50 16 V19 C50 13 59 13 59 20 V26 C59 20 68 20 68 27 V60 C68 70 64 74 64 90 Z", seams: "M41 22 V44 M50 19 V44 M59 26 V45 M30 80 H64" },
  socks: { body: "M38 9 H68 V50 C68 60 60 64 50 71 L36 82 C26 90 12 80 19 68 L38 50 Z", seams: "M38 18 H68 M38 50 C46 50 52 56 51 70 M25 62 C32 64 36 72 34 83", shade: "M38 9 H68 V18 H38 Z" },
  tie: { body: "M42 8 H58 L55 22 L64 74 L50 93 L36 74 L45 22 Z", seams: "M45 22 H55 M42 46 L60 58 M39 60 L62 73" },
  belt: { body: "M8 42 H92 V58 H8 Z", seams: "M66 50 H67 M74 50 H75 M82 50 H83", shade: "M8 42 H26 V58 H8 Z M13 46 V54 H21 V46 Z" },
  saree: { body: "M34 10 H66 L70 34 L84 90 C62 95 38 95 16 90 L30 34 Z", seams: "M66 10 L30 44 M30 34 H70 M44 40 L36 92 M52 38 L50 93 M60 36 L64 92", shade: "M66 10 L30 44 L24 58 L70 24 Z" },
  watch: { body: "M39 6 H61 L64 28 C78 36 78 64 64 72 L61 94 H39 L36 72 C22 64 22 36 36 28 Z", seams: "M50 30 C76 30 76 70 50 70 C24 70 24 30 50 30 M50 38 V50 L58 55 M43 14 H57 M43 86 H57", shade: "M39 6 H61 L64 28 H36 Z M36 72 H64 L61 94 H39 Z" },
  hanger: { body: "M50 34 L90 66 C94 70 91 75 86 75 H14 C9 75 6 70 10 66 Z M50 43 L22 67 H78 Z", seams: "M50 34 V28 C58 26 58 15 50 15 C45 15 42 18 42 22" },
} satisfies Record<string, Art>;
export type ArtKind = keyof typeof ART;
export const garmentArt = (kind: ArtKind): Art => ART[kind];
export const ART_KINDS = Object.keys(ART) as ArtKind[];

/** What a garment's name calls it, most specific first. */
const WORDS: [RegExp, ArtKind][] = [
  [/\bhood(ie|y|ed)\b/, "hoodie"], [/\bpolo\b/, "polo"], [/\b(tank|vest|sleeveless|camisole)\b/, "tank"], [/\b(kurtas?|kurtis?|sherwani|tunic)\b/, "kurta"],
  [/\b(sarees?|saris?|lehenga)\b/, "saree"], [/\b(blazers?|suits?|tuxedo|waistcoat)\b/, "blazer"], [/\b(raincoat|coats?|trench|overcoat|parka)\b/, "coat"],
  [/\b(jackets?|gilet|windbreaker|fleece|bomber|puffer|anorak)\b/, "jacket"], [/\b(sweaters?|sweatshirts?|jumpers?|cardigans?|pullover|turtleneck|thermal)\b/, "sweater"],
  [/\b(t-?shirts?|tees?)\b/, "tee"], [/\b(shorts|boxers|trunks|swimwear|underwear)\b/, "shorts"], [/\bskirts?\b/, "skirt"], [/\b(dress|gown|jumpsuit)\b/, "dress"],
  [/\b(jeans|trousers|chinos|pants|joggers|leggings|slacks|dhoti|pyjamas?|pajamas?)\b/, "trousers"], [/\bboots?\b/, "boot"],
  [/\b(sandals?|flip-?flops?|slippers?|sliders?|chappals?|crocs)\b/, "sandal"], [/\b(heels?|pumps|stilettos?)\b/, "heel"],
  [/\b(shoes?|sneakers?|trainers?|loafers?|oxfords|brogues)\b/, "sneaker"], [/\b(shirts?|blouses?|flannel)\b/, "shirt"],
  [/\b(caps?|hats?)\b/, "cap"], [/\bbeanies?\b/, "beanie"], [/\b(scarf|scarves|stole|dupatta|shawl)\b/, "scarf"], [/\b(gloves?|mittens?)\b/, "gloves"],
  [/\bsocks?\b/, "socks"], [/\b(watch|watches|smartwatch)\b/, "watch"], [/\bties?\b/, "tie"], [/\bbelts?\b/, "belt"], [/\btops?\b/, "tee"],
];
const BY_CATEGORY: Record<string, ArtKind> = { tops: "tee", bottoms: "trousers", outerwear: "jacket", footwear: "sneaker" };

/** What a garment's name, else its category, says to draw. Null: neither says. */
export function garmentKind(name: string, category?: string | null): ArtKind | null {
  const text = name.toLowerCase();
  return WORDS.find(([re]) => re.test(text))?.[1] ?? BY_CATEGORY[category ?? ""] ?? null;
}
/** Which drawing a garment gets. */
export const artFor = (name: string, category?: string | null): ArtKind => garmentKind(name, category) ?? "hanger";

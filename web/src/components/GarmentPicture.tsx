import { colourHex, isDark } from "../lib/closet";
import { artFor, garmentArt } from "../lib/garmentArt";

/** A garment as you'd see it on a shelf (spec 053): its cut-out, else its photo, else a drawing in its colour.
 * Decorative: its name is always written beside it. */
export function GarmentPicture({ item }: { item: { name: string; category: string; color: string; photo: string | null; picture?: string | null } }) {
  const src = item.picture ?? item.photo;
  if (src) {
    return <img className={item.picture ? "gp" : "gp gp-photo"} src={`/api/photos/${src}`} alt="" width={240} height={240} loading="lazy" decoding="async" />;
  }
  const kind = artFor(item.name, item.category);
  const art = garmentArt(kind);
  const hex = colourHex(item.color);
  const tone = !hex ? "plain" : isDark(hex) ? "dark" : "light";
  return (
    <svg className="gp gp-art" data-tone={tone} viewBox="0 0 100 100" aria-hidden="true" focusable="false">
      <path className="gp-body" fillRule="evenodd" d={art.body} style={hex ? { fill: hex } : undefined} />
      {"shade" in art && art.shade && <path className="gp-shade" fillRule="evenodd" d={art.shade} />}
      {art.seams && <path className={kind === "hanger" ? "gp-seams gp-hook" : "gp-seams"} d={art.seams} />}
    </svg>
  );
}

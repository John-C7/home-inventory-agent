/** Where a small menu opens (spec 031). Pure. */

/** The ⋯ menu's width in px (`.menu-wrap .menu`: 14rem) plus a margin. */
const MENU_PX = 14 * 16 + 16;

/** Which edge of its button a menu lines up with: the right edge when the menu fits to the left of it, else
 * the left edge when it fits to the right. A ⋯ near the left edge of a phone would otherwise push the menu off
 * the screen, and one near the right edge would make the page scroll sideways. */
export function menuSide(left: number, right: number, viewport: number, width = MENU_PX): "left" | "right" {
  if (right >= width) return "right";
  return viewport - left >= width ? "left" : "right";
}

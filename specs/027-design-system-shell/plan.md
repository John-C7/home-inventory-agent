# 027 plan: design system and app shell

| Piece | Where |
|---|---|
| Tokens: "linen and lamp" colours, each defined once with `light-dark()`; `data-theme` pins a side; type, space, radius, shadow, motion, z-index and control-height scales; aliases `--bg`/`--muted` for one iteration | `web/src/styles/tokens.css` |
| Layers `tokens, base, components, pages, utilities` (declared in tokens.css; files imported in that order from `main.tsx`) | `styles/base.css`, `components.css`, `pages.css`, `utilities.css` (old `styles.css` removed) |
| Touch layer: under `(pointer: coarse)` controls, chips, tabs and nav are 44 px, checkboxes 22 px, fields 16 px, icon and text buttons get a 44 px `::after` hit area | `tokens.css` (`--control-h`), `components.css` |
| One focus ring (`:where(…):focus-visible`, `--focus`, no radius change); reduced motion sets `--dur-*` to 0 and turns slides into fades | `base.css`, `components.css` |
| Components | `components/ui/{Button,Chip,Card,Dialog,Tabs,Combobox,EmptyState,Skeleton,Async,Icon}.tsx`, re-exported (with `PlaceSelect`, `LikelyBars`, `InlineAdd`, `Mono`, `HeatGrid`, `heatStep`) from `components/ui.tsx` |
| Toasts: the pure queue in `lib/toastQueue.ts`; `useToasts()` owns one timer; two live regions; hover/focus pause; Ctrl/⌘+Z runs the newest Undo | `components/Toasts.tsx`, `App.tsx` |
| `changed(message, {scopes, undo})`, `fail(error, retry?)`, `toast()`, `gitDetails`, `openAddItem(name?)` | `app-context.tsx`, `App.tsx` |
| Scoped refresh: `RefreshCtx` counters; `useApi(path, scopes | "all")` refetches only when one of its scopes is bumped | `lib/refresh.ts`, `api.ts`, every page |
| Shell: top bar (grouped menu + More ▾, palette button, Log, settings gear), bottom tab bar and More sheet under 860 px, health banner polling every 15 s while down | `components/Shell/{TopBar,TabBar,MoreSheet,SettingsPopover,HealthBanner,nav}.tsx` |
| Routing: `useRoute` (pages keyed by a navigation counter), scroll memory per history entry, focus on `main h1`, `setParam` (replaceState), `useTitle`, "Page not found" | `lib/route.ts`, `App.tsx` |
| Command palette and the shortcuts dialog; the pure `buildPaletteRows` and `matchShortcut` | `components/CommandPalette.tsx`, `lib/palette.ts`, `lib/shortcuts.ts` |
| Theme and "Show git details", stored per browser behind try/catch; an inline script in `index.html` applies a saved theme before the first paint | `lib/theme.ts`, `index.html` |
| 3D colours read through a probe element and repainted in place on a theme change; damping off under reduced motion | `components/House3D.tsx` |
| Unit tests for the pure helpers (vitest, dev only), each tagged with its scenario id as a string | `web/src/**/*.test.ts`; `make test` runs `npm --prefix web run test` |

## Decisions
- **Pages are keyed by a navigation counter, not by the hash.** A real navigation (a link, Back) remounts the
  page and resets its state; `setParam` (a tab, a filter, the search text) rewrites the address with
  `replaceState` and keeps what's on screen. Bookmarks and reloads land on the same tab.
- **Scroll memory is per history entry, not per hash.** Each entry gets an index in `history.state`, so two
  visits to `#/items` keep separate positions, and Back restores the one you left.
- **Undo only where the API can already reverse a write.** A use or a wear is retracted (DELETE `/api/uses/{id}`,
  an append-only retraction); an archive is reversed with `PATCH {archived: false}`. Sightings, checks, events
  and deletes of lists, routines and outfits wait for 028's retractions. Those deletes ask first in a
  `ConfirmDialog`, never `window.confirm`.
- **Display type is the system serif stack** (Iowan Old Style, Palatino, Georgia). It is offline-safe and adds
  no font dependency; Plex Sans and Plex Mono stay for the interface and for git.
- **The Log dialog gets the Combobox now** (item and place, grouped by category and room). 029 replaces its
  contents; the picker itself is what 029 builds on.
- **Git details are hidden on the item page, events and the Find feed unless "Show git details" is on.**
  The answer card's version row is left for 030, which redesigns the card.

## Deviations
- **Files.** `PromptDialog`/`ConfirmDialog` and `Sheet` live in `ui/Dialog.tsx`, `Segmented` and `TabPanel` in
  `ui/Tabs.tsx`, `Kbd` in `ui/Card.tsx`, and `Pill`/`Count` in `ui/Chip.tsx`, instead of one file each: they
  share their modal and focus code. A small vendored icon set (`ui/Icon.tsx`, inline SVG paths) replaces the
  × and arrow glyphs.
- **Utilities get their own file.** The plan put utilities in `base.css`. Lightning CSS (Vite's minifier)
  drops the `@layer` order statement and orders layers by first appearance, so utilities written in
  `base.css` would have ranked *below* components. `utilities.css` is imported last instead.
- **`light-dark()` ships transpiled.** Lightning CSS rewrites it to its `--lightningcss-light/dark` variable
  pair for older browsers; `data-theme` still pins the side because the override selectors are rewritten too.
- **The Log button is a round **+** below 1024 px, not only between 560 and 860 px.** Below 860 px the bottom tab
  bar has the big Log button and the top bar keeps the **+**; between 860 and 1023 px the grouped menu needs the
  room, so "Log a sighting" becomes its aria-label and tooltip there too.
- **Scenario ids in web tests.** `scripts/check-scenarios.sh` looks for the id in quotes (`"SC-027-01"`), so
  each test file declares `const SCENARIO = "SC-027-NN"` and uses it in its `describe`.
- **Combobox and route scenarios.** SC-027-11 to -13 (scoped refresh, the combobox filter, scroll memory) were
  added to the plan's ten because they are pure logic worth pinning down.
- **Floor plan keyboard access** (zones as buttons) is left for 031, which reworks the plan on phones.
- **Verification fixes (independent check).**
  - SC-027-08 is automated now: `styles/contrast.test.ts` reads `tokens.css` and checks 19 pairs in both
    themes, so it is no longer *(manual)*. It reads the file from disk because vitest blanks CSS imports.
  - Scopes widened where a count would go stale:
    - The Places tree (`/api/locations`) refreshes on `items` too, because its counts change when something moves.
    - The app-wide categories list refreshes on `items` too, because the Items sidebar and Categories show counts.
  - The Categories page got its own request through `<Async>`, so a failed load shows the error and Try again
    instead of an empty table.
  - The Log dialog shows an error with Try again when the item list fails, instead of "Loading your things…" forever.
  - The commit view and "Where was everything then?" on History got Try again.
  - A page that throws while rendering, or a 3D chunk that won't load, now shows "This page didn't open" with
    Try again inside the shell. Before, it blanked the whole app.
  - The health banner's callback is stable. Before, every render of the shell restarted its 15-second timer and
    its listeners.

### QA walk (3 Oct, the sample home at 1280 and 375 px, light and dark)
- Native file inputs (the photo field in Log where something is) get a styled `::file-selector-button` instead of the browser's grey one.
- Touch: standalone links (`a.link`, `a.small`: "All history →", "Events", "See its things") get the same 44 px hit area as `.link-btn`; segmented options are at least 44 px wide ("3D" was 42); the category bars on Find, Today and Wardrobe are 44 px rows under `(pointer: coarse)` instead of 21 px links 8 px apart.
- On phones a dialog's Cancel and main button share the sticky row, and the "why it's disabled" hint goes on its own line under them (it used to push Cancel onto a row of its own).

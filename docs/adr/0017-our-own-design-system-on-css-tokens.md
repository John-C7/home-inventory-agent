# ADR-0017: Our own small design system on CSS tokens, not a UI kit

**Status:** accepted · **Date:** 2026-10-03 (records the decision 027 made on 2026-10-01)

## Context
By iteration 4 the dashboard had grown page by page: 23 font sizes, 17 radii, nine kinds of pill, the dark palette
written out twice, hard-coded `#fff` that failed contrast in dark mode, and most tap targets under 44 px (spec 027).
Iteration 5 needed one Button, Chip, Sheet, Combobox and Toast with Undo before any other slice could start. The
project rule is that three.js is the only UI library, the app runs offline on one machine, and every dependency is
something the owner has to keep up to date.

## Options
1. **A full UI kit** (MUI, Chakra, Mantine). Fast to start, but it brings its own theme system, a runtime CSS-in-JS
   layer or a large stylesheet, and an opinionated look to override. It would be the second UI library.
2. **Headless primitives plus utility CSS** (Radix or React Aria, with Tailwind). Good accessibility for comboboxes
   and menus, but two to three new dependencies and a build step for CSS, for about a dozen components.
3. **Our own components on the platform**: `<dialog>` for modals and bottom sheets (focus trap, Esc and the backdrop
   come free), CSS cascade layers, colour tokens defined once with `light-dark()`, and small React components for
   the rest. The only new package is vitest, dev-only, for the pure helpers.

## Decision
Option 3. `web/src/styles/tokens.css` holds every colour (a fill token and an `-ink` text twin per hue), plus scales
for type, space, radius, motion and control height; `<html data-theme>` pins light or dark, otherwise the system
decides. Layers are `tokens, base, components, pages, utilities`. Components live in `web/src/components/ui/` and
are imported from `components/ui.tsx`; pages never write raw colours, `window.prompt` or `window.confirm`. Pure logic
(the toast queue, shortcuts, palette ranking, scoped refresh, the combobox filter, route and plan maths) lives in
`web/src/lib/` with vitest tests that name their scenario ids.

## Consequences
- No runtime UI dependency besides React and three.js; the bundle stays small and works offline.
- Accessibility is ours to get right. `Combobox`, `Menu` and the plan's buttons follow the ARIA patterns by hand,
  and `styles/contrast.test.ts` checks 19 token pairs in both themes (SC-027-08). Browser-only behaviour (focus,
  44 px targets, no iOS zoom) is in *(manual)* scenarios until the Playwright pass.
- Vite's minifier (Lightning CSS) transpiles `light-dark()` and orders layers by first appearance, so utilities sit
  in their own file, imported last (027 plan, Deviations).
- Every later slice (028–035) reused the same pieces: `changed(message, {scopes, undo})` for every write,
  `<Async>` for every read, `Sheet` and `Dialog` for every form.
- The display face is the system serif stack, so there is no font download; a self-hosted display font is optional
  polish (roadmap, iteration 6).

## Revisit when
- The component set passes about 25 pieces, or hand-written ARIA keeps producing accessibility bugs: then adopt a
  headless library for the hardest widgets (combobox, menu) only.
- A second front end (the phone PWA, 026) needs the same components outside this app.
- Raw colours start creeping back into pages: add a stylelint rule for tokens (roadmap, optional polish).

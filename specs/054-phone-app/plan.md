# 054: Plan

1. **Devices** (`devices.py`): codes in memory, keys as hashes in `data/config/devices.json`.
2. **Guard** (`guard.py`): what counts as this computer, what a paired phone may do. Everything else in ADR-0012 stays.
3. **Pages**: `#/phone` (`PhoneSetup.tsx`), the pairing screen (`PairScreen.tsx`) that any `not_paired` answer opens.
4. **Install** (`web/public/sw.js`, icons from `scripts/make_icons.py`, `lib/pwa.ts`). Only for a name other than this computer's,
   so development and the desktop never run a kept shell.
5. **Camera** (`PhotoPick.tsx`): one control for every photo field.

## Deviations
- 026 planned `devices.yaml` and a separate `#/go` page. The key file is JSON like the labels' address, and 031 made the
  everyday pages fit a phone, so there's no second set.
- ADR-0010 has the phone preview every write. Here the phone runs the same pages as the computer, where every everyday write has
  Undo; what can't be undone is what `computer_only` covers.

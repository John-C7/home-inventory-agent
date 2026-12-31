# 064: Plan

1. `core/rows.ts`: the copy and the outbox as rows, and the difference between two states. `Store` becomes `all` and `write`.
2. `core/start.ts`, `core/copy.ts`: a home without a computer is a copy with an empty `head` and everything else waiting in the outbox.
3. `core/outbox.ts`: two new kinds of change, a place and a photo. A change that needs a place or a thing goes when that goes.
4. `core/pictures.ts` and `ui/files.ts`: photos that wait, and pictures that were fetched.
5. Screens: `start`, the tabs, `collection/[id]`, `place/[id]`, photos on `add` and `item/[id]`.
6. `.github/workflows/android.yml`: the file to install, and a try on an emulator.

## Deviations
- A place is sent through `POST /api/setup/places`, which reuses one with the same name, so it carries no op id.
- Undo of a photo that was sent is an edit back, like undo of notes (061).
- `react-native-worklets`, `-reanimated` and `-gesture-handler` are only used by Expo Router. They're listed with the versions Expo 58 names, because
  newer ones don't build for Android with it.

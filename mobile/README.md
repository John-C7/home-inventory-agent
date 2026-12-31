# lastseen on your phone

The phone app, made with React Native and Expo (spec 061). It talks to lastseen on your computer over your own Tailscale network, and it
works while the computer sleeps, or without one: it has its own copy of your things, and sends what you did later (spec 064).

## Put it on your phone

**Android:** on GitHub, open **Actions**, **Android app**, the newest run on `main`, and download **lastseen-android**. Unpack it and open
`lastseen.apk` on the phone. Android asks once whether your browser or file app may install apps. The app then runs by itself, without the
computer and without the internet. A newer file installs over it and keeps your things. A file is kept for 90 days: if there's none, press
**Run workflow** there. Did you use lastseen in Expo Go? The installed app starts empty, so let Expo Go send everything to the computer first.

It's signed with the key of Expo's template, which everyone has, so take the file only from this repository's own runs.

In the app, **Start on this phone** begins a home that's only there. **I use lastseen on a computer** pairs with one: first set up Tailscale
and the address in lastseen on the computer, under **Your phone** (steps 1 to 4). You can also begin on the phone and join a computer later.

**iPhone, or while working on the app:** install **Expo Go** from the store, run `npm install` and `npx expo start` in this folder, and scan
the code it shows. The phone has to be on the same Wi-Fi, and this only works while `npx expo start` runs.

## Working on it

| Command | What it does |
|---|---|
| `npm run typecheck` | TypeScript |
| `npm test` | `src/core` against the real backend: copy, outbox, undo, clashes. Needs `make install` first |
| `npm run test:screens` | The screens, against the real backend |
| `npm run bundle` | Builds the Android bundle, to see that everything fits together |
| `npm run pictures` | Opens the screens in a browser and takes a picture of each, in `dist/shots` |

- `src/core` is plain TypeScript with no React Native in it. Everything that must never go wrong is there.
- `src/app` holds the screens, one file each. `src/ui` holds what they share.
- What the computer answers is in [`docs/api/phone-v1.json`](../docs/api/phone-v1.json).
- Add a package with `npx expo install <name>`, so that its version fits.

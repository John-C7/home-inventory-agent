# lastseen on your phone

The phone app, made with React Native and Expo (spec 061). It talks to lastseen on your computer over your own Tailscale network, and it
works while the computer sleeps: it has its own copy of your things, and sends what you did later.

## Try it on your phone

1. Set up Tailscale and the address first: in lastseen on the computer, open **More**, then **Your phone**, and follow steps 1 to 4.
2. Install **Expo Go** on the phone from its app store.
3. On the computer, in this folder:

   ```
   npm install
   npx expo start
   ```

4. Scan the code it shows, with Expo Go on Android or the Camera on an iPhone. The phone has to be on the same Wi-Fi as the computer.
5. In the app, tap **Scan the code** and point it at the code on lastseen's **Your phone** page.

Expo Go is for trying it out: it needs `npx expo start` running. An app that installs by itself comes later (see the spec).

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

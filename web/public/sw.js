// The phone app's shell (spec 054). It keeps the page and its hashed files, so the app opens when the computer is off, and
// never touches /api/: no inventory, photo or answer is stored here.
const CACHE = "lastseen-shell-1";
const WAIT_MS = 4000;
const KEEP = 150;

self.addEventListener("install", (e) => {
  e.waitUntil(keepShell().then(() => self.skipWaiting()));
});

self.addEventListener("activate", (e) => {
  e.waitUntil(caches.keys()
    .then((names) => Promise.all(names.filter((n) => n.startsWith("lastseen-") && n !== CACHE).map((n) => caches.delete(n))))
    .then(() => self.clients.claim()));
});

self.addEventListener("fetch", (e) => {
  const url = new URL(e.request.url);
  if (e.request.method !== "GET" || url.origin !== self.location.origin || url.pathname.startsWith("/api/")) return;
  if (e.request.mode === "navigate") e.respondWith(page(e));
  else if (url.pathname.startsWith("/assets/") || url.pathname.startsWith("/icons/")) e.respondWith(file(e));
});

/** The page and the files it names: the ones that loaded before this worker was there to see them. */
async function keepShell() {
  const cache = await caches.open(CACHE);
  const r = await fetch("/", { cache: "no-cache" });
  if (!r.ok) throw new Error(`The page answered ${r.status}`);
  const files = new Set((await r.clone().text()).match(/\/assets\/[^"'\s]+/g));
  await cache.addAll([...files]);
  await cache.put("/", r);
}

/** The computer's page first; the kept one when it doesn't answer in time (a sleeping computer can take minutes to fail). */
async function page(e) {
  const cache = await caches.open(CACHE);
  const fresh = fetch(e.request).then(async (r) => {
    if (r.ok && new URL(r.url).pathname === "/") await cache.put("/", r.clone());
    return r;
  });
  e.waitUntil(fresh.catch(() => undefined));
  const kept = await cache.match("/");
  if (!kept) return fresh;
  const late = new Promise((done) => setTimeout(() => done(kept.clone()), WAIT_MS));
  return Promise.race([fresh.catch(() => kept.clone()), late]);
}

/** Files named after their contents never change, so the kept one is right. */
async function file(e) {
  const cache = await caches.open(CACHE);
  const kept = await cache.match(e.request);
  if (kept) return kept;
  const r = await fetch(e.request);
  if (r.ok) e.waitUntil(cache.put(e.request, r.clone()).then(() => trim(cache)));
  return r;
}

async function trim(cache) {
  const all = await cache.keys();
  const files = all.filter((k) => new URL(k.url).pathname !== "/");
  await Promise.all(files.slice(0, Math.max(0, files.length - KEEP)).map((k) => cache.delete(k)));
}

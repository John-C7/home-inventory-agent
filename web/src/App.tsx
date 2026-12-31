import { Component, useCallback, useEffect, useMemo, useRef, useState, type ReactNode } from "react";
import { api, ApiError, errorText, NOT_PAIRED_EVENT, onAPhone, useApi } from "./api";
import { AppCtx, type AddItemInit, type ChangeOptions, type Ctx, type LogOptions } from "./app-context";
import { CommandPalette, ShortcutsDialog } from "./components/CommandPalette";
import { AddManySheet } from "./components/AddManySheet";
import { BackupDialog } from "./components/BackupDialog";
import { BackupBanner } from "./components/NightlyBackup";
import { AddItemDialog, CheckDialog, LogSightingDialog } from "./components/Dialogs";
import { HealthBanner } from "./components/Shell/HealthBanner";
import { SignInScreen } from "./components/SignInScreen";
import { PairScreen } from "./components/PairScreen";
import { MoreSheet } from "./components/Shell/MoreSheet";
import { activeHash } from "./components/Shell/nav";
import { TabBar } from "./components/Shell/TabBar";
import { TopBar } from "./components/Shell/TopBar";
import { Toasts, useToasts } from "./components/Toasts";
import { EmptyState, ErrorState, Skeleton } from "./components/ui";
import { hosted, inviteFrom } from "./lib/host";
import type { PaletteTarget } from "./lib/palette";
import { codeFrom } from "./lib/pwa";
import { bump, RefreshCtx, ZERO, type Counters, type Scope } from "./lib/refresh";
import { useNavigationEffects, useRoute, useTitle, type Route } from "./lib/route";
import { matchShortcut, noShortcut, type ShortcutAction, type ShortcutState } from "./lib/shortcuts";
import { applyTheme, GIT_DETAILS_KEY, readFlag, readTheme, saveFlag, saveTheme, type Theme } from "./lib/theme";
import type { ToastInput, ToastKind } from "./lib/toastQueue";
import { FindPage } from "./pages/Find";
import type { Category, Place } from "./types";

/** Every page but Find arrives when it's first opened (spec 053). A page that won't load usually means the app was rebuilt
 * under an open tab: reload once to get the new files, then let the boundary say what's wrong. */
const RELOADED = "lastseen.reloaded";
type Loaded<P> = React.ComponentType<P> & { load: () => Promise<unknown> };
/** Not React.lazy: that waits a moment before it swaps its placeholder, even when the page is already here. */
function page<P extends object>(load: () => Promise<React.ComponentType<P>>): Loaded<P> {
  let Page: React.ComponentType<P> | null = null;
  const get = async () => { Page = await load(); };
  function LoadedPage(props: P) {
    const [failed, setFailed] = useState<{ error: unknown } | null>(null);
    const [, arrived] = useState(false);
    useEffect(() => {
      if (Page) return;
      let here = true;
      get().then(() => { sessionStorage.removeItem(RELOADED); if (here) arrived(true); }, (error: unknown) => {
        if (!here) return;
        if (sessionStorage.getItem(RELOADED) || !navigator.onLine) { setFailed({ error }); return; }
        sessionStorage.setItem(RELOADED, "1");
        window.location.reload();
      });
      return () => { here = false; };
    }, []);
    if (failed) throw failed.error;
    return Page ? <Page {...props} /> : <div className="page"><Skeleton variant="page" label="Opening the page" /></div>;
  }
  return Object.assign(LoadedPage, { load: get });
}
const AssistantPage = page(() => import("./pages/Assistant").then((m) => m.AssistantPage));
const CatalogPage = page(() => import("./pages/Catalog").then((m) => m.CatalogPage));
const CollectionPage = page(() => import("./pages/Collection").then((m) => m.CollectionPage));
const CategoriesPage = page(() => import("./pages/Categories").then((m) => m.CategoriesPage));
const EventsPage = page(() => import("./pages/Events").then((m) => m.EventsPage));
const GetStartedPage = page(() => import("./pages/GetStarted").then((m) => m.GetStartedPage));
const HistoryPage = page(() => import("./pages/History").then((m) => m.HistoryPage));
const ItemPage = page(() => import("./pages/ItemPage").then((m) => m.ItemPage));
const ItemsPage = page(() => import("./pages/Items").then((m) => m.ItemsPage));
const LabelsPage = page(() => import("./pages/Labels").then((m) => m.LabelsPage));
const ListsPage = page(() => import("./pages/Lists").then((m) => m.ListsPage));
const LostModePage = page(() => import("./pages/LostMode").then((m) => m.LostModePage));
const MapPage = page(() => import("./pages/Map").then((m) => m.MapPage));
const OrganisePage = page(() => import("./pages/Organise").then((m) => m.OrganisePage));
const PhonePage = page(() => import("./pages/Phone").then((m) => m.PhonePage));
const PlacePage = page(() => import("./pages/PlacePage").then((m) => m.PlacePage));
const PlacesPage = page(() => import("./pages/Places").then((m) => m.PlacesPage));
const ReportPage = page(() => import("./pages/Report").then((m) => m.ReportPage));
const SettingsPage = page(() => import("./pages/Settings").then((m) => m.SettingsPage));
const StudioPage = page(() => import("./pages/Studio").then((m) => m.StudioPage));
const TodayPage = page(() => import("./pages/Today").then((m) => m.TodayPage));
const WardrobePage = page(() => import("./pages/Wardrobe").then((m) => m.WardrobePage));

/** Once Find has settled, fetch the pages people open next, one at a time, so opening them doesn't wait. */
function warmUp(): () => void {
  const next = [CatalogPage.load, TodayPage.load, WardrobePage.load, CollectionPage.load, MapPage.load, ItemsPage.load, ItemPage.load];
  let timer = 0;
  const step = () => { const load = next.shift(); if (load) void load().catch(() => undefined).then(() => { timer = window.setTimeout(step, 150); }); };
  timer = window.setTimeout(step, 1500);
  return () => { next.length = 0; window.clearTimeout(timer); };
}

type LogState = { open: boolean; itemId?: string; itemName?: string; mode?: "seen" | "moved"; opts?: LogOptions };
type CheckState = { open: boolean; itemId: string; itemName: string; candidates: { location: string; phrase: string }[] };

const GO: Partial<Record<ShortcutAction, string>> = { "go:find": "#/", "go:today": "#/today", "go:items": "#/items", "go:map": "#/map" };

function NotFound() {
  useTitle("Page not found");
  return (
    <div className="page not-found">
      <EmptyState icon="search" title="Page not found" headingLevel={1}
        actions={<a className="btn btn-primary" href="#/">Go to Find</a>}>
        <p>There's no page at <code>{location.hash || "#/"}</code>. It may have been a link from an older version.</p>
      </EmptyState>
    </div>
  );
}

/** A page that throws while rendering (or a lazy chunk that won't load) shows what went wrong instead
 * of blanking the whole app; the shell keeps working, and the next navigation starts fresh. */
class PageBoundary extends Component<{ children: ReactNode }, { error: Error | null }> {
  state: { error: Error | null } = { error: null };
  static getDerivedStateFromError(error: Error) { return { error }; }
  render() {
    if (!this.state.error) return this.props.children;
    return (
      <div className="page">
        <h1 className="sr-only">This page didn't open</h1>
        <ErrorState error={this.state.error} title="This page didn't open" onRetry={() => this.setState({ error: null })} />
      </div>
    );
  }
}

export function App() {
  const [counters, setCounters] = useState<Counters>(ZERO);
  const bumpScopes = useCallback((scopes?: Scope[]) => setCounters((c) => bump(c, scopes)), []);
  // A device the computer doesn't know gets the pairing screen and nothing behind it (spec 054).
  // On a server (spec 065) it's the sign-in screen, and the first question is whether you're in: null until that's answered.
  const [locked, setLocked] = useState<boolean | null>(() => (hosted ? !!inviteFrom(location.hash) || null : onAPhone() && !!codeFrom(location.hash)));
  useEffect(() => {
    if (locked === null) api.get("/api/account").then(() => setLocked(false), (e: unknown) => setLocked(e instanceof ApiError && e.status === 401));
  }, [locked]);
  useEffect(() => {
    const lock = () => setLocked(true);
    const link = () => { if (hosted ? inviteFrom(location.hash) : onAPhone() && codeFrom(location.hash)) setLocked(true); };       // a new code, scanned into an open tab
    window.addEventListener(NOT_PAIRED_EVENT, lock);
    window.addEventListener("hashchange", link);
    return () => { window.removeEventListener(NOT_PAIRED_EVENT, lock); window.removeEventListener("hashchange", link); };
  }, []);
  if (locked === null) return null;
  if (locked && hosted) return <SignInScreen onIn={() => { if (inviteFrom(location.hash)) history.replaceState(null, "", "#/"); setLocked(false); }} />;
  if (locked) return <PairScreen onPaired={() => { if (codeFrom(location.hash)) history.replaceState(null, "", "#/"); setLocked(false); }} />;
  return (
    <RefreshCtx.Provider value={counters}>
      <Shell bumpScopes={bumpScopes} />
    </RefreshCtx.Provider>
  );
}

function Shell({ bumpScopes }: { bumpScopes: (scopes?: Scope[]) => void }) {
  const route = useRoute();
  useNavigationEffects(route);
  useEffect(warmUp, []);
  const { add: addToast, undoNewest, ...toastView } = useToasts();
  const [log, setLog] = useState<LogState>({ open: false });
  const [check, setCheck] = useState<CheckState>({ open: false, itemId: "", itemName: "", candidates: [] });
  const [adding, setAdding] = useState<{ open: boolean; init: AddItemInit }>({ open: false, init: {} });
  const [many, setMany] = useState<{ open: boolean; file: boolean }>({ open: false, file: false });
  const [backup, setBackup] = useState(false);
  const [palette, setPalette] = useState(false);
  const [help, setHelp] = useState(false);
  const [more, setMore] = useState(false);
  const [settings, setSettings] = useState(false);
  const [theme, setTheme] = useState<Theme>(() => readTheme());
  const [gitDetails, setGitDetails] = useState(() => readFlag(GIT_DETAILS_KEY, undefined, true));
  const searchRef = useRef<HTMLInputElement>(null);
  const keys = useRef<ShortcutState>(noShortcut);
  const places = useApi<Place[]>("/api/locations", ["places"]);
  // Category counts change when an item is added, archived or recategorised, so items refresh them too.
  const categories = useApi<Category[]>("/api/categories", ["categories", "items"]);

  useEffect(() => { applyTheme(theme); saveTheme(theme); }, [theme]);
  useEffect(() => { saveFlag(GIT_DETAILS_KEY, gitDetails); }, [gitDetails]);

  const toast = useCallback((input: string | ToastInput, kind?: ToastKind) => {
    addToast(typeof input === "string" ? { text: input, kind } : input);
  }, [addToast]);

  const fail = useCallback((e: unknown, retry?: () => unknown) => {
    const text = e instanceof ApiError ? e.detail : errorText(e);
    addToast({ text, kind: "error", action: retry ? { label: "Try again", run: retry } : undefined });
  }, [addToast]);

  const changed = useCallback((message?: string, opts: ChangeOptions = {}) => {
    bumpScopes(opts.scopes);
    if (!message) return;
    const undo = opts.undo;
    addToast({
      text: message,
      action: undo && {
        label: "Undo",
        run: async () => {
          try {
            const result = await undo.run();
            bumpScopes(undo.scopes ?? opts.scopes);
            addToast({ text: typeof undo.done === "function" ? undo.done(result) : undo.done ?? "Undone." });
          } catch (e) {
            fail(e);
          }
        },
      },
    });
  }, [bumpScopes, addToast, fail]);

  const navigate = useCallback((h: string) => { location.hash = h; }, []);
  const onHealthBack = useCallback(() => bumpScopes(), [bumpScopes]);
  const openLog = useCallback((itemId?: string, itemName?: string, mode?: "seen" | "moved", opts?: LogOptions) =>
    setLog({ open: true, itemId, itemName, mode, opts }), [setLog]);
  const openAddItem = useCallback((init?: AddItemInit) => setAdding({ open: true, init: init ?? {} }), [setAdding]);
  const openAddMany = useCallback((init?: { file?: boolean }) => setMany({ open: true, file: !!init?.file }), [setMany]);
  const openBackup = useCallback(() => (hosted ? (location.hash = "#/settings") : setBackup(true)), [setBackup]);

  const ctx: Ctx = useMemo(() => ({
    changed, toast, fail, navigate, openLog, openAddItem, openAddMany, openBackup, gitDetails,
    places: places.data ?? [],
    categories: categories.data ?? [],
    openCheck: (itemId, itemName, candidates) => setCheck({ open: true, itemId, itemName, candidates }),
  }), [changed, toast, fail, navigate, openLog, openAddItem, openAddMany, openBackup, gitDetails, places.data, categories.data, setCheck]);

  const onTarget = useCallback((t: PaletteTarget) => {
    if (t.action === "log") openLog();
    else if (t.action === "new") openAddItem();
    else if (t.action === "many") openAddMany();
    else if (t.action === "backup") openBackup();
    else if (t.action === "export") window.location.assign("/api/export/items.csv");
    else if (t.action === "help") setHelp(true);
    else if (t.action === "settings") { window.scrollTo(0, 0); setSettings(true); }
  }, [openLog, openAddItem, openAddMany, openBackup, setHelp, setSettings]);

  useEffect(() => {
    const onKey = (e: KeyboardEvent) => {
      const modal = !!document.querySelector("dialog[open]");
      const r = matchShortcut(e, keys.current, performance.now(), { modal });
      keys.current = r.state;
      const a = r.action;
      if (!a) return;
      if (a === "palette") {
        e.preventDefault();
        if (!palette) {
          (document.querySelector("dialog[open]") as HTMLDialogElement | null)?.close();
          setPalette(true);
        }
        return;
      }
      if (a === "undo") {
        if (undoNewest()) e.preventDefault();
        return;
      }
      e.preventDefault();
      if (a === "search") {
        if (route.path !== "#/") location.hash = "#/";
        window.setTimeout(() => searchRef.current?.focus(), 30);
      } else if (a === "log") openLog();
      else if (a === "new") openAddItem();
      else if (a === "help") setHelp(true);
      else if (GO[a]) location.hash = GO[a]!;
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [route.path, palette, undoNewest, openLog, openAddItem]);

  const page = useMemo(() => pageFor(route, searchRef), [route]);
  const active = activeHash(route.path);

  return (
    <AppCtx.Provider value={ctx}>
      <a className="skip-link" href="#main" onClick={(e) => { e.preventDefault(); document.getElementById("main")?.focus(); }}>Skip to the page</a>
      <TopBar active={active} route={route.hash} onLog={() => openLog()} onPalette={() => setPalette(true)}
        theme={theme} onTheme={setTheme} gitDetails={gitDetails} onGitDetails={setGitDetails} onShortcuts={() => setHelp(true)}
        settingsOpen={settings} setSettingsOpen={setSettings} onBackup={openBackup} />
      <HealthBanner onBack={onHealthBack} />
      <BackupBanner />
      <main id="main" tabIndex={-1}><PageBoundary key={route.nav}>{page}</PageBoundary></main>
      <TabBar active={active} onLog={() => openLog()} onMore={() => setMore(true)} moreOpen={more} />
      <MoreSheet open={more} onClose={() => setMore(false)} active={active} />

      <LogSightingDialog open={log.open} itemId={log.itemId} itemName={log.itemName} mode={log.mode} near={log.opts?.places}
        text={log.opts?.text}
        onClose={() => setLog({ open: false })} />
      <CheckDialog open={check.open} itemId={check.itemId} itemName={check.itemName} candidates={check.candidates}
        onClose={() => setCheck((c) => ({ ...c, open: false }))} />
      <AddItemDialog open={adding.open} init={adding.init} onClose={() => setAdding({ open: false, init: {} })} />
      <AddManySheet open={many.open} pickFile={many.file} onClose={() => setMany({ open: false, file: false })} />
      <BackupDialog open={backup} onClose={() => setBackup(false)} />
      <CommandPalette open={palette} onClose={() => setPalette(false)} onTarget={onTarget} />
      <ShortcutsDialog open={help} onClose={() => setHelp(false)} />
      <Toasts api={{ add: addToast, undoNewest, ...toastView }} />
    </AppCtx.Provider>
  );
}

function pageFor(route: Route, searchRef: React.RefObject<HTMLInputElement | null>) {
  const { path, params, nav } = route;
  let page;
  if (path.startsWith("#/place/")) page = <PlacePage key={nav} id={decodeURIComponent(path.slice(8))} />;
  else if (path.startsWith("#/places/")) page = <PlacePage key={nav} id={decodeURIComponent(path.slice(9))} />;     // printed labels (037)
  else if (path.startsWith("#/item/")) page = <ItemPage key={nav} id={decodeURIComponent(path.slice(7))} />;
  else if (path.startsWith("#/lost/")) page = <LostModePage key={nav} id={decodeURIComponent(path.slice(7))} params={params} />;
  else if (path === "#/" || path === "#") page = <FindPage key={nav} searchRef={searchRef} params={params} />;
  else if (path === "#/items") page = <ItemsPage key={nav} params={params} />;
  else if (path === "#/today") page = <TodayPage key={nav} params={params} />;
  else if (path === "#/catalog") page = <CatalogPage key={nav} />;
  else if (path === "#/shoes" || path === "#/desk") page = <CollectionPage key={nav} id={path === "#/shoes" ? "shoes" : "desk"} />;
  else if (path === "#/studio") page = <StudioPage key={nav} params={params} />;
  else if (path === "#/wardrobe") page = <WardrobePage key={nav} params={params} />;
  else if (path === "#/map") page = <MapPage key={nav} params={params} />;
  else if (path === "#/lists") page = <ListsPage key={nav} />;
  else if (path === "#/events") page = <EventsPage key={nav} />;
  else if (path === "#/places") page = <PlacesPage key={nav} />;
  else if (path === "#/categories") page = <CategoriesPage key={nav} />;
  else if (path === "#/organise") page = <OrganisePage key={nav} />;
  else if (path === "#/history") page = <HistoryPage key={nav} params={params} />;
  else if (path === "#/assistant") page = <AssistantPage key={nav} />;
  else if (path === "#/labels") page = <LabelsPage key={nav} params={params} />;
  else if (path === "#/report") page = <ReportPage key={nav} params={params} />;
  else if (path === "#/phone") page = <PhonePage key={nav} />;
  else if (path === "#/settings") page = <SettingsPage key={nav} />;
  else if (path === "#/start") page = <GetStartedPage key={nav} />;
  else page = <NotFound key={nav} />;

  return page;
}

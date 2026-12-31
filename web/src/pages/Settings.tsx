import { useEffect, useMemo, useRef, useState } from "react";
import { AccountSection } from "../components/AccountSection";
import { hosted } from "../lib/host";
import { APP_HEADER, api, ApiError, errorText, onAPhone, readActor, saveActor, UNREACHABLE, UNREACHABLE_EVENT, useApi } from "../api";
import { useApp } from "../app-context";
import { NightlyBackupSection } from "../components/NightlyBackup";
import { RunSheet, type RunTarget } from "../components/RunSheet";
import { Async, Button, Chip, ConfirmDialog, Count, EmptyState, Icon, Mono, Pill, Skeleton } from "../components/ui";
import { when } from "../format";
import { useTitle } from "../lib/route";
import {
  buildReminderPatch,
  copyToClipboard,
  defaultEncryptedBundleFilename,
  formatBytes,
  householdPeople,
  parseDownloadFilename,
  parseSnoozedEntries,
  REMINDER_KIND_META,
  toggleMutedKind,
  validateBundlePassphrase,
  webhookState,
  isStillRunning,
  jobLines,
  type SnoozedEntry,
} from "../lib/settings";
import { useGate } from "../lib/undo";
import type {
  AccessStatus,
  ArchiveResult,
  BlobPruneResult,
  CacheSaveResult,
  CacheWarmResult,
  CalendarSuggestResponse,
  Item,
  Place,
  ReminderConfig,
  ReminderDispatchResult,
  JobList,
  StillRunning,
  StorageCompactResult,
  StorageStats,
  SyncStatus,
  TimelineSuggestResponse,
} from "../types";

export function SettingsPage() {
  useTitle("Settings");
  if (hosted) return (
    <div className="page settings-page">
      <header className="page-head"><h1>Settings</h1></header>
      <AccountSection />
      <IntegrationsSection />
    </div>
  );
  return (
    <div className="page settings-page">
      <header className="page-head">
        <div>
          <h1>Settings, Data &amp; Backup</h1>
          <p className="lead muted">
            Manage git storage and hot caches, private backup sync, proactive reminders, calendar and timeline
            suggestions, and remote household access.
          </p>
        </div>
      </header>

      <StorageAndCacheSection />
      <NightlyBackupSection />
      <BackgroundWorkSection />
      <BackupSyncSection />
      <RemindersSection />
      <IntegrationsSection />
      <RemoteAccessSection />
    </div>
  );
}

function StorageAndCacheSection() {
  const { changed, fail, toast } = useApp();
  const q = useApi<StorageStats>("/api/storage/stats", "all");
  const gate = useGate();
  const [pruneResult, setPruneResult] = useState<BlobPruneResult | null>(null);
  const [confirmPrune, setConfirmPrune] = useState(false);
  const [archiveOut, setArchiveOut] = useState("");
  const [squash, setSquash] = useState(false);
  const [confirmSquash, setConfirmSquash] = useState(false);
  const [archiveResult, setArchiveResult] = useState<ArchiveResult | null>(null);

  async function compact() {
    await gate.run("compact", async () => {
      try {
        const r = await api.post<StorageCompactResult | StillRunning>("/api/storage/compact");
        if (isStillRunning(r)) return void toast(STILL);
        changed(
          `Compacted git logs (saved ${formatBytes(r.saved_bytes)}; ${r.after.packed_objects} packed objects)`,
          { scopes: ["items"] },
        );
        q.reload();
      } catch (e) {
        fail(e, () => void compact());
      }
    });
  }

  async function warmCache() {
    await gate.run("warm", async () => {
      try {
        const r = await api.post<CacheWarmResult>("/api/storage/cache/warm");
        toast(`Warmed core state and ${r.warmed_queries.length} top ${r.warmed_queries.length === 1 ? "query" : "queries"}.`);
        q.reload();
      } catch (e) {
        fail(e, () => void warmCache());
      }
    });
  }

  async function saveCacheStats() {
    await gate.run("save-cache", async () => {
      try {
        await api.post<CacheSaveResult>("/api/storage/cache/save");
        toast("Saved cache statistics to disk.");
      } catch (e) {
        fail(e, () => void saveCacheStats());
      }
    });
  }

  async function runPrune(apply: boolean) {
    await gate.run(apply ? "prune-apply" : "prune-scan", async () => {
      try {
        const r = await api.post<BlobPruneResult | StillRunning>("/api/storage/blobs/prune", { apply });
        if (isStillRunning(r)) return void toast(STILL);
        setPruneResult(r);
        if (apply) {
          changed(`Deleted ${r.orphan_count} orphan ${r.orphan_count === 1 ? "blob" : "blobs"} (reclaimed ${formatBytes(r.reclaimed_bytes)})`, { scopes: ["items"] });
          q.reload();
        }
      } catch (e) {
        fail(e, () => void runPrune(apply));
      }
    });
  }

  async function runArchive() {
    await gate.run("archive", async () => {
      try {
        const body: { out?: string; squash: boolean } = { squash };
        if (archiveOut.trim()) body.out = archiveOut.trim();
        const r = await api.post<ArchiveResult | StillRunning>("/api/storage/archive", body);
        if (isStillRunning(r)) return void toast(STILL);
        setArchiveResult(r);
        if (r.squashed) setSquash(false);
        changed(
          r.squashed
            ? `Archived full history and squashed snapshot (saved ${formatBytes(r.saved_bytes)})`
            : `Wrote history archive (${formatBytes(r.bundle_bytes)})`,
          { scopes: ["items", "places", "uses", "events", "lists", "categories"] },
        );
        q.reload();
      } catch (e) {
        fail(e, () => void runArchive());
      }
    });
  }

  return (
    <section className="panel pack-panel" aria-labelledby="storage-settings-title">
      <div className="panel-head">
        <h2 className="panel-title" id="storage-settings-title">Storage &amp; Cache</h2>
        <div className="row wrap">
          <Button size="sm" busy={gate.busy("warm")} onClick={() => void warmCache()}>Warm cache</Button>
          <Button size="sm" busy={gate.busy("save-cache")} onClick={() => void saveCacheStats()}>Save cache stats</Button>
          <Button size="sm" variant="primary" busy={gate.busy("compact")} onClick={() => void compact()}>Compact git logs</Button>
        </div>
      </div>

      <Async q={q} inline skeleton={<Skeleton variant="line" count={2} label="Reading storage stats" />}>{(s) => (
        <div className="stack">
          <div className="tiles">
            <div className="tile"><b>{s.commits}</b><span>git commits</span></div>
            <div className="tile"><b>{formatBytes(s.git.git_bytes)}</b><span>.git ({s.git.loose_objects} loose / {s.git.packed_objects} packed)</span></div>
            <div className="tile"><b>{formatBytes(s.db_bytes)}</b><span>SQLite projection</span></div>
            <div className="tile"><b>{s.blob_count}</b><span>photo blobs ({formatBytes(s.blob_bytes)})</span></div>
            <div className="tile"><b>{Math.round(s.cache.hit_rate * 100)}%</b><span>cache hit rate ({s.cache.hits} hits / {s.cache.cached_queries} queries)</span></div>
          </div>
          <p className="small muted">
            Working tree: {formatBytes(s.git.working_bytes)} · Commit-graph index: {s.git.commit_graph ? "enabled" : "not built yet (click Compact git logs)"}
            {s.cache.top_queries.length > 0 && ` · Top queries: ${s.cache.top_queries.slice(0, 4).map((t) => `${t.query} (${t.count})`).join(", ")}`}
          </p>
        </div>
      )}</Async>

      <div className="settings-subgroup">
        <h3 className="sub-title">Orphan photo blobs</h3>
        <p className="small muted">Find photo files in <code>data/blobs/</code> that are no longer referenced by any item or sighting. Anything uploaded in the last day is left alone.</p>
        <div className="row wrap">
          <Button size="sm" busy={gate.busy("prune-scan")} onClick={() => void runPrune(false)}>Scan orphan blobs</Button>
          {pruneResult && pruneResult.dry_run && pruneResult.orphan_count > 0 && (
            <Button size="sm" variant="danger" busy={gate.busy("prune-apply")} onClick={() => setConfirmPrune(true)}>
              Delete {pruneResult.orphan_count} orphan {pruneResult.orphan_count === 1 ? "blob" : "blobs"} ({formatBytes(pruneResult.reclaimed_bytes)})
            </Button>
          )}
        </div>
        {pruneResult && (
          <p className="small muted" role="status">
            {pruneResult.orphan_count === 0
              ? `No orphan blobs to clean up (${pruneResult.referenced_count} referenced${pruneResult.recent_count ? `, ${pruneResult.recent_count} newer than a day` : ""}).`
              : pruneResult.dry_run
                ? `Found ${pruneResult.orphan_count} orphan ${pruneResult.orphan_count === 1 ? "blob" : "blobs"} using ${formatBytes(pruneResult.reclaimed_bytes)} (${pruneResult.referenced_count} referenced).`
                : `Deleted ${pruneResult.orphan_count} orphan ${pruneResult.orphan_count === 1 ? "blob" : "blobs"}, reclaiming ${formatBytes(pruneResult.reclaimed_bytes)}.`}
          </p>
        )}
      </div>

      <div className="settings-subgroup">
        <h3 className="sub-title">Archive history</h3>
        <p className="small muted">Writes a lossless git bundle of your full history to <code>data/archives/</code> (or a custom path outside <code>data/world</code>).</p>
        <div className="field-row">
          <label className="field">
            <span>Output path <em className="muted">(optional)</em></span>
            <input className="input" value={archiveOut} placeholder="Leave blank for data/archives/world-….bundle"
              onChange={(e) => setArchiveOut(e.target.value)} />
          </label>
        </div>
        <label className="check-field">
          <input type="checkbox" checked={squash} onChange={(e) => setSquash(e.target.checked)} />
          <span>Squash live repo to a single snapshot commit after bundling</span>
        </label>
        {squash && (
          <p className="callout warn small" role="status">
            The full history is bundled first. Squashing replaces live git commit history with one snapshot commit and rebuilds SQLite from the working tree.
          </p>
        )}
        <div className="row wrap">
          <Button
            size="sm"
            variant={squash ? "danger" : "secondary"}
            busy={gate.busy("archive")}
            onClick={() => (squash ? setConfirmSquash(true) : void runArchive())}
          >
            {squash ? "Bundle & squash history" : "Create history bundle"}
          </Button>
        </div>
        {archiveResult && (
          <p className="small muted" role="status">
            Saved <Mono>{archiveResult.bundle}</Mono> ({formatBytes(archiveResult.bundle_bytes)})
            {archiveResult.squashed ? ` · squashed to ${archiveResult.head_after.slice(0, 7)} (saved ${formatBytes(archiveResult.saved_bytes)})` : ""}.
          </p>
        )}
      </div>

      <ConfirmDialog
        open={confirmPrune && Boolean(pruneResult?.dry_run && pruneResult.orphan_count > 0)}
        danger
        title="Delete orphan photo blobs?"
        body={pruneResult ? (
          <p>
            This permanently deletes <b>{pruneResult.orphan_count}</b> unreferenced{" "}
            {pruneResult.orphan_count === 1 ? "file" : "files"} ({formatBytes(pruneResult.reclaimed_bytes)}) from{" "}
            <code>data/blobs/</code>. Referenced photos are not touched. This cannot be undone.
          </p>
        ) : null}
        confirmLabel={pruneResult ? `Delete ${pruneResult.orphan_count} ${pruneResult.orphan_count === 1 ? "blob" : "blobs"}` : "Delete blobs"}
        onConfirm={() => runPrune(true)}
        onClose={() => setConfirmPrune(false)}
      />

      <ConfirmDialog
        open={confirmSquash}
        danger
        title="Bundle and squash live git history?"
        body={(
          <p>
            lastseen will first write a lossless git bundle to{" "}
            {archiveOut.trim() ? <Mono>{archiveOut.trim()}</Mono> : <code>data/archives/</code>}, then replace the live
            commit history in <code>data/world</code> with a single snapshot commit and rebuild SQLite. Commit-level undo
            for older changes will no longer be available in the live repo.
          </p>
        )}
        confirmLabel="Bundle & squash history"
        onConfirm={() => runArchive()}
        onClose={() => setConfirmSquash(false)}
      />
    </section>
  );
}

const STILL = "Still working on it. It goes on by itself: see Background work.";

/** What runs away from saving, and how each went last (spec 057). Looks again every few seconds only while something is going on. */
function BackgroundWorkSection() {
  const q = useApi<JobList>("/api/storage/jobs", "all");
  const { reload } = q;
  const going = Boolean(q.data?.running || q.data?.waiting.length);
  useEffect(() => {
    if (!going) return;
    const t = window.setInterval(reload, 4000);
    return () => window.clearInterval(t);
  }, [going, reload]);
  return (
    <section className="panel pack-panel" aria-labelledby="jobs-settings-title">
      <div className="panel-head">
        <h2 className="panel-title" id="jobs-settings-title">Background work</h2>
        <Button size="sm" onClick={reload}>Look again</Button>
      </div>
      <p className="small muted">Slow work runs one at a time and never keeps a save waiting. Something that runs by itself and fails is tried again later.</p>
      <Async q={q} inline skeleton={<Skeleton variant="line" count={3} label="Reading background work" />}>{(s) => (
        <ul className="job-list" aria-live="polite">
          {jobLines(s, when).map((l) => (
            <li key={l.kind} className="row wrap">
              <b>{l.label}</b>
              <Pill tone={l.tone}>{l.state}</Pill>
              {l.detail && <span className="small muted">{l.detail}</span>}
            </li>
          ))}
        </ul>
      )}</Async>
    </section>
  );
}

function BackupSyncSection() {
  const { openBackup, toast, fail } = useApp();
  const q = useApi<SyncStatus>("/api/storage/sync", "all");
  const gate = useGate();
  const [remoteUrl, setRemoteUrl] = useState("");
  const [branch, setBranch] = useState("main");
  const [autoPush, setAutoPush] = useState(false);
  const [confirmPrivate, setConfirmPrivate] = useState(false);
  const [loaded, setLoaded] = useState(false);
  const [lastPush, setLastPush] = useState<SyncStatus | null>(null);
  const [passphrase, setPassphrase] = useState("");
  const [confirmPassphrase, setConfirmPassphrase] = useState("");
  const [bundleError, setBundleError] = useState<string | null>(null);
  const pwValidation = validateBundlePassphrase(passphrase, confirmPassphrase);
  const pwErrorText = bundleError ?? ((passphrase || confirmPassphrase) ? pwValidation : null);

  useEffect(() => {
    if (q.data && !loaded) {
      setRemoteUrl(q.data.remote_url ?? "");
      setBranch(q.data.branch || "main");
      setAutoPush(Boolean(q.data.auto_push_on_compact));
      setLoaded(true);
    }
  }, [q.data, loaded]);

  async function saveRemote(e: React.FormEvent) {
    e.preventDefault();
    await gate.run("sync-save", async () => {
      try {
        await api.post<SyncStatus>("/api/storage/sync/configure", {
          remote_url: remoteUrl.trim(),
          branch: branch.trim() || "main",
          auto_push_on_compact: autoPush,
          confirm_private: confirmPrivate,
        });
        toast("Saved private backup remote.");
        q.reload();
      } catch (err) {
        fail(err);
      }
    });
  }

  async function push(dryRun: boolean) {
    await gate.run(dryRun ? "sync-dry" : "sync-push", async () => {
      try {
        const r = await api.post<SyncStatus | StillRunning>("/api/storage/sync/push", { dry_run: dryRun });
        if (isStillRunning(r)) return void toast(STILL);
        setLastPush(r);
        toast(dryRun ? "Dry-run push succeeded." : "Pushed backup to remote.");
        q.reload();
      } catch (err) {
        fail(err, () => void push(dryRun));
      }
    });
  }

  async function downloadEncryptedBundle(e: React.FormEvent) {
    e.preventDefault();
    const err = validateBundlePassphrase(passphrase, confirmPassphrase);
    if (err) {
      setBundleError(err);
      return;
    }
    const secret = passphrase;
    setPassphrase("");
    setConfirmPassphrase("");
    setBundleError(null);

    await gate.run("enc-bundle", async () => {
      try {
        const headers: Record<string, string> = {
          ...APP_HEADER,
          "Content-Type": "application/json",
        };
        const actor = readActor();
        if (actor) headers["X-Lastseen-Actor"] = actor;

        let res: Response;
        try {
          res = await fetch("/api/storage/sync/encrypted-bundle", {
            method: "POST",
            headers,
            body: JSON.stringify({ passphrase: secret }),
          });
        } catch {
          if (typeof window !== "undefined") window.dispatchEvent(new Event(UNREACHABLE_EVENT));
          throw new ApiError(0, "api_unreachable", UNREACHABLE, null);
        }
        if (!res.ok) {
          const body = (await res.json().catch(() => null)) as { error?: string; detail?: string } | null;
          throw new ApiError(
            res.status,
            body?.error ?? "error",
            body?.detail ?? (res.statusText || `The server answered ${res.status}.`),
            body,
          );
        }
        const blob = await res.blob();
        const filename = parseDownloadFilename(res.headers.get("Content-Disposition"), defaultEncryptedBundleFilename());
        const url = URL.createObjectURL(blob);
        try {
          const a = document.createElement("a");
          a.href = url;
          a.download = filename;
          document.body.appendChild(a);
          a.click();
          a.remove();
        } finally {
          URL.revokeObjectURL(url);
        }
        toast(`Downloaded ${filename} (${formatBytes(blob.size)}).`);
      } catch (fetchErr) {
        // Never attach a retry callback capturing the passphrase.
        fail(fetchErr);
      } finally {
        setPassphrase("");
        setConfirmPassphrase("");
      }
    });
  }

  return (
    <section className="panel pack-panel" aria-labelledby="sync-settings-title">
      <div className="panel-head">
        <h2 className="panel-title" id="sync-settings-title">Private Backup Sync</h2>
        <Button size="sm" icon="box" onClick={openBackup}>Local backup archive…</Button>
      </div>

      <Async q={q} inline skeleton={<Skeleton variant="line" count={2} label="Reading backup sync status" />}>{(s) => (
        <div className="stack">
          <div className="row wrap">
            <Pill tone={s.configured ? "ok" : undefined}>{s.configured ? "Configured" : "Not configured"}</Pill>
            {s.configured && (
              <Pill tone={s.up_to_date ? "ok" : "warn"}>{s.up_to_date ? "Up to date" : "Changes waiting to push"}</Pill>
            )}
            {s.last_synced_at && <span className="small muted">Last pushed {when(s.last_synced_at)}</span>}
            {s.head && <span className="small muted">HEAD <Mono>{s.head.slice(0, 7)}</Mono></span>}
          </div>

          <form className="form" onSubmit={(e) => void saveRemote(e)}>
            <div className="field-row">
              <label className="field">
                <span>Private git remote URL</span>
                <input className="input" value={remoteUrl} required
                  placeholder="file:///path/to/backup.git or ssh://user@nas/home/inventory.git"
                  onChange={(e) => setRemoteUrl(e.target.value)} />
              </label>
              <label className="field">
                <span>Branch</span>
                <input className="input" value={branch} placeholder="main"
                  onChange={(e) => setBranch(e.target.value)} />
              </label>
            </div>
            <label className="check-field">
              <input type="checkbox" checked={autoPush} onChange={(e) => setAutoPush(e.target.checked)} />
              <span>Push by itself every night, and after compacting git logs</span>
            </label>
            <label className="check-field">
              <input type="checkbox" checked={confirmPrivate} onChange={(e) => setConfirmPrivate(e.target.checked)} />
              <span>I confirm this repository is private (my inventory describes my home)</span>
            </label>
            <div className="row wrap">
              <Button type="submit" size="sm" variant="primary" busy={gate.busy("sync-save")} disabled={!remoteUrl.trim()}>
                Save remote
              </Button>
              <Button size="sm" busy={gate.busy("sync-dry")} disabled={!s.configured} onClick={() => void push(true)}>
                Dry-run push
              </Button>
              <Button size="sm" busy={gate.busy("sync-push")} disabled={!s.configured} onClick={() => void push(false)}>
                Push now
              </Button>
            </div>
          </form>
          {lastPush && (
            <p className="small muted" role="status">
              {lastPush.dry_run ? "Dry run OK" : "Pushed"} · head <Mono>{lastPush.head?.slice(0, 7) ?? "—"}</Mono>
              {lastPush.pushed_branch && lastPush.pushed_branch !== lastPush.branch && (
                <> · to a new branch, <Mono>{lastPush.pushed_branch}</Mono>, because <Mono>{lastPush.branch}</Mono> holds an older history</>
              )}
            </p>
          )}
        </div>
      )}</Async>

      <div className="settings-subgroup">
        <h3 className="sub-title">Encrypted backup bundle (.bundle.enc)</h3>
        <p className="small muted">
          Download a passphrase-encrypted git bundle for cloud drives (Drive, Dropbox, iCloud). Encrypted on the fly
          without writing to <code>data/</code>, and your passphrase is never saved or logged.
        </p>
        <form className="form" onSubmit={(e) => void downloadEncryptedBundle(e)}>
          <div className="field-row">
            <label className="field">
              <span>Passphrase (min 8 characters)</span>
              <input
                className="input"
                type="password"
                autoComplete="new-password"
                minLength={8}
                maxLength={256}
                required
                value={passphrase}
                onChange={(e) => { setPassphrase(e.target.value); setBundleError(null); }}
              />
            </label>
            <label className="field">
              <span>Confirm passphrase</span>
              <input
                className="input"
                type="password"
                autoComplete="new-password"
                minLength={8}
                maxLength={256}
                required
                value={confirmPassphrase}
                onChange={(e) => { setConfirmPassphrase(e.target.value); setBundleError(null); }}
              />
            </label>
          </div>
          {pwErrorText && <p className="small enc-bundle-error" role="alert">{pwErrorText}</p>}
          <div className="row wrap">
            <Button
              type="submit"
              size="sm"
              variant="primary"
              icon="download"
              busy={gate.busy("enc-bundle")}
              disabled={Boolean(pwValidation)}
              hint={pwValidation ?? undefined}
            >
              Download encrypted bundle
            </Button>
          </div>
        </form>
      </div>
    </section>
  );
}

const PRIORITY_OPTIONS = [
  { value: 1, label: "1 — Urgent only (overdue loans)" },
  { value: 2, label: "2 — Urgent & out of stock" },
  { value: 3, label: "3 — Low stock & critical check-ups (default)" },
  { value: 4, label: "4 — Routine check-ups included" },
  { value: 5, label: "5 — Out-of-place items included" },
  { value: 6, label: "6 — All reminders (including warranties)" },
];

function RemindersSection() {
  const { toast, fail } = useApp();
  const q = useApi<ReminderConfig>("/api/reminders/config");
  const itemsQ = useApi<Item[]>("/api/items", ["items"]);
  const gate = useGate();
  const [enabled, setEnabled] = useState(false);
  const [intervalMinutes, setIntervalMinutes] = useState(60);
  const [minPriority, setMinPriority] = useState(3);
  const [mutedKinds, setMutedKinds] = useState<string[]>([]);
  const [webhookDraft, setWebhookDraft] = useState("");
  const [webhookDirty, setWebhookDirty] = useState(false);
  const [dispatchResult, setDispatchResult] = useState<ReminderDispatchResult | null>(null);
  const itemNames = useMemo(() => new Map((itemsQ.data ?? []).map((i) => [i.id, i.name])), [itemsQ.data]);

  useEffect(() => {
    if (!q.data) return;
    setEnabled(Boolean(q.data.enabled));
    setIntervalMinutes(Number(q.data.interval_minutes) || 60);
    setMinPriority(Number(q.data.min_priority) || 3);
    setMutedKinds(Array.isArray(q.data.muted_kinds) ? q.data.muted_kinds : []);
    setWebhookDirty(false);
    setWebhookDraft("");
  }, [q.data]);

  async function save(e: React.FormEvent) {
    e.preventDefault();
    await gate.run("rem-save", async () => {
      try {
        const body = buildReminderPatch({
          enabled,
          interval_minutes: intervalMinutes,
          min_priority: minPriority,
          webhookDirty,
          webhookDraft,
          muted_kinds: mutedKinds,
        });
        await api.patch<ReminderConfig>("/api/reminders/config", body);
        setWebhookDirty(false);
        setWebhookDraft("");
        toast("Saved reminder settings.");
        q.reload();
      } catch (err) {
        fail(err);
      }
    });
  }

  async function clearSnooze(entry: SnoozedEntry) {
    await gate.run(`unsnooze:${entry.key}`, async () => {
      try {
        await api.post<ReminderConfig>("/api/reminders/snooze", {
          kind: entry.kind,
          item_id: entry.item_id,
          clear: true,
        });
        toast(`Cleared snooze for ${itemNames.get(entry.item_id) ?? entry.item_id}.`);
        q.reload();
      } catch (err) {
        fail(err);
      }
    });
  }

  async function clearWebhook() {
    await gate.run("rem-clear-hook", async () => {
      try {
        await api.patch<ReminderConfig>("/api/reminders/config", { webhook_url: null });
        setWebhookDirty(false);
        setWebhookDraft("");
        toast("Cleared webhook URL.");
        q.reload();
      } catch (err) {
        fail(err);
      }
    });
  }

  async function dispatch(dryRun: boolean) {
    await gate.run(dryRun ? "rem-preview" : "rem-send", async () => {
      try {
        const r = await api.post<ReminderDispatchResult>("/api/reminders/dispatch", {
          dry_run: dryRun,
          force: true,
          min_priority: minPriority,
        });
        setDispatchResult(r);
        if (r.delivered) {
          toast(`Sent ${r.count} ${r.count === 1 ? "reminder" : "reminders"} (HTTP ${r.status_code ?? 200}).`);
          q.reload();
        } else if (!dryRun && r.skipped_reason === "no_webhook_configured") {
          toast("No webhook configured yet — showing digest preview instead.");
        }
      } catch (err) {
        fail(err);
      }
    });
  }

  return (
    <section className="panel pack-panel" aria-labelledby="reminders-settings-title">
      <div className="panel-head">
        <h2 className="panel-title" id="reminders-settings-title">Proactive Reminders</h2>
        <a className="small" href="#/organise">Review active reminders →</a>
      </div>

      <Async q={q} inline skeleton={<Skeleton variant="line" count={2} label="Loading reminder settings" />}>{(cfg) => {
        const hook = webhookState(cfg);
        const sendDisabled = !hook.configured || webhookDirty;
        const sendHint = webhookDirty
          ? "Save your webhook changes first"
          : !hook.configured
            ? "Save a webhook URL first"
            : undefined;
        const snoozedEntries = parseSnoozedEntries(cfg.snoozed);
        return (
          <div className="stack">
            <form className="form" onSubmit={(e) => void save(e)}>
              <label className="check-field">
                <input type="checkbox" checked={enabled} onChange={(e) => setEnabled(e.target.checked)} />
                <span>Enable background reminder scheduler</span>
              </label>

              <div className="field-row">
                <label className="field">
                  <span>Check interval (minutes)</span>
                  <input className="input" type="number" min={5} max={10080} value={intervalMinutes}
                    onChange={(e) => setIntervalMinutes(Number(e.target.value) || 60)} />
                </label>
                <label className="field">
                  <span>Minimum priority</span>
                  <select className="select" value={minPriority} onChange={(e) => setMinPriority(Number(e.target.value))}>
                    {PRIORITY_OPTIONS.map((o) => <option key={o.value} value={o.value}>{o.label}</option>)}
                  </select>
                </label>
              </div>

              <label className="field">
                <span className="row">
                  <span>Webhook URL <em className="muted">(Slack, Discord, ntfy, or generic HTTP POST)</em></span>
                  <Pill tone={hook.configured ? "ok" : undefined}>{hook.configured ? "Configured" : "Not configured"}</Pill>
                </span>
                <input className="input" type="url" value={webhookDraft}
                  placeholder={hook.configured ? "Leave blank to keep current webhook" : "https://ntfy.sh/your-topic"}
                  onChange={(e) => { setWebhookDraft(e.target.value); setWebhookDirty(true); }} />
                {hook.configured && !webhookDirty && (
                  <span className="small muted">
                    Current webhook: {hook.displayUrl ? <Mono>{hook.displayUrl}</Mono> : "saved on server (masked)"}
                    {" · "}
                    <button type="button" className="link-btn" disabled={gate.busy("rem-clear-hook")} onClick={() => void clearWebhook()}>
                      Clear webhook
                    </button>
                  </span>
                )}
                {hook.configured && webhookDirty && (
                  <span className="small muted">
                    Unsaved webhook draft. Save before sending{" · "}
                    <button type="button" className="link-btn" onClick={() => { setWebhookDraft(""); setWebhookDirty(false); }}>
                      Discard draft
                    </button>
                  </span>
                )}
              </label>

              <fieldset className="reminder-kinds">
                <legend className="sub-title">Included reminder kinds</legend>
                <p className="small muted">Uncheck a kind to mute it in Organise, digest previews, and webhook deliveries.</p>
                <div className="reminder-kinds-grid">
                  {REMINDER_KIND_META.map((k) => (
                    <label key={k.id} className="check-field">
                      <input
                        type="checkbox"
                        checked={!mutedKinds.includes(k.id)}
                        onChange={() => setMutedKinds((cur) => toggleMutedKind(cur, k.id))}
                      />
                      <span>{k.label}</span>
                    </label>
                  ))}
                </div>
              </fieldset>

              <div className="row wrap">
                <Button type="submit" size="sm" variant="primary" busy={gate.busy("rem-save")}>Save settings</Button>
                <Button size="sm" busy={gate.busy("rem-preview")} onClick={() => void dispatch(true)}>Preview digest</Button>
                <Button size="sm" busy={gate.busy("rem-send")} disabled={sendDisabled} hint={sendHint} onClick={() => void dispatch(false)}>
                  Send now
                </Button>
              </div>
            </form>

            {dispatchResult && (
              <div className="card-well stack" role="status">
                <div className="row wrap">
                  <b>{dispatchResult.summary}</b>
                  {dispatchResult.delivered && <Pill tone="ok">Delivered ({dispatchResult.status_code})</Pill>}
                  {!dispatchResult.delivered && dispatchResult.skipped_reason && <Pill>{dispatchResult.skipped_reason}</Pill>}
                </div>
                {dispatchResult.reminders.length > 0 && (
                  <ul className="plain small">
                    {dispatchResult.reminders.slice(0, 10).map((r) => (
                      <li key={`${r.kind}:${r.item_id}`}>
                        <a href={`#/item/${r.item_id}`}>{r.title}</a> <span className="muted">— {r.detail}</span>
                      </li>
                    ))}
                  </ul>
                )}
              </div>
            )}

            <div className="settings-subgroup">
              <h3 className="sub-title">Snoozed reminders <Count n={snoozedEntries.length} /></h3>
              {snoozedEntries.length === 0 ? (
                <EmptyState inline icon="check" title="No snoozed reminders." />
              ) : (
                <ul className="snooze-list">
                  {snoozedEntries.map((entry) => {
                    const itemName = itemNames.get(entry.item_id) ?? entry.item_id;
                    return (
                      <li key={entry.key} className="snooze-row">
                        <span className="snooze-row-main">
                          <a href={`#/item/${entry.item_id}`}>{itemName}</a>
                          <Pill>{entry.kindLabel}</Pill>
                          <span className="small muted">until {when(entry.until)}</span>
                        </span>
                        <Button
                          size="sm"
                          variant="ghost"
                          busy={gate.busy(`unsnooze:${entry.key}`)}
                          aria-label={`Clear snooze for ${itemName} (${entry.kindLabel})`}
                          onClick={() => void clearSnooze(entry)}
                        >
                          Clear
                        </Button>
                      </li>
                    );
                  })}
                </ul>
              )}
            </div>

            <div className="settings-subgroup">
              <h3 className="sub-title">Delivery history <Count n={cfg.history.length} /></h3>
              {cfg.history.length === 0 ? (
                <EmptyState inline icon="history" title="No reminder deliveries yet." />
              ) : (
                <div className="table-wrap">
                  <table className="table compact">
                    <thead><tr><th>Sent</th><th>Reminders</th><th>Status</th><th>Digest</th></tr></thead>
                    <tbody>
                      {cfg.history.map((h) => (
                        <tr key={`${h.sent_at}-${h.digest_hash}`}>
                          <td>{when(h.sent_at)}</td>
                          <td className="tabular">{h.count}</td>
                          <td><Pill tone={h.status_code >= 200 && h.status_code < 300 ? "ok" : "warn"}>{h.status_code}</Pill></td>
                          <td><Mono>{h.digest_hash}</Mono></td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              )}
            </div>
          </div>
        );
      }}</Async>
    </section>
  );
}

function IntegrationsSection() {
  const { openLog } = useApp();
  const gate = useGate();
  const [runTarget, setRunTarget] = useState<RunTarget | null>(null);
  const calFile = useRef<HTMLInputElement>(null);
  const tlFile = useRef<HTMLInputElement>(null);
  const [calText, setCalText] = useState("");
  const [calError, setCalError] = useState<string | null>(null);
  const [calResult, setCalResult] = useState<CalendarSuggestResponse | null>(null);
  const [tlText, setTlText] = useState("");
  const [tlError, setTlError] = useState<string | null>(null);
  const [tlResult, setTlResult] = useState<TimelineSuggestResponse | null>(null);

  async function suggestCalendar(raw = calText) {
    setCalError(null);
    const trimmed = raw.trim();
    if (!trimmed) return;
    await gate.run("cal-suggest", async () => {
      try {
        let body: { ics?: string; events?: Record<string, unknown>[] };
        if (trimmed.startsWith("{") || trimmed.startsWith("[")) {
          const parsed = JSON.parse(trimmed) as unknown;
          const events = Array.isArray(parsed)
            ? parsed
            : Array.isArray((parsed as { events?: unknown }).events)
              ? (parsed as { events: Record<string, unknown>[] }).events
              : [parsed];
          body = { events: events as Record<string, unknown>[] };
        } else {
          body = { ics: trimmed };
        }
        setCalResult(await api.post<CalendarSuggestResponse>("/api/integrations/calendar/suggest", body));
      } catch (err) {
        setCalResult(null);
        setCalError(err instanceof ApiError ? err.detail : errorText(err));
      }
    });
  }

  async function suggestTimeline(raw = tlText) {
    setTlError(null);
    const trimmed = raw.trim();
    if (!trimmed) return;
    await gate.run("tl-suggest", async () => {
      try {
        const payload = JSON.parse(trimmed) as Record<string, unknown>;
        setTlResult(await api.post<TimelineSuggestResponse>("/api/integrations/timeline/suggest", { payload }));
      } catch (err) {
        setTlResult(null);
        setTlError(err instanceof ApiError ? err.detail : errorText(err));
      }
    });
  }

  async function pickFile(file: File | undefined, onText: (text: string) => void, onErr: (msg: string) => void) {
    if (!file) return;
    if (file.size > 500_000) {
      onErr("File is too large (500 KB maximum).");
      return;
    }
    const text = await file.text();
    onText(text);
  }

  return (
    <section className="panel pack-panel" aria-labelledby="integrations-title">
      <div className="panel-head">
        <h2 className="panel-title" id="integrations-title">Calendar &amp; Timeline Integrations</h2>
        <a className="btn btn-secondary btn-small" href="/api/integrations/calendar.ics" download="lastseen-reminders.ics">
          <Icon name="download" size="sm" />Download .ics feed
        </a>
      </div>
      <p className="small muted">
        Export due loans, expiring warranties, and check-ups as an RFC 5545 calendar feed. Import suggestions are strictly
        read-only — nothing is changed automatically.
      </p>

      <div className="two-col">
        <div className="settings-subgroup">
          <h3 className="sub-title">Calendar packing suggestions (.ics or JSON)</h3>
          <textarea className="input journal-text" rows={4} value={calText} spellCheck={false}
            placeholder={"BEGIN:VEVENT\nSUMMARY:Weekend trip\nLOCATION:Airport\nEND:VEVENT"}
            onChange={(e) => { setCalText(e.target.value); setCalResult(null); setCalError(null); }} />
          <div className="row wrap">
            <Button size="sm" variant="primary" busy={gate.busy("cal-suggest")} disabled={!calText.trim()}
              onClick={() => void suggestCalendar()}>Suggest packing lists</Button>
            <Button size="sm" icon="upload" onClick={() => calFile.current?.click()}>Choose file…</Button>
            <input ref={calFile} type="file" className="sr-only" accept=".ics,.json,text/calendar,application/json"
              onChange={(e) => {
                void pickFile(e.target.files?.[0], (t) => { setCalText(t); void suggestCalendar(t); }, setCalError);
                e.target.value = "";
              }} />
          </div>
          {calError && <p className="small bulk-problem" role="alert">{calError}</p>}
          {calResult && (
            <div className="card-well stack" role="status">
              <p className="small">Scanned <b>{calResult.events_scanned}</b> events · {calResult.suggestions.length} matching {calResult.suggestions.length === 1 ? "suggestion" : "suggestions"}.</p>
              {calResult.suggestions.map((s, idx) => (
                <div key={`${s.event}-${idx}`} className="small">
                  <b>{s.event}</b>{s.start ? <span className="muted"> ({s.start})</span> : null}
                  <div className="row wrap">
                    {s.matched_lists.map((l) => (
                      <Chip key={l.id} href="#/lists" title={`Open packing list ${l.name}`}>
                        List: {l.name} ({l.item_count})
                      </Chip>
                    ))}
                    {s.matched_routines.map((r) => (
                      <Chip key={r.id} onClick={() => setRunTarget({ id: r.id, name: r.name })} title={`Preview ${r.name} routine before running`}>
                        Run: {r.name}
                      </Chip>
                    ))}
                  </div>
                </div>
              ))}
            </div>
          )}
        </div>

        <div className="settings-subgroup">
          <h3 className="sub-title">Google Maps Timeline visit suggestions (JSON)</h3>
          <textarea className="input journal-text" rows={4} value={tlText} spellCheck={false}
            placeholder={'{\n  "timelineObjects": [\n    { "placeVisit": { "location": { "name": "Gym" } } }\n  ]\n}'}
            onChange={(e) => { setTlText(e.target.value); setTlResult(null); setTlError(null); }} />
          <div className="row wrap">
            <Button size="sm" variant="primary" busy={gate.busy("tl-suggest")} disabled={!tlText.trim()}
              onClick={() => void suggestTimeline()}>Suggest visits</Button>
            <Button size="sm" icon="upload" onClick={() => tlFile.current?.click()}>Choose JSON…</Button>
            <input ref={tlFile} type="file" className="sr-only" accept=".json,application/json"
              onChange={(e) => {
                void pickFile(e.target.files?.[0], (t) => { setTlText(t); void suggestTimeline(t); }, setTlError);
                e.target.value = "";
              }} />
          </div>
          {tlError && <p className="small bulk-problem" role="alert">{tlError}</p>}
          {tlResult && (
            <div className="card-well stack" role="status">
              <p className="small">
                Scanned <b>{tlResult.total_visits}</b> visits · {tlResult.suggestions.length} matched · {tlResult.unmatched_count} unmatched.
              </p>
              {tlResult.suggestions.map((s, idx) => (
                <div key={`${s.visited}-${idx}`} className="small stack">
                  <div>
                    <b>{s.visited}</b> <span className="muted">— {s.suggested_action}</span>
                  </div>
                  <div className="row wrap">
                    {s.matched_place && (
                      <>
                        <a href={`#/place/${s.matched_place.id}`}>{s.matched_place.phrase}</a>
                        <Button
                          size="sm"
                          variant="ghost"
                          icon="plus"
                          onClick={() => openLog(undefined, undefined, "seen", {
                            places: [{ id: s.matched_place!.id, phrase: s.matched_place!.phrase }],
                          })}
                        >
                          Log sighting…
                        </Button>
                      </>
                    )}
                    {s.matched_routine && (
                      <Chip
                        onClick={() => setRunTarget({ id: s.matched_routine!.id, name: s.matched_routine!.name })}
                        title={`Preview ${s.matched_routine!.name} routine before running`}
                      >
                        Run: {s.matched_routine!.name}
                      </Chip>
                    )}
                  </div>
                </div>
              ))}
            </div>
          )}
        </div>
      </div>
      <RunSheet routine={runTarget} onClose={() => setRunTarget(null)} />
    </section>
  );
}

function RemoteAccessSection() {
  const { toast, fail } = useApp();
  const q = useApi<AccessStatus>("/api/system/access");
  const placesQ = useApi<Place[]>("/api/locations", ["places"]);
  const people = useMemo(() => householdPeople(placesQ.data), [placesQ.data]);
  const [actor, setActor] = useState(() => readActor());
  const [savedActor, setSavedActor] = useState(() => readActor());

  function persistActor(next: string) {
    saveActor(next);
    const cleaned = next.trim();
    setActor(cleaned);
    setSavedActor(cleaned);
    toast(cleaned ? `Writes from this browser will be attributed to ${cleaned}.` : "Cleared local household actor name.");
  }

  async function copyText(val: string, msg: string) {
    try {
      await copyToClipboard(val, "This browser won't copy from here. Select the command instead.");
      toast(msg);
    } catch (e) {
      fail(e);
    }
  }

  return (
    <section className="panel pack-panel" aria-labelledby="access-settings-title">
      <h2 className="panel-title" id="access-settings-title">Remote Access &amp; Household Actor</h2>

      {onAPhone() ? <p className="small muted">Changes from this phone are signed with the name it was paired under. You can change that name on your computer, under Your phone.</p> : (
      <div className="settings-subgroup">
        <h3 className="sub-title">Household actor (this browser)</h3>
        <p className="small muted">
          When set, write requests from this browser send <code>X-Lastseen-Actor</code> so git commits record who made the change.
          Stored in this browser&apos;s <code>localStorage</code> only.
        </p>
        <form className="row wrap" onSubmit={(e) => { e.preventDefault(); persistActor(actor); }}>
          <input className="input actor-input" value={actor} maxLength={60}
            aria-label="Household actor name" placeholder="e.g. Alex"
            onChange={(e) => setActor(e.target.value)} />
          <Button type="submit" size="sm" variant="primary" disabled={actor.trim() === savedActor}>Save actor</Button>
          {savedActor && (
            <Button size="sm" variant="ghost" onClick={() => persistActor("")}>Clear</Button>
          )}
          {savedActor && <Pill tone="ok">By: {savedActor}</Pill>}
        </form>
        {people.length > 0 && (
          <div className="chip-cloud" role="group" aria-label="Quick-pick from People in Places">
            <span className="small muted">People:</span>
            {people.map((p) => (
              <Chip
                key={p.id}
                pressed={savedActor === p.name}
                onClick={() => persistActor(p.name)}
                title={`Set household actor to ${p.name}`}
              >
                {p.name}
              </Chip>
            ))}
          </div>
        )}
      </div>
      )}

      <Async q={q} inline skeleton={<Skeleton variant="line" count={2} label="Loading remote access status" />}>{(a) => (
        <div className="stack">
          <div className="row wrap">
            <Pill tone={a.remote_enabled ? "ok" : undefined}>{a.remote_enabled ? "Remote hosts enabled" : "Loopback only"}</Pill>
            <Pill tone={a.api_token_configured ? "ok" : undefined}>{a.api_token_configured ? "Bearer token set" : "No API token set"}</Pill>
            <span className="small muted">
              Allowed hosts: {a.allowed_hosts.length ? a.allowed_hosts.join(", ") : a.loopback.join(", ")}
            </span>
          </div>
          <div className="stack">
            <div>
              <span className="eyebrow">Tailscale serve</span>
              <div className="command">
                <code className="command-text card-well">{a.tailscale_commands.serve}</code>
                <Button size="sm" icon="copy" onClick={() => void copyText(a.tailscale_commands.serve, "Copied Tailscale serve command")}>Copy</Button>
              </div>
            </div>
            <div>
              <span className="eyebrow">Start with Tailnet hosts (macOS / Linux)</span>
              <div className="command">
                <code className="command-text card-well">{a.tailscale_commands.env_unix}</code>
                <Button size="sm" icon="copy" onClick={() => void copyText(a.tailscale_commands.env_unix, "Copied Unix command")}>Copy</Button>
              </div>
            </div>
            <div>
              <span className="eyebrow">Start with Tailnet hosts (PowerShell)</span>
              <div className="command">
                <code className="command-text card-well">{a.tailscale_commands.env_powershell}</code>
                <Button size="sm" icon="copy" onClick={() => void copyText(a.tailscale_commands.env_powershell, "Copied PowerShell command")}>Copy</Button>
              </div>
            </div>
          </div>
          <p><a href="#/phone">Your phone</a> has the steps from here to an icon on your home screen, and the phones that may come in.</p>
          <p className="small muted">
            PWA manifest: <a href={a.pwa_manifest}>{a.pwa_manifest}</a>
          </p>
        </div>
      )}</Async>
    </section>
  );
}

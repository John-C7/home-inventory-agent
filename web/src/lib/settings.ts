import type { Item, JobList, Place, ReminderConfig, ReminderItem, StillRunning } from "../types";

export type ReminderKind = ReminderItem["kind"];

export const REMINDER_KIND_META: readonly { id: ReminderKind; label: string }[] = [
  { id: "overdue_loan", label: "Overdue loans" },
  { id: "low_stock", label: "Low stock" },
  { id: "checkup_due", label: "Critical check-ups due" },
  { id: "out_of_place", label: "Out of place" },
  { id: "warranty_expiring", label: "Expiring warranties" },
] as const;

const VALID_REMINDER_KINDS = new Set<string>(REMINDER_KIND_META.map((k) => k.id));
const REMINDER_KIND_LABELS = new Map<string, string>(REMINDER_KIND_META.map((k) => [k.id, k.label]));

export interface SnoozedEntry {
  key: string;
  kind: ReminderKind | string;
  kindLabel: string;
  item_id: string;
  until: string;
}

export function formatBytes(bytes: number): string {
  if (bytes < 1024) return `${bytes} B`;
  if (bytes < 1024 * 1024) return `${(bytes / 1024).toFixed(1)} KB`;
  return `${(bytes / (1024 * 1024)).toFixed(2)} MB`;
}

/** Graceful helper for both masked (`webhook_configured: true`, `webhook_url: "https://host/•••"`)
 * and unmasked reminder configs. */
export function webhookState(cfg: Pick<ReminderConfig, "webhook_url" | "webhook_configured">): {
  configured: boolean;
  displayUrl: string | null;
} {
  const raw = (cfg.webhook_url ?? "").trim() || null;
  const configured = typeof cfg.webhook_configured === "boolean" ? cfg.webhook_configured : Boolean(raw);
  return { configured, displayUrl: configured ? raw : null };
}

/** Build the PATCH body for `/api/reminders/config`, sending `webhook_url` only when the user
 * actually edited it so saving interval/enabled/priority/muted_kinds never overwrites or resends a masked URL. */
export function buildReminderPatch(opts: {
  enabled: boolean;
  interval_minutes: number;
  min_priority: number;
  webhookDirty: boolean;
  webhookDraft: string;
  muted_kinds?: readonly string[];
}): Record<string, unknown> {
  const body: Record<string, unknown> = {
    enabled: opts.enabled,
    interval_minutes: opts.interval_minutes,
    min_priority: opts.min_priority,
  };
  if (opts.muted_kinds !== undefined) {
    body.muted_kinds = [...new Set(opts.muted_kinds)];
  }
  if (opts.webhookDirty) {
    body.webhook_url = opts.webhookDraft.trim() || null;
  }
  return body;
}

/** Toggle a reminder kind inside `muted_kinds`, dropping unknown ids and duplicates. */
export function toggleMutedKind(muted: readonly string[], kind: ReminderKind): ReminderKind[] {
  const valid = [...new Set(muted)].filter((k): k is ReminderKind => VALID_REMINDER_KINDS.has(k));
  if (valid.includes(kind)) {
    return valid.filter((k) => k !== kind);
  }
  return [...valid, kind];
}

/** Parse active (future) snooze entries sorted soonest-expiry first, skipping expired or malformed keys. */
export function parseSnoozedEntries(
  snoozed: Record<string, string> | undefined,
  nowMs = Date.now(),
): SnoozedEntry[] {
  const entries: SnoozedEntry[] = [];
  for (const [key, until] of Object.entries(snoozed ?? {})) {
    const sep = key.indexOf(":");
    if (sep <= 0 || sep === key.length - 1) continue;
    const exp = Date.parse(until);
    if (Number.isNaN(exp) || exp <= nowMs) continue;
    const kind = key.slice(0, sep);
    const item_id = key.slice(sep + 1);
    const kindLabel = REMINDER_KIND_LABELS.get(kind) ?? kind.replace(/_/g, " ");
    entries.push({ key, kind, kindLabel, item_id, until });
  }
  return entries.sort((a, b) => Date.parse(a.until) - Date.parse(b.until));
}

/** Validate encrypted backup bundle passphrase & confirmation without trimming whitespace. */
export function validateBundlePassphrase(passphrase: string, confirm: string): string | null {
  if (passphrase.length === 0) return "Enter a passphrase.";
  if (passphrase.length < 8) return "Use at least 8 characters.";
  if (passphrase.length > 256) return "Use 256 characters or fewer.";
  if (confirm !== passphrase) return "Passphrases do not match.";
  return null;
}

function sanitizeFilename(raw: string): string {
  // Strip directory separators and control characters (0x00–0x1F, 0x7F).
  let out = "";
  for (const ch of raw) {
    const code = ch.charCodeAt(0);
    if (code <= 0x1f || code === 0x7f || ch === "/" || ch === "\\") continue;
    out += ch;
  }
  const trimmed = out.trim();
  if (!trimmed || trimmed === "." || trimmed === "..") return "";
  return trimmed;
}

/** Extract and sanitize a download filename from a `Content-Disposition` header. */
export function parseDownloadFilename(disposition: string | null, fallback: string): string {
  if (!disposition) return fallback;
  let candidate: string | null = null;

  const extMatch = /filename\*\s*=\s*UTF-8''([^;\s]+)/i.exec(disposition);
  if (extMatch) {
    try {
      candidate = decodeURIComponent(extMatch[1]);
    } catch {
      candidate = null;
    }
  }
  if (candidate === null) {
    const quotedMatch = /filename\s*=\s*"([^"]*)"/i.exec(disposition);
    if (quotedMatch) {
      candidate = quotedMatch[1];
    } else {
      const bareMatch = /filename\s*=\s*([^;\s]+)/i.exec(disposition);
      if (bareMatch) candidate = bareMatch[1];
    }
  }
  if (candidate === null) return fallback;
  const cleaned = sanitizeFilename(candidate);
  return cleaned || fallback;
}

/** Format `lastseen-world-YYYYMMDD.bundle.enc` using local calendar date. */
export function defaultEncryptedBundleFilename(date = new Date()): string {
  const yyyy = String(date.getFullYear());
  const mm = String(date.getMonth() + 1).padStart(2, "0");
  const dd = String(date.getDate()).padStart(2, "0");
  return `lastseen-world-${yyyy}${mm}${dd}.bundle.enc`;
}

/** Recursively extract unique `kind === "person"` nodes from a Place tree, sorted alphabetically. */
export function householdPeople(places: readonly Place[] | undefined): { id: string; name: string }[] {
  const seen = new Set<string>();
  const out: { id: string; name: string }[] = [];
  function walk(nodes: readonly Place[] | undefined) {
    if (!nodes) return;
    for (const node of nodes) {
      if (node.kind === "person" && !seen.has(node.id)) {
        const name = node.name.trim();
        if (name) {
          seen.add(node.id);
          out.push({ id: node.id, name });
        }
      }
      if (node.children?.length) walk(node.children);
    }
  }
  walk(places);
  return out.sort((a, b) => a.name.localeCompare(b.name));
}

/** Guarded clipboard write with proper `this` binding and a clear fallback error on unsupported origins. */
export async function copyToClipboard(
  text: string,
  fallbackMessage = "This browser won't copy from here. Select and copy the text manually.",
): Promise<void> {
  const write = globalThis.navigator?.clipboard?.writeText;
  if (typeof write !== "function") {
    throw new Error(fallbackMessage);
  }
  await write.call(globalThis.navigator.clipboard, text);
}

/** Build the origin-aware curl command for the HTTP Agent Bridge briefing endpoint. */
export function agentBriefingCommand(origin?: string): string {
  const raw = origin?.trim();
  const base = !raw || raw === "null" ? "http://127.0.0.1:8000" : raw.replace(/\/+$/, "");
  return `curl -s ${base || "http://127.0.0.1:8000"}/api/agent/briefing`;
}

/** Split reminders & stale items so out-of-place stays only in OutOfPlace and critical items
 * already shown as `checkup_due` reminders are not duplicated inside the Stale panel. */
export function dedupeOrganiseQueues(
  reminders: readonly ReminderItem[] | undefined,
  stale: readonly Item[],
): { activeReminders: ReminderItem[]; dedupedStale: Item[] } {
  const activeReminders = (reminders ?? []).filter((r) => r.kind !== "out_of_place");
  const checkupIds = new Set(
    activeReminders.filter((r) => r.kind === "checkup_due").map((r) => r.item_id),
  );
  const dedupedStale = stale.filter((i) => !checkupIds.has(i.id));
  return { activeReminders, dedupedStale };
}

/** Format a copyable shopping/restock checklist from low-stock items. */
export function buildRestockList(items: readonly Item[]): string {
  const low = items.filter(
    (i) =>
      !i.archived &&
      i.inventory?.quantity != null &&
      i.inventory?.min_quantity != null &&
      i.inventory.quantity <= i.inventory.min_quantity,
  );
  return low
    .map((i) => {
      const qty = i.inventory!.quantity!;
      const min = i.inventory!.min_quantity!;
      const unit = i.inventory?.unit ? ` ${i.inventory.unit}` : "";
      const where = i.location?.phrase ? ` — ${i.location.phrase}` : "";
      return `- ${i.name} (${qty}/${min}${unit})${where}`;
    })
    .join("\n");
}

export function isStillRunning(r: object): r is StillRunning {
  return "job" in r;
}

export interface JobLine {
  kind: string;
  label: string;
  state: string;
  tone: "ok" | "warn" | "crit" | "accent" | undefined;
  detail: string;
}

/** One line for each kind of slow work: what it's doing now, or else how it went last (spec 057). */
export function jobLines(list: JobList, when: (iso: string) => string): JobLine[] {
  return list.kinds.map(({ kind, label, last }) => {
    const base = { kind, label };
    const waiting = list.waiting.find((j) => j.kind === kind);
    if (list.running?.kind === kind) return { ...base, state: "Running", tone: "accent" as const, detail: "" };
    if (waiting?.tries && waiting.not_before) {
      return { ...base, state: "Failed", tone: "warn" as const, detail: `${last?.detail ?? ""} Trying again after ${when(waiting.not_before)}.`.trim() };
    }
    if (waiting) return { ...base, state: "Waiting", tone: "accent" as const, detail: "" };
    if (!last) return { ...base, state: "Not yet", tone: undefined, detail: "" };
    if (last.ok) return { ...base, state: "OK", tone: "ok" as const, detail: `${last.detail} ${when(last.finished_at)}`.trim() };
    const worked = last.last_ok_at ? ` It last worked ${when(last.last_ok_at)}.` : "";
    return { ...base, state: "Failed", tone: "crit" as const, detail: `${last.detail} ${when(last.finished_at)}.${worked}` };
  });
}

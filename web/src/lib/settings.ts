import type { Item, ReminderConfig, ReminderItem } from "../types";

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
 * actually edited it so saving interval/enabled/priority never overwrites or resends a masked URL. */
export function buildReminderPatch(opts: {
  enabled: boolean;
  interval_minutes: number;
  min_priority: number;
  webhookDirty: boolean;
  webhookDraft: string;
}): Record<string, unknown> {
  const body: Record<string, unknown> = {
    enabled: opts.enabled,
    interval_minutes: opts.interval_minutes,
    min_priority: opts.min_priority,
  };
  if (opts.webhookDirty) {
    body.webhook_url = opts.webhookDraft.trim() || null;
  }
  return body;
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

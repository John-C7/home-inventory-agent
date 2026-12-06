import { api } from "../api";
import { useApp } from "../app-context";
import { useGate } from "../lib/undo";
import { Icon } from "./ui";

/** ☆ / ★: pin a thing to Find's landing page (spec 030). One catalogue commit (`item: pin House keys`); the
 * message's Undo edits it back, like every catalogue edit. */
export function PinToggle({ item }: { item: { id: string; name: string; pinned?: true | null } }) {
  const { changed, fail } = useApp();
  const gate = useGate();
  const on = !!item.pinned;
  const path = `/api/items/${encodeURIComponent(item.id)}`;

  function toggle() {
    void gate.run("pin", async () => {
      try {
        const r = await api.patch<{ commit: string | null }>(path, { pinned: !on });
        changed(on ? `Unpinned ${item.name}` : `Pinned ${item.name} to Find`, {
          scopes: ["items"],
          undo: r.commit ? {
            run: () => api.patch(path, { pinned: on }),
            done: on ? `Pinned ${item.name} again` : `Unpinned ${item.name}`,
            scopes: ["items"],
          } : undefined,
        });
      } catch (e) {
        fail(e, toggle);
      }
    });
  }

  const label = on ? `Unpin ${item.name}` : `Pin ${item.name} to Find`;
  return (
    <button type="button" className="icon-btn pin-toggle" aria-pressed={on} aria-label={label} title={label}
      disabled={gate.busy("pin")} aria-busy={gate.busy("pin") || undefined} onClick={toggle}>
      <Icon name="star" />
    </button>
  );
}

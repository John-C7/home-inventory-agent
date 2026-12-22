import { useState } from "react";
import { useApi } from "../api";
import { useApp } from "../app-context";
import { ago, when } from "../format";
import { viaChipLabel } from "../lib/gitlog";
import type { Change, CommitDetail, WorldAt } from "../types";
import { DiffView } from "./DiffView";
import { Button, ErrorState, Mono, Pill, Skeleton } from "./ui";

/** One commit, opened (specs 020, 028 and 049): shared by History and Events. */
export type UndoFn = (c: { sha: string }) => void;

export function Blob({ before, after }: { before: string | null; after: string | null }) {
  return (
    <span className="blobs small muted">
      blob <Mono title={before ?? "none"}>{before ? before.slice(0, 7) : "∅"}</Mono> → <Mono title={after ?? "none"}>{after ? after.slice(0, 7) : "∅"}</Mono>
    </span>
  );
}

const ITEM_CHANGE: Record<string, string> = {
  created: "added", deleted: "deleted", archived: "archived", moved: "moved", seen_again: "seen again", edited: "edited",
};

export function CommitView({ sha, onUndo, undoing = false, git }: { sha: string; onUndo?: UndoFn; undoing?: boolean; git: boolean }) {
  const { data, error, reload } = useApi<CommitDetail>(`/api/commits/${encodeURIComponent(sha)}`, "all");
  if (!data && error) return <div className="pad"><ErrorState inline error={error} onRetry={reload} /></div>;
  if (!data) return <div className="pad"><Skeleton variant="list" count={3} label="Opening the change" /></div>;
  return <div className="commit-detail"><CommitBody data={data} onUndo={onUndo} undoing={undoing} git={git} /></div>;
}

/** What one change did. As git (spec 049, History's default): `git show`'s header (commit, parent, when it was
 * committed and when it happened), the whole message with its trailers, then every file with its blobs and a diff, and
 * the outing's way back (or the outing a way back returns from). As a diary: the same changes in words. */
export function CommitBody({ data, onUndo, undoing = false, git }: { data: CommitDetail; onUndo?: UndoFn; undoing?: boolean; git: boolean }) {
  const gitDetails = git;
  const [diff, setDiff] = useState<string | null>(null);
  const [files, setFiles] = useState(false);
  const [travel, setTravel] = useState(false);
  const toggle = (path: string) => setDiff(diff === path ? null : path);
  return (
    <>
      {gitDetails && <GitShowHead data={data} />}
      {gitDetails && data.changes.length > 0 && (
        <p className="small muted files-head">{data.changes.length} {data.changes.length === 1 ? "file" : "files"} changed
          {data.event ? " · an outing is one commit: its line in events/, a sighting per thing and a new blob per object" : ""}</p>
      )}
      <ul className="changes">
        {data.changes.map((c) => (
          <li key={c.path} className={`change change-${c.object}`}>
            {gitDetails ? <ChangeLine c={c} /> : <ChangeWords c={c} />}
            {gitDetails && (
              <span className="change-side">
                <Blob before={c.blob_before} after={c.blob_after} />
                <button type="button" className="link-btn small" onClick={() => toggle(c.path)} aria-expanded={diff === c.path}>{diff === c.path ? "Hide the diff" : "Diff"}</button>
              </span>
            )}
            {gitDetails && diff === c.path && <div className="change-diff"><DiffView commit={data.sha} path={c.path} /></div>}
          </li>
        ))}
      </ul>
      {!gitDetails && data.changes.length > 0 && (
        <details className="file-diff" onToggle={(e) => setFiles((e.currentTarget as HTMLDetailsElement).open)}>
          <summary className="small">File diff (for git users)</summary>
          {files && data.changes.map((c) => (
            <div key={c.path} className="change-diff"><DiffView commit={data.sha} path={c.path} hunks={false} /></div>
          ))}
        </details>
      )}
      <div className="row small commit-foot">
        <span className="muted">
          {gitDetails && <>commit <Mono title={data.sha}>{data.short}</Mono>{data.parent && <> · parent <Mono title={data.parent}>{data.parent.slice(0, 7)}</Mono></>} · </>}
          {when(data.at)} · {ago(data.at)}
        </span>
        {!gitDetails && data.via && (
          <span className="trailer-chip small" title={`Via: ${data.via}`}>{viaChipLabel(data.via)}</span>
        )}
        {!gitDetails && data.by && (
          <a className="trailer-chip small" href={`#/history?by=${encodeURIComponent(data.by)}`} title={`Show changes by ${data.by}`}>
            By: {data.by}
          </a>
        )}
        {data.undone_by && <a className="link-btn" href={`#/history?commit=${data.undone_by}`}>See the undo</a>}
        {data.undoes && <a className="link-btn" href={`#/history?commit=${data.undoes}`}>See what it took back</a>}
        {data.event && !data.undoes && <a className="link-btn" href="#/events">Open on Events</a>}
        {data.way_back_commit && <a className="link-btn" href={`#/history?commit=${data.way_back_commit}`}>See its way back</a>}
        {data.returns_commit && <a className="link-btn" href={`#/history?commit=${data.returns_commit}`}>See the outing it returns from</a>}
        {data.undoable && onUndo && <Button size="sm" icon="undo" busy={undoing} onClick={() => onUndo(data)}>Undo this change</Button>}
        {!data.undoable && data.undo_blocked === "too_old" && <span className="muted">Changes can be undone for a day; log where things are now instead.</span>}
        {!data.undoable && data.undo_blocked === "undo_return_first" && <span className="muted">Undo its way back first.</span>}
        <Button size="sm" onClick={() => setTravel((t) => !t)} aria-expanded={travel}>
          {travel ? "Close" : "Where was everything then?"}</Button>
      </div>
      {travel && <WorldAtView sha={data.sha} />}
    </>
  );
}

/** `git show`'s header and message: the commit and its parent, when it was committed and (spec 049) when it happened,
 * then the subject, the body (a line per object) and the trailers, with the command to see it yourself. */
function GitShowHead({ data }: { data: CommitDetail }) {
  const { toast, fail } = useApp();
  const happened = data.happened_at && data.happened_at.slice(0, 16) !== data.at.slice(0, 16) ? data.happened_at : null;
  async function copy() {
    try {
      if (!navigator.clipboard?.writeText) throw new Error("This browser won't copy from here. Select the command instead.");
      await navigator.clipboard.writeText(data.git_show);
      toast("Copied the git command. Run it from the lastseen folder.");
    } catch (e) {
      fail(e);
    }
  }
  return (
    <div className="git-show">
      <div className="git-show-head small">
        <span><span className="muted">commit</span> <Mono title={data.sha}>{data.sha}</Mono></span>
        {data.parent && <span><span className="muted">parent</span> <a href={`#/history?commit=${data.parent}`}><Mono title={data.parent}>{data.parent.slice(0, 7)}</Mono></a></span>}
        <span><span className="muted">Date</span> {when(data.at)}</span>
        {happened && <span><span className="muted">Happened</span> {when(happened)}</span>}
      </div>
      <pre className="commit-message" tabIndex={0}>{messageBody(data)}</pre>
      {data.trailers.length > 0 && (
        <dl className="trailers small">
          {data.trailers.map(([k, v], idx) => (
            <div key={`${k}-${idx}`}>
              <dt>{k}</dt>
              <dd title={k === "Via" ? viaChipLabel(v) : undefined}>
                {k === "By"
                  ? <a href={`#/history?by=${encodeURIComponent(v)}`} title={`Show changes by ${v}`}><Mono>{v}</Mono></a>
                  : <Mono>{v}</Mono>}
              </dd>
            </div>
          ))}
        </dl>
      )}
      <div className="command small">
        <code className="command-text card-well">{data.git_show}</code>
        <Button size="sm" icon="copy" onClick={copy}>Copy</Button>
      </div>
    </div>
  );
}

/** The message without its trailer block (shown as a list): subject, then the body. */
function messageBody(data: CommitDetail): string {
  return data.body ? `${data.subject}\n\n${data.body}` : data.subject;
}

/** One object's change in words (diary view): "House keys · Where: Key bowl of the entry table, Hall → In the car". */
function ChangeWords({ c }: { c: Change }) {
  if (c.object === "item") {
    return (
      <div className="change-main change-words">
        <span className="change-name-line">
          <a href={`#/item/${c.id}`} className="change-name">{c.name}</a>
          {c.field_changes.length === 0 && <span className="muted small">{ITEM_CHANGE[c.change]}</span>}
          {c.change === "created" && c.field_changes.length > 0 && <Pill tone="accent">added</Pill>}
          {c.change === "archived" && <Pill tone="warn">archived</Pill>}
        </span>
        {c.field_changes.length > 0 && (
          <dl className="field-changes">
            {c.field_changes.map((f) => (
              <div key={f.field} className="field-change">
                <dt>{f.field}</dt>
                <dd>
                  {c.change !== "created" && <><span className={f.before ? "was" : "was muted"}>{f.before ?? "–"}</span>
                    <span aria-hidden="true"> → </span><span className="sr-only"> to </span></>}
                  <b>{f.after ?? "–"}</b>
                </dd>
              </div>
            ))}
          </dl>
        )}
      </div>
    );
  }
  if (c.object === "log") {
    return <span className="change-main"><span className="small change-lines">{c.lines.slice(0, 8).join(" · ") || `${c.added} ${c.added === 1 ? "entry" : "entries"}`}{c.lines.length > 8 ? " …" : ""}</span></span>;
  }
  if (c.object === "list") {
    const parts = [
      ...c.added.map((x) => `added ${x.name}`),
      ...c.removed.map((x) => `removed ${x.name}`),
      ...c.changed.map((x) => `changed ${x.name}`),
    ];
    return <span className="change-main"><span className="small"><b>{NOUN[c.noun] ?? c.noun}</b> · {parts.slice(0, 8).join(" · ") || "reordered"}{parts.length > 8 ? ` +${parts.length - 8} more` : ""}</span></span>;
  }
  if (c.object === "scan") {
    const parts = [c.added && `${c.added} photo${c.added > 1 ? "s" : ""} added`, c.removed && `${c.removed} removed`, c.placed && `${c.placed} placed`].filter(Boolean);
    return <span className="change-main"><span className="small"><b>Photos of {c.name}</b> · {parts.join(", ") || "changed"}</span></span>;
  }
  return <span className="change-main"><span className="small muted">{c.path === "README.md" ? "The diary's notes" : "A file"}</span></span>;
}

const NOUN: Record<string, string> = { category: "Categories", place: "Places", outfit: "Outfits", list: "Lists", routine: "Routines" };

/** git's view of one object's change (with "Show git details" on): the path, blobs and the moved-from → to. */
function ChangeLine({ c }: { c: Change }) {
  if (c.object === "item") {
    return (
      <span className="change-main">
        <a href={`#/item/${c.id}`} className="change-name">{c.name}</a>
        <Pill tone={c.change === "moved" ? "pin" : c.change === "created" ? "accent" : c.change === "seen_again" ? "ok" : undefined}>{ITEM_CHANGE[c.change]}</Pill>
        {c.change === "moved" || c.change === "seen_again" ? (
          <span className="change-move">{c.from?.phrase ?? "never seen"} <span aria-hidden="true">→</span><span className="sr-only">to</span> <b>{c.to?.phrase ?? "never seen"}</b></span>
        ) : c.fields.length > 0 ? <span className="muted small">{c.fields.join(", ")}</span> : null}
      </span>
    );
  }
  if (c.object === "log") {
    return (
      <span className="change-main">
        <Mono>{c.path}</Mono><span className="muted small">+{c.added} {c.added === 1 ? "line" : "lines"}</span>
        {c.lines.length > 0 && <span className="small change-lines">{c.lines.slice(0, 6).join(" · ")}{c.lines.length > 6 ? " …" : ""}</span>}
      </span>
    );
  }
  if (c.object === "list") {
    const parts = [
      ...c.added.map((x) => `added ${x.name}`),
      ...c.removed.map((x) => `removed ${x.name}`),
      ...c.changed.map((x) => `${x.name} (${x.fields.join(", ")})`),
    ];
    return <span className="change-main"><Mono>{c.path}</Mono><span className="small">{parts.slice(0, 8).join(" · ") || "reordered"}{parts.length > 8 ? ` +${parts.length - 8} more` : ""}</span></span>;
  }
  if (c.object === "scan") {
    const parts = [c.added && `${c.added} photo${c.added > 1 ? "s" : ""} added`, c.removed && `${c.removed} removed`, c.placed && `${c.placed} placed`].filter(Boolean);
    return <span className="change-main"><Mono>{c.path}</Mono><span className="small">{c.name}: {parts.join(", ") || "changed"}</span></span>;
  }
  return <span className="change-main"><Mono>{c.path}</Mono></span>;
}

function WorldAtView({ sha }: { sha: string }) {
  const { data, error, reload } = useApi<WorldAt>(`/api/commits/${encodeURIComponent(sha)}/world`, "all");
  const [all, setAll] = useState(false);
  if (!data && error) return <ErrorState inline error={error} onRetry={reload} />;
  if (!data) return <Skeleton variant="list" count={3} label="Reading where everything was" />;
  const shown = all ? data.items : data.items.filter((r) => r.moved_since);
  return (
    <div className="world-at">
      <p className="small"><b>{data.moved_since}</b> of {data.total} things have moved since this change.
        {data.moved_since < data.total && <button type="button" className="link-btn" onClick={() => setAll((a) => !a)}>{all ? "Only what moved" : "Show everything"}</button>}</p>
      {shown.length > 0 && (
        <div className="table-wrap">
          <table className="table small">
            <thead><tr><th scope="col">Thing</th><th scope="col">Then</th><th scope="col">Now</th></tr></thead>
            <tbody>
              {shown.map((r) => (
                <tr key={r.item.id} className={r.moved_since ? "moved" : ""}>
                  <td>{r.item.exists ? <a href={`#/item/${r.item.id}`}>{r.item.name}</a> : r.item.name}</td>
                  <td>{r.then ? r.then.phrase : <span className="muted">never seen</span>}</td>
                  <td>{r.now ? <>{r.now.phrase} <span className="muted">· {ago(r.now.at)}</span></> : <span className="muted">–</span>}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
    </div>
  );
}

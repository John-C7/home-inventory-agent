import { useEffect, useRef, useState } from "react";
import { api, ApiError, errorText, useApi } from "../api";
import { useApp } from "../app-context";
import { Async, Button, Card, Chip, Count, ErrorState, Icon, Pill, Segmented, Skeleton } from "../components/ui";
import {
  contextUrl, DEFAULT_PACK, JOURNAL_STATUS, journalLine, minutesWords, readiness, tokenEstimate, weekRows,
  type PackOptions, type People,
} from "../lib/assistant";
import { useTitle } from "../lib/route";
import { readPref, writePref } from "../lib/theme";
import type { ContextSetup, JournalApplied, JournalPreview, Patterns, StorageStats } from "../types";

const PACK_PREF = "lastseen.pack";

function readPack(): PackOptions {
  try {
    const saved = JSON.parse(readPref(PACK_PREF) ?? "null") as Partial<PackOptions> | null;
    return { ...DEFAULT_PACK, ...(saved ?? {}) };
  } catch {
    return DEFAULT_PACK;
  }
}

/** Use with your AI assistant (spec 046): export what lastseen knows as one file for the chat app on your phone, see
 * the habits it found, and bring the assistant's journal back as changes. */
export function AssistantPage() {
  useTitle("Assistant");
  const [opts, setOpts] = useState<PackOptions>(readPack);
  const patterns = useApi<Patterns>(`/api/patterns?days=${opts.days}`, "all");
  const setup = useApi<ContextSetup>("/api/context/setup");
  const set = (o: Partial<PackOptions>) => setOpts((cur) => {
    const next = { ...cur, ...o };
    writePref(PACK_PREF, JSON.stringify(next));
    return next;
  });

  return (
    <div className="page assistant-page">
      <header className="page-head">
        <div className="assistant-intro">
          <h1>Personal AI Agents &amp; Storage</h1>
          <p className="lead muted">Connect any AI agent directly via the live local MCP server or HTTP Agent API, or export
            <code>LASTSEEN.md</code> for chat apps on your phone. Also monitor and compact git log storage and query caches.</p>
        </div>
      </header>

      <AgentBridgePanel />
      <StorageCachePanel />

      <Async q={patterns} skeleton={<Skeleton variant="answer" count={1} label="Reading your history" />}>{(p) => (
        <Readiness patterns={p} />
      )}</Async>

      <PackPanel opts={opts} set={set} />
      <PhoneSteps setup={setup.data} />
      <Async q={patterns} skeleton={<Skeleton variant="answer" count={2} label="Finding your habits" />}>{(p) => (
        <Learnt patterns={p} />
      )}</Async>
      <JournalImport />
    </div>
  );
}

function formatBytes(bytes: number): string {
  if (bytes < 1024) return `${bytes} B`;
  if (bytes < 1024 * 1024) return `${(bytes / 1024).toFixed(1)} KB`;
  return `${(bytes / (1024 * 1024)).toFixed(2)} MB`;
}

function AgentBridgePanel() {
  const { toast, fail } = useApp();
  const mcpJson = JSON.stringify({
    mcpServers: {
      "home-inventory": {
        command: "uv",
        args: ["run", "--project", "backend", "lastseen", "mcp"],
      },
    },
  }, null, 2);
  const cliCmd = "claude mcp add home-inventory -- uv run --project backend lastseen mcp";
  const httpCmd = "curl -s http://127.0.0.1:8000/api/agent/briefing";

  async function copyText(val: string, msg: string) {
    try {
      await navigator.clipboard.writeText(val);
      toast(msg);
    } catch (e) {
      fail(e);
    }
  }

  return (
    <section className="panel pack-panel" aria-labelledby="agent-bridge-title">
      <h2 className="panel-title" id="agent-bridge-title">Connect Personal AI Agents (Live MCP &amp; HTTP API)</h2>
      <p className="small muted">Any MCP client (Antigravity, Claude Desktop, Claude Code, Cursor, Gemini CLI) or custom
        agent loop (<code>home-inventory-agent</code>) can locate items, inspect containers, check reminders, and propose
        two-step preview→apply commits attributed with <code>Via: mcp</code> / <code>Via: agent</code>.</p>
      <div className="stack">
        <div>
          <span className="eyebrow">MCP config (mcpServers JSON)</span>
          <div className="command">
            <code className="command-text card-well">{mcpJson}</code>
            <Button size="sm" icon="copy" onClick={() => void copyText(mcpJson, "Copied MCP JSON config")}>Copy</Button>
          </div>
        </div>
        <div>
          <span className="eyebrow">Claude Code / CLI</span>
          <div className="command">
            <code className="command-text card-well">{cliCmd}</code>
            <Button size="sm" icon="copy" onClick={() => void copyText(cliCmd, "Copied CLI command")}>Copy</Button>
          </div>
        </div>
        <div>
          <span className="eyebrow">HTTP Agent Bridge (briefing + tool calls)</span>
          <div className="command">
            <code className="command-text card-well">{httpCmd} · POST /api/agent/call (header X-Lastseen: 1)</code>
            <Button size="sm" icon="copy" onClick={() => void copyText(httpCmd, "Copied HTTP endpoint")}>Copy</Button>
          </div>
        </div>
      </div>
    </section>
  );
}

function StorageCachePanel() {
  const { changed, fail } = useApp();
  const q = useApi<StorageStats>("/api/storage/stats", "all");
  const [compacting, setCompacting] = useState(false);

  async function compact() {
    if (compacting) return;
    setCompacting(true);
    try {
      const r = await api.post<{ saved_bytes: number; after: StorageStats["git"] }>("/api/storage/compact");
      changed(`Compacted git logs (saved ${formatBytes(r.saved_bytes)}; ${r.after.packed_objects} packed objects)`, { scopes: ["items"] });
      q.reload();
    } catch (e) {
      fail(e, compact);
    } finally {
      setCompacting(false);
    }
  }

  return (
    <section className="panel pack-panel" aria-labelledby="storage-cache-title">
      <div className="panel-head">
        <h2 className="panel-title" id="storage-cache-title">Git Log Storage &amp; Hot Cache Engine</h2>
        <Button size="sm" variant="primary" busy={compacting} onClick={() => void compact()}>Compact git logs</Button>
      </div>
      <Async q={q} inline skeleton={<Skeleton variant="line" count={2} label="Reading storage stats" />}>{(s) => (
        <div className="stack">
          <div className="tiles">
            <div className="tile"><b>{s.commits}</b><span>git commits</span></div>
            <div className="tile"><b>{formatBytes(s.git.git_bytes)}</b><span>.git ({s.git.loose_objects} loose / {s.git.packed_objects} packed)</span></div>
            <div className="tile"><b>{formatBytes(s.db_bytes)}</b><span>SQLite projection</span></div>
            <div className="tile"><b>{Math.round(s.cache.hit_rate * 100)}%</b><span>cache hit rate ({s.cache.hits} hits / {s.cache.cached_queries} queries)</span></div>
          </div>
          <p className="small muted">
            Working tree: {formatBytes(s.git.working_bytes)} · Commit-graph index: {s.git.commit_graph ? "enabled" : "not built yet (click Compact git logs)"}
            {s.cache.top_queries.length > 0 && ` · Top queries: ${s.cache.top_queries.slice(0, 4).map((t) => `${t.query} (${t.count})`).join(", ")}`}
          </p>
        </div>
      )}</Async>
    </section>
  );
}

function Readiness({ patterns: p }: { patterns: Patterns }) {
  const c = p.coverage;
  const share = readiness(c);
  return (
    <Card className="readiness" aria-label="How much history there is">
      <div className="readiness-head">
        <span className="eyebrow">{c.ready ? "Ready" : "Getting there"}</span>
        <p className="readiness-text">{c.summary}</p>
      </div>
      <div className="meter" role="meter" aria-valuemin={0} aria-valuemax={100} aria-valuenow={Math.round(share * 100)}
        aria-label="History collected for habits">
        <span style={{ width: `${Math.round(share * 100)}%` }} />
      </div>
      <div className="row wrap">
        <Pill tone="ink">{c.span_days} {c.span_days === 1 ? "day" : "days"}</Pill>
        <Pill tone="ink">{c.sightings} sightings</Pill>
        <Pill tone="ink">{c.outings} outings</Pill>
        {c.checks > 0 && <Pill tone="ink">{c.checks} “not there”</Pill>}
      </div>
      {!c.ready && <p className="small muted">You can export now: the file always says where things are. Habits (your week, what
        each outing takes) appear once lastseen has about a week of you logging changes.</p>}
    </Card>
  );
}

function PackPanel({ opts, set }: { opts: PackOptions; set: (o: Partial<PackOptions>) => void }) {
  const { toast, fail } = useApp();
  const [text, setText] = useState<string | null>(null);
  const [error, setError] = useState<ApiError | null>(null);
  const [copying, setCopying] = useState(false);
  const url = contextUrl(opts, "md");

  useEffect(() => {
    let live = true;
    setError(null);
    fetch(url, { headers: { "X-Lastseen": "1" } })
      .then(async (r) => {
        if (!r.ok) throw new ApiError(r.status, "error", (await r.json().catch(() => null))?.detail ?? r.statusText, null);
        return r.text();
      })
      .then((t) => live && setText(t))
      .catch((e: unknown) => live && setError(e instanceof ApiError ? e : new ApiError(0, "error", errorText(e), null)));
    return () => { live = false; };
  }, [url]);

  async function copy() {
    if (!text) return;
    setCopying(true);
    try {
      if (!navigator.clipboard?.writeText) throw new Error("This browser won't copy from here. Download the file instead.");
      await navigator.clipboard.writeText(text);
      toast("Copied LASTSEEN.md. Paste it into your assistant's chat or project.");
    } catch (e) {
      fail(e);
    } finally {
      setCopying(false);
    }
  }

  const lines = text ? text.split("\n").length : 0;
  return (
    <section className="panel pack-panel" aria-labelledby="pack-title">
      <h2 className="panel-title" id="pack-title">Your file</h2>
      <p className="small muted">One Markdown file, <code>LASTSEEN.md</code>: instructions for the assistant, every thing with
        where it is now, your places, your week and your activities. No photos, prices or locations.</p>
      <div className="pack-options">
        <Segmented label="Habits from" value={String(opts.days) as "30" | "90" | "365"} hideLegend={false}
          onChange={(v) => set({ days: Number(v) })}
          options={[{ id: "30", label: "30 days" }, { id: "90", label: "90 days" }, { id: "365", label: "A year" }]} />
        <Segmented label="People you lend to" value={opts.people} hideLegend={false} onChange={(v) => set({ people: v as People })}
          options={[{ id: "names", label: "Names" }, { id: "initials", label: "Initials" }, { id: "hide", label: "Leave out" }]} />
        <label className="check-field">
          <input type="checkbox" checked={opts.notes} onChange={(e) => set({ notes: e.target.checked })} />
          <span>Include notes on things</span>
        </label>
      </div>
      <div className="row wrap pack-actions">
        <a className="btn btn-primary" href={contextUrl(opts, "md", true)} download="LASTSEEN.md">
          <Icon name="download" />Download LASTSEEN.md</a>
        <Button icon="copy" busy={copying} disabled={!text} onClick={copy}>Copy it</Button>
        <a className="btn btn-ghost" href={contextUrl(opts, "json", true)}><Icon name="download" />JSON for agents</a>
        {text && <span className="small muted tabular">About {tokenEstimate(text).toLocaleString()} tokens · {lines} lines</span>}
      </div>
      {error ? <ErrorState error={error} title="The file didn't build" /> : (
        <details className="pack-preview">
          <summary>Preview the file</summary>
          {text ? <pre tabIndex={0}>{text}</pre> : <Skeleton variant="line" count={3} label="Building the file" />}
        </details>
      )}
    </section>
  );
}

function PhoneSteps({ setup }: { setup: ContextSetup | undefined }) {
  const { toast, fail } = useApp();
  const example = journalLine(new Date(), "put water bottle in the car");
  async function copyPrompt() {
    try {
      if (!setup) return;
      if (!navigator.clipboard?.writeText) throw new Error("This browser won't copy from here. Select the text instead.");
      await navigator.clipboard.writeText(setup.project_prompt);
      toast("Copied the instructions");
    } catch (e) {
      fail(e);
    }
  }
  return (
    <section className="panel" aria-labelledby="phone-title">
      <h2 className="panel-title" id="phone-title">Set it up on your phone</h2>
      <ol className="steps">
        <li><b>Get the file onto your phone.</b> Download it above and send it to yourself (AirDrop, Google Drive, email).</li>
        <li><b>Give it to your assistant.</b> In the Claude app, make a project called “My things” and add LASTSEEN.md to its
          files. Any chat app that takes a file works too, such as Gemini on a Pixel or ChatGPT; attach it to a chat you keep.</li>
        <li><b>Paste these instructions</b> into the project's instructions (or as your first message):
          <div className="command">
            <code className="command-text card-well">{setup?.project_prompt ?? "…"}</code>
            <Button size="sm" icon="copy" disabled={!setup} onClick={copyPrompt}>Copy</Button>
          </div>
        </li>
        <li><b>Ask and tell.</b> “Where's my water bottle?” gets up to three places to look, with reasons. “I put the water
          bottle in the car” gets a journal line like <code>{example}</code>.</li>
        <li><b>Bring the journal back</b> when you're at your computer (below), then download a fresh file. Once a week is plenty.</li>
      </ol>
    </section>
  );
}

function Learnt({ patterns: p }: { patterns: Patterns }) {
  const rows = weekRows(p.week);
  const any = rows.some((r) => r.slots.length);
  const strongest = p.rules.filter((r) => r.kind !== "weekday_activity" && r.kind !== "activity_item").slice(0, 8);
  return (
    <section className="panel learnt" aria-labelledby="learnt-title">
      <h2 className="panel-title" id="learnt-title">What lastseen learnt <span className="muted small">from the last {p.days} days</span></h2>
      <h3 className="sub-title">Your week</h3>
      {any ? (
        <ol className="week-grid" aria-label="Activities you usually do, by weekday">
          {rows.map((r) => (
            <li key={r.day} className={r.slots.length ? "week-day" : "week-day quiet"}>
              <span className="week-name">{r.day}</span>
              {r.slots.length ? r.slots.map((s) => (
                <span key={s.key} className="week-slot" title={`${s.n} of ${s.of} ${r.day}s`}>
                  <b>{s.activity}</b><span className="tabular">~{s.time}</span>
                  <span className="small muted tabular">{s.n}/{s.of}</span>
                </span>
              )) : <span className="small muted">Nothing usual</span>}
            </li>
          ))}
        </ol>
      ) : <p className="small muted">No weekly habit yet. Run a routine (Gym, Office) on the same weekdays for two weeks and it shows here.</p>}

      <h3 className="sub-title">Activities <Count n={p.activities.length} /></h3>
      {p.activities.length ? (
        <ul className="activity-list">
          {p.activities.map((a) => (
            <li key={a.key} className="activity-row">
              <div className="activity-head">
                <b>{a.name}</b>
                <span className="small muted">
                  {a.runs} {a.runs === 1 ? "time" : "times"}
                  {a.usual_days.length > 0 && ` · usually ${a.usual_days.join(", ")}`}
                  {a.usual_time && ` · around ${a.usual_time}`}
                  {a.typical_minutes ? ` · about ${minutesWords(a.typical_minutes)}` : ""}
                  {a.place_phrase && ` · ${a.place_phrase}`}
                </span>
              </div>
              {a.takes.length > 0 && (
                <div className="row wrap">
                  <span className="small muted">Takes</span>
                  {a.takes.map((t) => <Chip key={t.item} href={`#/item/${t.item}`}>{t.name ?? t.item} <span className="muted tabular">{t.n}/{t.of}</span></Chip>)}
                </div>
              )}
            </li>
          ))}
        </ul>
      ) : <p className="small muted">No outings yet. Log one (“going to the gym with water bottle”) or run a routine on Today.</p>}

      {strongest.length > 0 && (<>
        <h3 className="sub-title">Things and where they go</h3>
        <ul className="habit-list">
          {strongest.map((r) => <li key={r.text}>{r.text}</li>)}
        </ul>
      </>)}
    </section>
  );
}

function JournalImport() {
  const { changed, fail } = useApp();
  const [text, setText] = useState("");
  const [preview, setPreview] = useState<JournalPreview | null>(null);
  const [result, setResult] = useState<JournalApplied | null>(null);
  const [busy, setBusy] = useState<"preview" | "apply" | null>(null);
  const [error, setError] = useState<string | null>(null);
  const file = useRef<HTMLInputElement>(null);

  async function check(body = text) {
    setBusy("preview");
    setError(null);
    setResult(null);
    try {
      setPreview(await api.post<JournalPreview>("/api/context/journal/preview", { text: body }));
    } catch (e) {
      setPreview(null);
      setError(e instanceof ApiError ? e.detail : errorText(e));
    } finally {
      setBusy(null);
    }
  }

  async function apply() {
    setBusy("apply");
    try {
      const r = await api.post<JournalApplied>("/api/context/journal/apply", { text });
      setResult(r);
      changed(r.message, { scopes: ["items", "places", "uses", "events", "lists", "categories"] });
      setPreview(await api.post<JournalPreview>("/api/context/journal/preview", { text }));
    } catch (e) {
      fail(e, apply);
    } finally {
      setBusy(null);
    }
  }

  async function pick(f: File | undefined) {
    if (!f) return;
    if (f.size > 400_000) { setError("That file is bigger than a journal (400 KB at most)."); return; }
    const body = await f.text();
    setText(body);
    await check(body);
  }

  return (
    <section className="panel journal-import" aria-labelledby="journal-title">
      <h2 className="panel-title" id="journal-title">Bring your assistant's journal back</h2>
      <p className="small muted">Paste the lines it wrote, or the whole updated file. Each line becomes a change at the time it
        says, marked as from your assistant in History, with its own Undo. Importing the same lines twice changes nothing.</p>
      <label className="field">
        <span className="field-label">Journal lines</span>
        <textarea className="input journal-text" rows={6} value={text} spellCheck={false}
          placeholder={`${journalLine(new Date(), "put water bottle in the car")}\n${journalLine(new Date(), "keys not in the bag")}`}
          onChange={(e) => { setText(e.target.value); setPreview(null); setResult(null); }} />
      </label>
      <div className="row wrap">
        <Button variant="primary" busy={busy === "preview"} disabled={!text.trim()} hint="Paste some lines first"
          onClick={() => void check()}>Preview</Button>
        <Button icon="upload" onClick={() => file.current?.click()}>Choose a file…</Button>
        <input ref={file} type="file" className="sr-only" accept=".md,.txt,.json,text/markdown,text/plain,application/json"
          onChange={(e) => { void pick(e.target.files?.[0]); e.target.value = ""; }} />
      </div>
      {error && <p className="bulk-problem" role="alert"><Icon name="alert" size="sm" />{error}</p>}
      {preview && (
        <div className="journal-preview" aria-live="polite">
          <p className="small"><b>{preview.summary}</b></p>
          <ul className="journal-rows">
            {preview.entries.map((r) => (
              <li key={`${r.line}-${r.ref}`} className="journal-row" data-status={r.status}>
                <Pill tone={JOURNAL_STATUS[r.status].tone}>{JOURNAL_STATUS[r.status].label}</Pill>
                <div className="journal-row-text">
                  <span><span className="muted tabular small">{r.at ? r.at.slice(0, 16).replace("T", " ") : `line ${r.line}`}</span> {r.text}</span>
                  {r.summary && <span className="small muted">{r.summary}</span>}
                  {r.problems.map((p) => <span key={p} className="small bulk-problem">{p}</span>)}
                  {r.commit && <a className="small" href={`#/history?commit=${r.commit}`}>See the change</a>}
                </div>
              </li>
            ))}
          </ul>
          {preview.ready > 0 && (
            <Button variant="primary" busy={busy === "apply"} onClick={apply}>
              Import {preview.ready} {preview.ready === 1 ? "change" : "changes"}
            </Button>
          )}
          {result?.stopped && (
            <p className="callout warn" role="status">Stopped at line {result.stopped.line}: {result.stopped.problems[0]} The
              lines before it were imported. Fix that line and preview again.</p>
          )}
        </div>
      )}
    </section>
  );
}

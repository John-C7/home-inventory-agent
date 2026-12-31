import { api } from "../api";
import { useApp } from "../app-context";
import { ago, day, SOURCE_LABEL, when } from "../format";
import { answerPlan, answerSentence, checkedWords, touchedWords } from "../lib/answer";
import { loanLine, putBackDone } from "../lib/loans";
import { undoCommit, useGate } from "../lib/undo";
import type { PutBackResult, SearchResult } from "../types";
import { ItemActions } from "./ItemActions";
import { LoanBlock } from "./LoanLine";
import { PinToggle } from "./PinToggle";
import { ThingPlate } from "./ThingPicture";
import { Button, Icon, LikelyBars, Mono, Pill } from "./ui";

/** Put back (spec 034): one sighting at the thing's home, with Undo. */
export function usePutBack() {
  const { changed, fail } = useApp();
  const gate = useGate();
  function putBack(ids: string[], key = ids.join(",")) {
    void gate.run(`put:${key}`, async () => {
      try {
        const r = await api.post<PutBackResult>("/api/put-back", ids.length ? { items: ids } : {});
        changed(putBackDone(r.items), { scopes: ["items"], undo: undoCommit(r.commit, ["items"]) });
      } catch (e) {
        fail(e, () => putBack(ids, key));
      }
    });
  }
  return { putBack, busy: (key: string) => gate.busy(`put:${key}`) };
}

/** The core of the product: one thing, where to look, when it was last seen, and where before. A "not
 * there" you just logged changes where it says to look (spec 030); the commit and blob that prove it are
 * behind "Saved as…" with *Show git details* on, and its accessible description says what the card says. */
export function AnswerCard({ result, primary }: { result: SearchResult; primary?: boolean }) {
  const { navigate, gitDetails } = useApp();
  const { item, location, last_seen: last, version } = result;
  const plan = answerPlan(result);
  const lead = plan.heading;
  const atLastPlace = !!lead && !!location && lead.location === location.id;
  const ruled = plan.ruledOut.size > 0;
  const titleId = `answer-${item.id}`;
  const { putBack, busy } = usePutBack();
  const loan = result.loan;
  const withPerson = result.status === "with_person" && !!loan && loan.direction === "out";
  const sentence = withPerson ? `${loanLine(loan)}.` : answerSentence(result, plan);

  return (
    <article className={primary ? "answer pictured primary" : "answer pictured"} aria-labelledby={titleId}
      aria-description={sentence}>
      <ThingPlate item={item} className="answer-pic" />
      <header className="answer-head">
        <h3 id={titleId}><a href={`#/item/${item.id}`}>{item.name}</a></h3>
        <span className="crumb">{item.category_path.join(" › ")}</span>
        {item.importance === "critical" && <Pill tone="crit">critical</Pill>}
        <span className="answer-pin"><PinToggle item={item} /></span>
      </header>

      {last && location ? (
        <dl className="facts">
          {withPerson ? (
            <>
              <dt>Who has it</dt>
              <dd><LoanBlock loan={loan} item={item} quiet={!primary} /></dd>
            </>
          ) : plan.allRuledOut ? (
            <>
              <dt>Location</dt>
              <dd className="ruled-out-all">
                <p className="where-none">Not where it usually is</p>
                <p className="small muted">You checked every place lastseen knows for it in the last day.</p>
                <a className="btn btn-small btn-primary" href={`#/lost/${encodeURIComponent(item.id)}`}>
                  <Icon name="search" size="sm" />Help me find it</a>
              </dd>
            </>
          ) : (
            <>
              <dt>{lead && !atLastPlace ? "Most likely" : "Location"}</dt>
              <dd className="where-block">
                {lead
                  ? <a className="where" href={`#/place/${lead.location}`} title="Open this place">{lead.phrase}</a>
                  : <span className="where">{location.phrase}{location.deleted && <span className="muted small"> · Log where it is now.</span>}</span>}
                {plan.lastRuledOut && (
                  <p className="ruled-out-line">
                    Not at {plan.lastRuledOut.phrase} <span className="muted">({checkedWords(plan.lastRuledOut.at)})</span>
                  </p>
                )}
              </dd>
            </>
          )}
          {loan && !withPerson && (
            <>
              <dt>{loan.direction === "out" ? "Lent" : "Borrowed"}</dt>
              <dd><LoanBlock loan={loan} item={item} quiet /></dd>
            </>
          )}
          {result.home_place && !withPerson && (
            <>
              <dt>Lives at</dt>
              <dd className="home-line">
                <a href={`#/place/${result.home_place.id}`}>{result.home_place.phrase}</a>
                {result.away_from_home && (
                  <>
                    <span className="muted small"> · not there now</span>
                    <Button size="sm" variant="secondary" icon="home" busy={busy(item.id)} onClick={() => putBack([item.id])}
                      title={`Log ${item.name} back at ${result.home_place.phrase}`}>Put back</Button>
                  </>
                )}
              </dd>
            </>
          )}
          <dt>Last seen</dt>
          <dd>
            {when(last.at)}{" "}
            <span className="muted">
              · {ago(last.at)} · {SOURCE_LABEL[last.source] ?? last.source}
              {lead && !atLastPlace && <> at {location.phrase}</>}
            </span>
            {result.last_touched && <> · <span className="touched">{touchedWords(result.last_touched)}</span></>}
          </dd>
          {result.previous.length > 0 && (
            <>
              <dt>Before</dt>
              <dd className="before">
                {result.previous.slice(0, 3).map((p, i) => (
                  <span key={`${p.location}-${p.to}`}>
                    {i > 0 && <span className="muted"> ← </span>}
                    {p.phrase} <span className="muted">({day(p.to)})</span>
                  </span>
                ))}
              </dd>
            </>
          )}
          {primary && !withPerson && (
            <>
              <dt>Likely now</dt>
              <dd><LikelyBars likely={result.likely} order={result.search_order} checked={plan.ruledOut} /></dd>
            </>
          )}
          {ruled && !plan.allRuledOut && plan.nextToTry.length > 0 && (
            <>
              <dt>Next to try</dt>
              <dd className="next-to-try">{plan.nextToTry.map((l) => l.phrase).join(" → ")}</dd>
            </>
          )}
        </dl>
      ) : (
        <p className="muted">Not seen yet. Log where it is to start tracking it.</p>
      )}

      <footer className="answer-actions">
        <ItemActions item={item} location={location} lastSeen={last} likely={result.likely} emphasis={primary ? "primary" : "secondary"}
          lastPlaceRuledOut={!!plan.lastRuledOut} noCheck
          findHelp={plan.allRuledOut ? undefined : primary && result.checked_not_at.length > 0 ? "primary" : "quiet"}>
          {!primary && <Button variant="quiet" onClick={() => navigate(`#/item/${item.id}`)}>Details</Button>}
        </ItemActions>
        {primary && (
          <a className="link history-link" href={`#/item/${item.id}`}
            title={gitDetails && version.short ? `Saved as commit ${version.short}` : undefined}>History →</a>
        )}
      </footer>
      {gitDetails && version.commit && (
        <details className="proof">
          <summary>Saved as <Mono>{version.short}</Mono></summary>
          <p>commit <Mono>{version.commit}</Mono></p>
          {version.blob && <p>blob <Mono>{version.blob}</Mono> (items/{item.id}.yaml)</p>}
        </details>
      )}
    </article>
  );
}

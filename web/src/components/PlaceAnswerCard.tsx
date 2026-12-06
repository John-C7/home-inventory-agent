import { pct } from "../format";
import type { PlaceAnswer } from "../types";
import { Pill } from "./ui";

const things = (n: number) => (n === 1 ? "1 thing" : `${n} things`);

/** Find's answer to "things in the bag" (spec 030): the place, what was last seen there (newest first) and
 * how likely each is still there, before the item cards. */
export function PlaceAnswerCard({ place }: { place: PlaceAnswer }) {
  const headingId = `place-answer-${place.id}`;
  return (
    <article className="answer place-answer" aria-labelledby={headingId}>
      <span className="tag-hole" aria-hidden="true" />
      <header className="answer-head">
        <h3 id={headingId}><a href={place.href}>{place.phrase}</a></h3>
        <span className="crumb">{place.count ? `${things(place.count)} last seen here` : "Nothing was last seen here"}</span>
      </header>
      {place.items.length > 0 ? (
        <ul className="place-answer-items">
          {place.items.map((i) => (
            <li key={i.id} className={i.checked_not_here_at ? "missed" : undefined}>
              <span className="pa-name">
                <a href={`#/item/${i.id}`}>{i.name}</a>
                {i.importance === "critical" && <Pill tone="crit">critical</Pill>}
              </span>
              <span className="pa-meta small muted">
                {i.where && <>{i.where} · </>}
                {i.ago}
                {i.checked_not_here_at
                  ? <> · <span className="pa-missed">checked, not there</span></>
                  : i.p_here < 0.95 && <> · {pct(i.p_here)} likely still here</>}
              </span>
            </li>
          ))}
        </ul>
      ) : (
        <p className="muted small">When you log a thing here, it shows up in this list.</p>
      )}
      <footer className="answer-actions">
        <a className="btn" href={place.href}>{place.more > 0 ? `Open place · ${place.more} more →` : "Open place →"}</a>
      </footer>
    </article>
  );
}

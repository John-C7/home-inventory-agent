import { PlaceView } from "../components/PlaceView";
import { Icon } from "../components/ui";

/** #/place/<id>: one place as a page (spec 023), linked from answer cards, the map and the Places page. */
export function PlacePage({ id }: { id: string }) {
  return (
    <div className="page">
      <nav className="back" aria-label="Back"><a href="#/places"><Icon name="back" size="sm" />Places</a></nav>
      <section className="panel"><PlaceView id={id} headingLevel={1} setsTitle /></section>
      <p className="small row"><a href={`#/map?place=${encodeURIComponent(id)}`}>Show it on the map →</a>
        <a href={`#/labels?place=${encodeURIComponent(id)}`}>Print a QR label →</a></p>
    </div>
  );
}

import { Icon, type IconName } from "../ui/Icon";
import { MORE_ON_PHONE } from "./nav";

/** Phones (under 860 px): Find · Items · Log · Organise · More, fixed at the bottom. */
export function TabBar({ active, onLog, onMore, moreOpen }: { active: string; onLog: () => void; onMore: () => void; moreOpen: boolean }) {
  const inMore = MORE_ON_PHONE.some((n) => n.hash === active);
  const link = (hash: string, label: string, icon: IconName) => (
    <a href={hash} aria-current={active === hash ? "page" : undefined}><Icon name={icon} />{label}</a>
  );
  return (
    <nav className="tabbar" aria-label="Main">
      {link("#/", "Find", "search")}
      {link("#/items", "Items", "box")}
      <button type="button" className="tabbar-log" onClick={onLog} aria-label="Log where something is">
        <span className="fab"><Icon name="plus" size="lg" /></span>
        <span className="label" aria-hidden="true">Log</span>
      </button>
      {link("#/organise", "Organise", "sparkle")}
      <button type="button" className={inMore ? "active" : undefined} onClick={onMore} aria-expanded={moreOpen} aria-haspopup="dialog">
        <Icon name="menu" />More
      </button>
    </nav>
  );
}

import { Sheet } from "../ui/Dialog";
import { Icon } from "../ui/Icon";
import { MORE_ON_PHONE } from "./nav";

export function MoreSheet({ open, onClose, active }: { open: boolean; onClose: () => void; active: string }) {
  return (
    <Sheet open={open} onClose={onClose} title="More pages">
      <ul className="more-grid">
        {MORE_ON_PHONE.map((n) => (
          <li key={n.hash}>
            <a href={n.hash} aria-current={active === n.hash ? "page" : undefined} onClick={onClose}>
              <Icon name={n.icon} />{n.label}
            </a>
          </li>
        ))}
      </ul>
    </Sheet>
  );
}

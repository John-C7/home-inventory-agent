import type { HTMLAttributes, ReactNode } from "react";

/** default: a panel. well: a quieter box inside one. action: a whole card you press. claim: the answer card. */
export function Card({ variant = "default", as: As = "section", className, children, ...rest }: HTMLAttributes<HTMLElement> & {
  variant?: "default" | "well" | "action" | "claim"; as?: "section" | "article" | "div" | "aside"; children: ReactNode;
}) {
  const cls = { default: "card", well: "card-well", action: "card card-action", claim: "answer" }[variant];
  return (
    <As className={[cls, className].filter(Boolean).join(" ")} {...rest}>
      {children}
    </As>
  );
}

export function Kbd({ keys }: { keys: string[] }) {
  return (
    <span className="kbds" aria-hidden="true">
      {keys.map((k) => <kbd key={k} className="kbd">{k}</kbd>)}
    </span>
  );
}

import type { HTMLAttributes, ReactNode } from "react";

/** default: a panel. well: a quieter box inside one. action: a whole card you press. claim: the answer
 * card with its punched hole and perforated edge (the app's signature). */
export function Card({ variant = "default", as: As = "section", className, children, ...rest }: HTMLAttributes<HTMLElement> & {
  variant?: "default" | "well" | "action" | "claim"; as?: "section" | "article" | "div" | "aside"; children: ReactNode;
}) {
  const cls = { default: "card", well: "card-well", action: "card card-action", claim: "answer" }[variant];
  return (
    <As className={[cls, className].filter(Boolean).join(" ")} {...rest}>
      {variant === "claim" && <span className="tag-hole" aria-hidden="true" />}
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

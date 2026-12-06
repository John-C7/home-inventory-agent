import { forwardRef, useId, type ButtonHTMLAttributes, type ReactNode } from "react";
import { Icon, type IconName } from "./Icon";

export type ButtonVariant = "primary" | "secondary" | "ghost" | "quiet" | "danger";

const VARIANT: Record<ButtonVariant, string> = {
  primary: "btn btn-primary", secondary: "btn", ghost: "btn btn-ghost", quiet: "btn btn-quiet", danger: "btn btn-danger",
};

/** The one button (spec 027). One primary per card. `hint` says why it's disabled ("Pick an item and a
 * place"), next to it and in its accessible description. `icon` alone (no children) makes a round icon
 * button: give it `aria-label`. `busy` shows a spinner and blocks double taps. */
export const Button = forwardRef<HTMLButtonElement, ButtonHTMLAttributes<HTMLButtonElement> & {
  variant?: ButtonVariant; size?: "sm" | "md"; icon?: IconName; hint?: ReactNode; busy?: boolean;
}>(function Button({ variant = "secondary", size = "md", icon, hint, busy, className, children, type = "button", disabled, ...rest }, ref) {
  const hintId = useId();
  const iconOnly = icon && (children === undefined || children === null || children === false);
  const cls = [VARIANT[variant], size === "sm" && "btn-small", iconOnly && "btn-icon", className].filter(Boolean).join(" ");
  const showHint = !!hint && disabled;
  const button = (
    <button ref={ref} type={type} {...rest} className={cls} disabled={disabled || busy} aria-busy={busy || undefined}
      aria-describedby={showHint ? hintId : rest["aria-describedby"]}>
      {busy ? <span className="spin" aria-hidden="true" /> : icon && <Icon name={icon} size={size === "sm" ? "sm" : undefined} />}
      {children}
    </button>
  );
  if (!showHint) return button;
  return <span className="btn-with-hint">{button}<span className="btn-hint" id={hintId}>{hint}</span></span>;
});

export function IconButton({ icon, label, onClick, className, size }: {
  icon: IconName; label: string; onClick?: () => void; className?: string; size?: "sm";
}) {
  return (
    <button type="button" className={["icon-btn", className].filter(Boolean).join(" ")} aria-label={label} title={label} onClick={onClick}>
      <Icon name={icon} size={size} />
    </button>
  );
}

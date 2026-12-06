import type { ReactNode } from "react";
import type { ApiError } from "../../api";
import { Button } from "./Button";
import { Icon, type IconName } from "./Icon";

/** "Nothing here yet" with what to do about it. `inline` is the quiet version for a list in a panel. */
export function EmptyState({ icon = "pin", title, children, actions, tone, inline, headingLevel }: {
  icon?: IconName; title: string; children?: ReactNode; actions?: ReactNode; tone?: "crit"; inline?: boolean;
  headingLevel?: 1 | 2 | 3;
}) {
  const H = headingLevel ? (`h${headingLevel}` as const) : "p";
  return (
    <div className={inline ? "empty inline" : "empty"} data-tone={tone}>
      <span className="empty-icon" aria-hidden="true"><Icon name={icon} /></span>
      <H className="empty-title" tabIndex={headingLevel === 1 ? -1 : undefined}>{title}</H>
      {children && <div className="empty-body">{children}</div>}
      {actions && <div className="empty-actions">{actions}</div>}
    </div>
  );
}

/** What went wrong, in the API's words, and a way to try again. */
export function ErrorState({ error, onRetry, title, inline }: {
  error: ApiError | Error | null; onRetry?: () => void; title?: string; inline?: boolean;
}) {
  const unreachable = !!error && "code" in error && error.code === "api_unreachable";
  return (
    <div role="alert">
      <EmptyState icon="alert" tone="crit" inline={inline}
        title={title ?? (unreachable ? "lastseen isn't answering" : "This didn't load")}
        actions={onRetry && <Button size={inline ? "sm" : "md"} icon="refresh" onClick={onRetry}>Try again</Button>}>
        {error && <p>{error.message}</p>}
      </EmptyState>
    </div>
  );
}

import type { ReactNode } from "react";
import type { ApiState } from "../../api";
import { ErrorState } from "./EmptyState";
import { Skeleton } from "./Skeleton";

/** Every page that loads data goes through this, so none can forget the error branch: the skeleton
 * while it loads the first time, what went wrong with Try again when it fails, else the content.
 * Data already on screen stays while a refresh runs. */
export function Async<T>({ q, skeleton, children, inline, errorTitle }: {
  q: ApiState<T>; skeleton?: ReactNode; children: (data: T) => ReactNode; inline?: boolean; errorTitle?: string;
}) {
  if (q.data !== undefined) return <>{children(q.data)}</>;
  if (q.error) return <ErrorState error={q.error} onRetry={q.reload} inline={inline} title={errorTitle} />;
  return <>{skeleton ?? <Skeleton variant="list" />}</>;
}

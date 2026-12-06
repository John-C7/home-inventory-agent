import { useApi } from "../api";
import { ErrorState, Skeleton } from "./ui";

/** Unified diff for one file in one commit, coloured by line type. `hunks={false}` leaves out git's
 * "@@ -3,2 +3,2 @@" position lines (the diary's file diff; spec 028). */
export function DiffView({ commit, path, hunks = true }: { commit: string; path: string; hunks?: boolean }) {
  const q = useApi<{ diff: string }>(`/api/versions/${commit}/diff?path=${encodeURIComponent(path)}`);
  const { data, error } = q;
  if (!data && error) return <ErrorState inline error={error} onRetry={q.reload} title="The change didn't load" />;
  if (!data) return <Skeleton variant="list" count={3} label="Loading the change" />;
  const lines = data.diff.split("\n").filter((l) => !l.startsWith("diff --git") && !l.startsWith("index ")
    && (hunks || !l.startsWith("@@")));
  return (
    <pre className="diff" aria-label={`Changes to ${path}`}>
      {lines.map((l, i) => {
        const cls = l.startsWith("+++") || l.startsWith("---") ? "d-file"
          : l.startsWith("@@") ? "d-hunk" : l.startsWith("+") ? "d-add" : l.startsWith("-") ? "d-del" : "";
        return <span key={i} className={cls}>{l || " "}{"\n"}</span>;
      })}
    </pre>
  );
}

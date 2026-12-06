/** The shape of what's coming while it loads. Shimmer is off under reduced motion. */
export function Skeleton({ variant = "line", count = 1, label = "Loading" }: {
  variant?: "line" | "answer" | "tiles" | "item" | "list" | "page"; count?: number; label?: string;
}) {
  const block = (cls: string, key?: number) => <span key={key} className={`skeleton ${cls}`} />;
  let body;
  if (variant === "answer") body = <>{Array.from({ length: count }, (_, i) => block("sk-card", i))}</>;
  else if (variant === "tiles") body = <div className="tiles">{Array.from({ length: 4 }, (_, i) => block("sk-tile", i))}</div>;
  else if (variant === "item") body = <>{block("sk-title")}{block("sk-line mid")}<div className="two-col">{block("sk-card")}{block("sk-card")}</div>{block("sk-card")}</>;
  else if (variant === "list") body = <>{Array.from({ length: count || 5 }, (_, i) => block(i % 3 === 2 ? "sk-line mid" : "sk-line", i))}</>;
  else if (variant === "page") body = <>{block("sk-title")}{block("sk-line short")}<div className="tiles">{Array.from({ length: 4 }, (_, i) => block("sk-tile", i))}</div>{block("sk-card")}{block("sk-card")}</>;
  else body = <>{Array.from({ length: count }, (_, i) => block("sk-line", i))}</>;
  return <div className="skeletons" role="status" aria-busy="true" aria-label={label}>{body}</div>;
}

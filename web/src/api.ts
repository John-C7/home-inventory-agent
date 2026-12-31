import { useCallback, useContext, useEffect, useRef, useState } from "react";
import { hosted, ownBase } from "./lib/host";
import { refreshKey, RefreshCtx, type Scope } from "./lib/refresh";

export class ApiError extends Error {
  constructor(public status: number, public code: string, message: string, public body: unknown) {
    super(message);
  }

  /** The sentence to show: the API's `detail`, or what went wrong on the way. */
  get detail(): string {
    return this.message;
  }
}

/** Sent on every request. lastseen refuses writes without it, so a page on another site can't
 * make changes here (a custom header needs a CORS preflight, which lastseen never grants; SC-040-18). */
export const APP_HEADER = { "X-Lastseen": "1" } as const;

export const ACTOR_KEY = "lastseen.actor";
const WRITE_METHODS = new Set(["POST", "PATCH", "PUT", "DELETE"]);

export function readActor(): string {
  try {
    return (typeof localStorage === "undefined" ? "" : localStorage.getItem(ACTOR_KEY) ?? "").trim();
  } catch {
    return "";
  }
}

export function saveActor(name: string): void {
  const cleaned = name.trim();
  try {
    if (typeof localStorage === "undefined") return;
    if (cleaned) localStorage.setItem(ACTOR_KEY, cleaned);
    else localStorage.removeItem(ACTOR_KEY);
  } catch {
    /* private window / storage disabled */
  }
}

/** Opened under another name than this computer's: a phone, over your own network (spec 054). */
export const onAPhone = () => typeof location !== "undefined" && ownBase(location.origin) !== null;

export const UNREACHABLE = hosted ? "Can't reach lastseen. Is this device online?" : onAPhone() ? "Can't reach your computer. Is it on, and is Tailscale connected on this phone?"
  : "Can't reach the lastseen API. Is `make api` running?";
/** Fired on window when lastseen doesn't know this device (any more), so the app shows how to pair it. */
export const NOT_PAIRED_EVENT = "lastseen:not-paired";
/** Fired on window when a request couldn't reach the API at all, so the health banner checks at once. */
export const UNREACHABLE_EVENT = "lastseen:unreachable";

export async function request<T>(method: string, path: string, body?: unknown): Promise<T> {
  const headers: Record<string, string> = { ...APP_HEADER };
  if (WRITE_METHODS.has(method.toUpperCase())) {
    const actor = readActor();
    if (actor) headers["X-Lastseen-Actor"] = actor;
  }
  const init: RequestInit = { method, headers };
  if (body instanceof FormData) {
    init.body = body;
  } else if (body !== undefined) {
    init.body = JSON.stringify(body);
    headers["Content-Type"] = "application/json";
  }
  let res: Response;
  try {
    res = await fetch(path, init);
  } catch {
    // fetch only rejects when nothing answered: the server is down, or the network is.
    if (typeof window !== "undefined") window.dispatchEvent(new Event(UNREACHABLE_EVENT));
    throw new ApiError(0, "api_unreachable", UNREACHABLE, null);
  }
  if (res.status === 204) return undefined as T;
  const text = await res.text();
  let data: { error?: string; detail?: string } | undefined;
  try {
    data = text ? JSON.parse(text) : undefined;
  } catch {
    // Not JSON: a proxy page (the dev server's 502 while the API is down) or a crash before the API
    // could answer. Show its text without the tags, not a parser error.
    const detail = text.replace(/<[^>]*>/g, " ").replace(/\s+/g, " ").trim().slice(0, 200);
    if (!res.ok) throw new ApiError(res.status, "error", detail || res.statusText || `The server answered ${res.status}.`, text);
    throw new ApiError(res.status, "bad_response", "The server sent something lastseen couldn't read. Try again.", text);
  }
  if (!res.ok) {
    if ((data?.error === "not_paired" || (data?.error === "signed_out" && !path.startsWith("/api/account/"))) && typeof window !== "undefined") window.dispatchEvent(new Event(NOT_PAIRED_EVENT));
    throw new ApiError(res.status, data?.error ?? "error", data?.detail ?? (res.statusText || `The server answered ${res.status}.`), data);
  }
  return data as T;
}

export const api = {
  get: <T,>(path: string) => request<T>("GET", path),
  post: <T,>(path: string, body?: unknown) => request<T>("POST", path, body),
  patch: <T,>(path: string, body: unknown) => request<T>("PATCH", path, body),
  put: <T,>(path: string, body: unknown) => request<T>("PUT", path, body),
  del: <T,>(path: string) => request<T>("DELETE", path),
};

/** The sentence for any thrown value. */
export function errorText(e: unknown): string {
  return e instanceof Error ? e.message : String(e);
}

export interface ApiState<T> {
  data: T | undefined;
  error: ApiError | null;
  loading: boolean;
  reload: () => void;
}

/** Fetch `path`, and again whenever it changes or a write bumps one of `scopes` ("all" for any write;
 * none: only when the path changes). `path = null` skips the request. Old data stays on screen while
 * a new request runs, so pages don't flash. */
export function useApi<T>(path: string | null, scopes?: readonly Scope[] | "all"): ApiState<T> {
  const counters = useContext(RefreshCtx);
  const key = scopes ? refreshKey(counters, scopes) : "";
  const [data, setData] = useState<T | undefined>();
  const [error, setError] = useState<ApiError | null>(null);
  const [loading, setLoading] = useState(!!path);
  const seq = useRef(0);

  const load = useCallback(() => {
    if (!path) return;
    const mine = ++seq.current;
    setLoading(true);
    api
      .get<T>(path)
      .then((d) => {
        if (mine === seq.current) {
          setData(d);
          setError(null);
        }
      })
      .catch((e: unknown) => mine === seq.current
        && setError(e instanceof ApiError ? e : new ApiError(0, "error", errorText(e), null)))
      .finally(() => mine === seq.current && setLoading(false));
  }, [path]);

  useEffect(load, [load, key]);
  return { data, error, loading, reload: load };
}

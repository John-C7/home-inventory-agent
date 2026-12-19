import { afterEach, describe, expect, it, vi } from "vitest";
import { ACTOR_KEY, ApiError, request, saveActor } from "./api";

const SCENARIO = "SC-027-05";

afterEach(() => {
  vi.unstubAllGlobals();
  if (typeof localStorage !== "undefined") localStorage.clear();
});

/** The ApiError a request rejected with. */
async function caught(p: Promise<unknown>): Promise<ApiError> {
  try {
    await p;
  } catch (e) {
    return e as ApiError;
  }
  throw new Error("expected the request to fail");
}

function headerOf(fetchMock: ReturnType<typeof vi.fn>): string | undefined {
  const init = fetchMock.mock.calls[0][1] as RequestInit;
  return (init.headers as Record<string, string>)["X-Lastseen"];
}

describe(`${SCENARIO} API client maps unreachable and non-JSON errors`, () => {
  it("a fetch that rejects is ApiError 0 api_unreachable", async () => {
    const fetchMock = vi.fn().mockRejectedValue(new TypeError("Failed to fetch"));
    vi.stubGlobal("fetch", fetchMock);
    const err = await caught(request("GET", "/api/summary"));
    expect(err).toBeInstanceOf(ApiError);
    expect(err.status).toBe(0);
    expect(err.code).toBe("api_unreachable");
    expect(err.detail).toBe("Can't reach the lastseen API. Is `make api` running?");
    expect(headerOf(fetchMock)).toBe("1");
  });

  it("a 502 text/html body becomes its text, without the tags", async () => {
    const fetchMock = vi.fn().mockResolvedValue(new Response("upstream timed out", { status: 502, headers: { "Content-Type": "text/html" } }));
    vi.stubGlobal("fetch", fetchMock);
    const err = await caught(request("POST", "/api/sightings", { item: "keys" }));
    expect(err).toBeInstanceOf(ApiError);
    expect(err.status).toBe(502);
    expect(err.detail).toBe("upstream timed out");
    expect(headerOf(fetchMock)).toBe("1");

    vi.stubGlobal("fetch", vi.fn().mockResolvedValue(new Response("<html><h1>502 Bad Gateway</h1></html>", { status: 502 })));
    expect((await caught(request("GET", "/api/items"))).detail).toBe("502 Bad Gateway");
  });

  it("a JSON error keeps the API's code and sentence", async () => {
    vi.stubGlobal("fetch", vi.fn().mockResolvedValue(new Response(JSON.stringify({ error: "not_found", detail: "No item called 'x'." }), { status: 404 })));
    const err = await caught(request("GET", "/api/items/x"));
    expect([err.status, err.code, err.detail]).toEqual([404, "not_found", "No item called 'x'."]);
  });
});

describe("household actor header", () => {
  it("sends X-Lastseen-Actor on write requests when set, and omits it on GET or when cleared", async () => {
    const store = new Map<string, string>();
    vi.stubGlobal("localStorage", {
      getItem: (k: string) => store.get(k) ?? null,
      setItem: (k: string, v: string) => { store.set(k, v); },
      removeItem: (k: string) => { store.delete(k); },
      clear: () => { store.clear(); },
    });
    const fetchMock = vi.fn().mockImplementation(() => Promise.resolve(new Response("{}", { status: 200 })));
    vi.stubGlobal("fetch", fetchMock);

    saveActor("  Alex  ");
    expect(store.get(ACTOR_KEY)).toBe("Alex");

    await request("POST", "/api/sightings", { item: "keys" });
    expect((fetchMock.mock.calls[0][1].headers as Record<string, string>)["X-Lastseen-Actor"]).toBe("Alex");

    await request("GET", "/api/items");
    expect((fetchMock.mock.calls[1][1].headers as Record<string, string>)["X-Lastseen-Actor"]).toBeUndefined();

    saveActor("   ");
    await request("PATCH", "/api/items/keys", { notes: "x" });
    expect((fetchMock.mock.calls[2][1].headers as Record<string, string>)["X-Lastseen-Actor"]).toBeUndefined();
  });
});

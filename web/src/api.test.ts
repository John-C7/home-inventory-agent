import { afterEach, describe, expect, it, vi } from "vitest";
import { ApiError, request } from "./api";

const SCENARIO = "SC-027-05";

afterEach(() => vi.unstubAllGlobals());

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

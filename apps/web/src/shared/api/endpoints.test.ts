import { afterEach, expect, expectTypeOf, test, vi } from "vitest";
import type { components } from "../../api/generated/types";
import { read, streamUrl, write } from "./endpoints";

afterEach(() => vi.unstubAllGlobals());

test("the browser receives typed stream and audio URLs without a JSON loader", () => {
  const fetch = vi.fn();
  vi.stubGlobal("fetch", fetch);
  expect(streamUrl("/invitations/stream")).toBe("/api/v1/invitations/stream");
  expect(streamUrl("/voices/{v}/sample", { path: { v: "a/b" } })).toBe(
    "/api/v1/voices/a%2Fb/sample",
  );
  expect(
    streamUrl("/events/{e}/fortunes/{f}/preview", { path: { e: "e", f: "f" } }),
  ).toBe("/api/v1/events/e/fortunes/f/preview");
  expect(
    streamUrl("/events/{e}/me/audio", {
      path: { e: "e" },
      query: { draw_id: "a+b" },
    }),
  ).toBe("/api/v1/events/e/me/audio?draw_id=a%2Bb");
  expect(fetch).not.toHaveBeenCalled();

  const invalid = () => {
    // @ts-expect-error SSE is an unbounded stream.
    read("/invitations/stream");
    // @ts-expect-error Audio samples are binary.
    read("/voices/{v}/sample", { path: { v: "lora" } });
    // @ts-expect-error Audio previews are binary.
    read("/events/{e}/fortunes/{f}/preview", { path: { e: "e", f: "f" } });
    // @ts-expect-error Personal recordings are binary.
    read("/events/{e}/me/audio", { path: { e: "e" } });
    // @ts-expect-error Both identifiers are required.
    streamUrl("/events/{e}/fortunes/{f}/preview", { path: { e: "e" } });
    // @ts-expect-error JSON resources should be loaded with read().
    streamUrl("/voices");
    // @ts-expect-error A stream URL has no load method.
    streamUrl("/invitations/stream").load();
  };
  expectTypeOf(invalid).returns.toBeVoid();
});

test("a read shares its encoded path with the cache and passes through cancellation", async () => {
  const fetch = vi.fn(async () => Response.json([]));
  vi.stubGlobal("fetch", fetch);
  const controller = new AbortController();
  const resource = read("/groups/{g}/events", {
    path: { g: "a/b" },
    query: { view: "past", before: "a+b/=" },
  });
  expect(resource.path).toBe(
    "/groups/a%2Fb/events?view=past&before=a%2Bb%2F%3D",
  );
  await resource.load(controller.signal);
  expect(fetch).toHaveBeenCalledWith(
    "/api/v1" + resource.path,
    expect.objectContaining({ signal: controller.signal, method: "GET" }),
  );
});

test("paths are resolved from OpenAPI and optional parameters do not become URL strings", () => {
  const history = read("/history", {
    query: { limit: 20, event: undefined, draw: null },
  });
  expect(history.path).toBe("/history?limit=20");
  expectTypeOf(history.load).returns.resolves.toEqualTypeOf<
    components["schemas"]["History"][]
  >();
  const draw = () =>
    write("post", "/events/{e}/draw", {
      path: { e: "event" },
      body: { request_id: "attempt" },
    });
  expectTypeOf(draw).returns.resolves.toEqualTypeOf<
    components["schemas"]["Result"]
  >();
});

test("OpenAPI requires a version specifically for conditional deletes", async () => {
  // The compiler verifies these invalid calls during tsc, never send them.
  const invalid = () => {
    write("post", "/groups/{g}/codes", { path: { g: "g" } });
    write("post", "/groups/{g}/codes", { path: { g: "g" }, body: {} });
    write("post", "/groups/{g}/codes", { path: { g: "g" }, body: null });
    write("post", "/groups/{g}/codes", {
      path: { g: "g" },
      // @ts-expect-error Expiry is fixed by the server.
      body: { expires_in_days: 5 },
    });
    write("patch", "/events/{e}", {
      path: { e: "e" },
      // @ts-expect-error Omit an existing date. Clearing it is invalid.
      body: { expected_version: 1, ends_on: null },
    });
    // @ts-expect-error Missing required If-Match header on a fortune.
    write("delete", "/events/{e}/fortunes/{f}", { path: { e: "e", f: "f" } });
    // @ts-expect-error Missing required If-Match header on a draft.
    write("delete", "/events/{e}/draft", { path: { e: "e" } });
    // @ts-expect-error Group deletion has no If-Match header.
    write("delete", "/groups/{g}", { path: { g: "g" }, version: 2 });
    write("delete", "/events/{e}/fortunes/{f}", {
      // @ts-expect-error Both path parameters are required.
      path: { e: "e" },
      version: 3,
    });
    // @ts-expect-error A draw must include a request identifier.
    write("post", "/events/{e}/draw", { path: { e: "e" }, body: {} });
    // @ts-expect-error History limit must be numeric.
    read("/history", { query: { limit: "twenty" } });
    // @ts-expect-error An optional event identifier must be a string when set.
    read("/groups/{g}/counts", { path: { g: "g" }, query: { event_id: 42 } });
  };
  expectTypeOf(invalid).returns.toBeVoid();

  const fetch = vi.fn(async () => new Response(null, { status: 204 }));
  vi.stubGlobal("document", { cookie: "csrf=token" });
  vi.stubGlobal("fetch", fetch);
  await write("delete", "/events/{e}/draft", { path: { e: "e" }, version: 4 });
  expect(fetch).toHaveBeenCalledOnce();
  const options = vi.mocked(globalThis.fetch).mock.calls[0][1]!;
  expect(new Headers(options.headers).get("If-Match")).toBe("4");
});

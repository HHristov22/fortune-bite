import { afterEach, expect, expectTypeOf, test, vi } from "vitest";
import type { components } from "../../api/generated/types";
import { read, write } from "./endpoints";

afterEach(() => vi.unstubAllGlobals());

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

test("a lost session signals the app but a signed-out profile lookup and login failure do not", async () => {
  const dispatchEvent = vi.fn();
  vi.stubGlobal("window", { dispatchEvent });
  vi.stubGlobal("document", { cookie: "" });
  vi.stubGlobal("fetch", async () => new Response(null, { status: 401 }));
  await expect(read("/me").load()).rejects.toMatchObject({ status: 401 });
  await expect(
    write("post", "/auth/login", {
      body: { identifier: "test", password: "test-password" },
    }),
  ).rejects.toMatchObject({ status: 401 });
  expect(dispatchEvent).not.toHaveBeenCalled();
  await expect(read("/groups").load()).rejects.toMatchObject({ status: 401 });
  expect(dispatchEvent).toHaveBeenCalledExactlyOnceWith(
    expect.objectContaining({ type: "session-ended" }),
  );
});

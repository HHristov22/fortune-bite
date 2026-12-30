import { afterEach, expect, test, vi } from "vitest";
import { request } from "./http";
import type { components } from "../../api/generated/types";

afterEach(() => {
  vi.unstubAllGlobals();
});

test("a truncated success body leaves a draw unconfirmed", async () => {
  vi.stubGlobal("document", { cookie: "csrf=token" });
  vi.stubGlobal(
    "fetch",
    async () => new Response('{"draw_id":', { status: 201 }),
  );
  await expect(
    request("/events/a/draw", "POST", { request_id: "same" }),
  ).rejects.toMatchObject({ status: 0 });
});

test("preserves version conflicts and the request identifier from the public error contract", async () => {
  const payload: components["schemas"]["ErrorResponse"] = {
    error: {
      code: "version_conflict",
      message: "Има промени.",
      request_id: "rid",
      version: 3,
    },
  };
  vi.stubGlobal("document", { cookie: "__Host-csrf=token" });
  const fetch = vi.fn(async (_url: string, _init: RequestInit) =>
    Response.json(payload, { status: 409 }),
  );
  vi.stubGlobal("fetch", fetch);
  const signal = new AbortController().signal;
  await expect(
    request("/events/a/draft", "DELETE", undefined, signal, 2),
  ).rejects.toMatchObject({
    status: 409,
    code: "version_conflict",
    message: "Има промени.",
    requestId: "rid",
    version: 3,
  });
  const [url, init] = fetch.mock.calls[0];
  expect(url).toBe("/api/v1/events/a/draft");
  expect(init.signal).toBe(signal);
  const headers = new Headers(init.headers);
  expect(headers.get("If-Match")).toBe("2");
  expect(headers.get("X-CSRF-Token")).toBe("token");
});

test("handles a non-JSON upstream error without exposing HTML", async () => {
  vi.stubGlobal(
    "fetch",
    async () =>
      new Response("<h1>Gateway</h1>", {
        status: 503,
        headers: { "X-Request-ID": "proxy-id" },
      }),
  );
  await expect(request("/groups")).rejects.toMatchObject({
    status: 503,
    requestId: "proxy-id",
    message: "Заявката не успя. Опитай отново.",
  });
});

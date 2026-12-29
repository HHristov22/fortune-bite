import { strict as assert } from "node:assert";
import { test } from "node:test";
import { createApi } from "./index";

const baseUrl = "https://sdk.invalid";
const sample = "/api/v1/voices/{v}/sample";
const inbox = "/api/v1/invitations/stream";

test("the SDK reads binary audio, SSE and JSON without sending a request", async () => {
  const api = createApi(() => "local-token");
  const fetch = async (request: Request): Promise<Response> => {
    assert.equal(request.credentials, "same-origin");
    if (request.method === "POST") {
      assert.equal(request.headers.get("X-CSRF-Token"), "local-token");
      return new Response(null, { status: 204 });
    }
    assert.equal(request.headers.has("X-CSRF-Token"), false);
    switch (new URL(request.url).pathname) {
      case "/api/v1/voices":
        return Response.json([{ id: "lora", label: "Лора", sample_url: null }]);
      case inbox:
        return new Response("event: sync\ndata: {}\n\n", {
          headers: { "Content-Type": "text/event-stream" },
        });
      default:
        return new Response("ID3", {
          headers: { "Content-Type": "audio/mpeg" },
        });
    }
  };
  const options = { baseUrl, fetch };
  const audio = await api.GET(sample, {
    ...options,
    params: { path: { v: "lora" } },
    parseAs: "blob",
  });
  assert.equal(await audio.data?.text(), "ID3");

  const preview = await api.GET("/api/v1/events/{e}/fortunes/{f}/preview", {
    ...options,
    params: { path: { e: "e", f: "f" } },
    parseAs: "arrayBuffer",
  });
  assert.equal(preview.data?.byteLength, 3);

  const mine = await api.request("get", "/api/v1/events/{e}/me/audio", {
    ...options,
    params: { path: { e: "e" }, query: { draw_id: "d" } },
    parseAs: "blob",
  });
  assert.equal(mine.data?.type, "audio/mpeg");

  const events = await api.GET(inbox, { ...options, parseAs: "stream" });
  assert.equal(events.data, events.response.body);
  await events.data?.cancel();

  const voices = await api.GET("/api/v1/voices", options);
  assert.equal(voices.data?.[0].label, "Лора");
  const logout = await api.POST("/api/v1/auth/logout", options);
  assert.equal(logout.response.status, 204);
});

// Type checks only. The compiler fails if an ordinary JSON overload accepts these.
export function rejectJsonMedia(api: ReturnType<typeof createApi>) {
  const voice = { params: { path: { v: "lora" } } };
  const event = { params: { path: { e: "e", f: "f" } } };
  // @ts-expect-error SSE cannot be parsed as a JSON response.
  api.GET(inbox);
  // @ts-expect-error An explicit JSON parser is also invalid.
  api.request("get", inbox, { parseAs: "json" });
  // @ts-expect-error A voice sample requires a media parser.
  api.GET(sample, voice);
  // @ts-expect-error The generic request must enforce the same rule.
  api.request("get", sample, { ...voice, parseAs: "json" });
  // @ts-expect-error Audio previews cannot use the default JSON parser.
  api.GET("/api/v1/events/{e}/fortunes/{f}/preview", event);
  // @ts-expect-error Personal recordings are binary too.
  api.request("get", "/api/v1/events/{e}/me/audio", event);
  // @ts-expect-error The path still requires a voice identifier.
  api.GET(sample, { parseAs: "blob" });
}

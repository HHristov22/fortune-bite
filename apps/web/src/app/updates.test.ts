import { write } from "../shared/api/endpoints";
import { bindRefresh } from "../features/changes";
import { queryRules } from "./updates";
import {
  createGroup,
  deleteGroup,
  removeMember,
  leaveGroup,
} from "../features/groups/api";
import {
  issueCode,
  invite,
  answerInvitation,
} from "../features/invitations/api";
import { fillFromCatalog, removeFortune } from "../features/fortunes/api";
import { processAudio } from "../features/audio/api";
import { recordActivity } from "../features/authentication/api";
import { changeWriters, closeEvent } from "../features/events/api";
import { drawFortune } from "../features/draws/api";
import { afterEach, expect, test, vi } from "vitest";
import { QueryClient } from "@tanstack/react-query";
const client = new QueryClient();
const refresh = bindRefresh(client, queryRules);

afterEach(() => {
  client.clear();
  vi.unstubAllGlobals();
});

function cache(status = 204) {
  vi.stubGlobal("document", { cookie: "csrf=token" });
  vi.stubGlobal("fetch", async () => new Response(null, { status }));
  for (const key of [
    "/me",
    "/invitations",
    "/groups",
    "/groups/archived",
    "/voices",
    "/groups/a",
    "/groups/b",
    "/groups/a/invitations",
    "/groups/a/codes",
    "/groups/a/members",
    "/groups/a/counts?event_id=1",
    "/groups/b/counts?event_id=2",
    "/groups/a/events",
    "/groups/b/events",
    "/events/1/me",
    "/events/1/contributions/me",
    "/events/2/me",
    "/events/1/manage",
    "/events/2/manage",
    "/events/1/preparation",
  ]) {
    client.setQueryData([key], { group_id: "a" });
  }
  for (const event of [null, "1", "2"])
    client.setQueryData(["/history", event, null], { pages: [] });
  return () =>
    client
      .getQueryCache()
      .getAll()
      .filter((q) => q.state.isInvalidated)
      .map((q) => q.queryKey.join(":"))
      .sort();
}

test.each([
  ["generate a code", () => issueCode("a"), []],
  [
    "send an invitation",
    () => invite("a", "abc1234", refresh),
    ["/groups/a/invitations"],
  ],
  [
    "decline an invitation",
    () => answerInvitation({ id: "i", accept: false }, refresh),
    ["/invitations"],
  ],
  [
    "accept an invitation",
    () => answerInvitation({ id: "i", accept: true }, refresh),
    ["/invitations", "/groups", "/history::", "/history:1:", "/history:2:"],
  ],
  [
    "delete a group",
    () => deleteGroup("a", refresh),
    [
      "/groups",
      "/groups/a",
      "/groups/archived",
      "/history::",
      "/history:1:",
      "/history:2:",
    ],
  ],
  [
    "create a group",
    () =>
      createGroup(
        {
          name: "Дом",
          kind: "family",
          writer_mode: "review",
          audio_mode: "required",
          default_voice_id: "lora",
        },
        refresh,
      ),
    ["/groups"],
  ],
  ["process audio", () => processAudio("1"), []],
  ["record activity", recordActivity, []],
] as const)("limits refresh after %s", async (_, run, keys) => {
  const changed = cache();
  await run();
  expect(changed()).toEqual([...keys].sort());
});

test("draw refreshes only the relevant counts, event, table and history", async () => {
  const changed = cache();
  await drawFortune("1", "request-id", refresh);
  expect(changed()).toEqual(
    [
      "/events/1/manage",
      "/events/1/contributions/me",
      "/events/1/me",
      "/events/1/preparation",
      "/groups",
      "/groups/a",
      "/groups/a/events",
      "/groups/a/counts?event_id=1",
      "/history::",
      "/history:1:",
    ].sort(),
  );
});

test("version conflict refreshes the editor without refreshing other events or the inbox", async () => {
  const changed = cache(409);
  await expect(
    changeWriters("1", { expected_version: 1, writer_mode: "review" }, refresh),
  ).rejects.toMatchObject({
    status: 409,
  });
  expect(changed()).toEqual([
    "/events/1/contributions/me",
    "/events/1/manage",
    "/groups/a/events",
  ]);
});

test("removing a guest refreshes the member list, revoked invites and portion counts for that table only", async () => {
  const changed = cache();
  await removeMember("a", "user", refresh);
  expect(changed()).toEqual([
    "/groups/a/counts?event_id=1",
    "/groups/a/invitations",
    "/groups/a/members",
  ]);
});

test("a guest catalog suggestion refreshes the same table and its picker", async () => {
  const changed = cache();
  client.setQueryData(["/events/1/catalog"], []);
  client.setQueryData(["/events/2/catalog"], []);
  await fillFromCatalog(
    "1",
    {
      expected_approval: true,
      builtin_ids: ["a"],
      expected_version: 1,
    },
    refresh,
  );
  expect(changed()).toContain("/events/1/catalog");
  expect(changed()).toContain("/events/1/manage");
  expect(changed()).not.toContain("/events/2/catalog");
});

test("a failed request unrelated to a version conflict does not trigger a retry storm", async () => {
  const changed = cache(429);
  await expect(drawFortune("1", "request-id", refresh)).rejects.toMatchObject({
    status: 429,
  });
  expect(changed()).toEqual([]);
});

test.each(["publish", "close"])(
  "a single table updates the right event views on %s",
  async (action) => {
    const changed = cache();
    for (const table of ["a", "b"]) {
      client.setQueryData(["/groups/" + table + "/events?view=current"], []);
      client.setQueryData(["/groups/" + table + "/events?view=past"], {
        pages: [],
      });
    }
    if (action === "close") await closeEvent("1", 1, refresh);
    else
      await write("post", "/events/{e}/publish", {
        path: { e: "1" },
        body: { expected_version: 1, mode: "now" },
        refresh: refresh({ event: "1", kind: "settings" }),
      });
    expect(changed().filter((key) => key.includes("?view="))).toEqual(
      action === "close"
        ? ["/groups/a/events?view=current", "/groups/a/events?view=past"]
        : ["/groups/a/events?view=current"],
    );
  },
);

test("a conflicting leave reloads membership before another attempt", async () => {
  const changed = cache(409);
  await expect(leaveGroup("a", refresh)).rejects.toMatchObject({ status: 409 });
  expect(changed()).toContain("/groups/a/members");
  expect(changed()).not.toContain("/groups/b");
});

test("fortune removal binds the event and version to the request and refreshes the catalog", async () => {
  const changed = cache();
  client.setQueryData(["/events/1/catalog"], []);
  const fetch = vi.fn(async () => new Response(null, { status: 204 }));
  vi.stubGlobal("fetch", fetch);
  await removeFortune("1", "f", 7, refresh);
  expect(fetch).toHaveBeenCalledWith(
    "/api/v1/events/1/fortunes/f",
    expect.objectContaining({ method: "DELETE", headers: expect.any(Headers) }),
  );
  const options = vi.mocked(globalThis.fetch).mock.calls[0][1]!;
  expect(new Headers(options.headers).get("If-Match")).toBe("7");
  expect(changed()).toContain("/events/1/catalog");
});

test("the combined view follows its occasion, including a change of policy", async () => {
  const changed = cache();
  for (const [table, id] of [
    ["a", "1"],
    ["b", "2"],
  ]) {
    client.setQueryData(["/groups/" + table + "/overview"], { event: { id } });
  }
  await changeWriters(
    "1",
    { expected_version: 1, writer_mode: "all" },
    refresh,
  );
  expect(changed()).toContain("/groups/a/overview");
  expect(changed()).not.toContain("/groups/b/overview");
});

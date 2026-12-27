import { afterEach, expect, test, vi } from "vitest";
import { api, client } from "./api";
import { mergeNotice } from "./InvitationNotice";
import { activityHandler } from "./useActivity";

afterEach(() => {
  client.clear();
  vi.unstubAllGlobals();
  vi.useRealTimers();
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
  ["/groups/a/codes", ["/groups/a/codes"]],
  ["/groups/a/invitations", ["/groups/a/invitations"]],
  ["/invitations/i/decline", ["/invitations"]],
  [
    "/invitations/i/accept",
    ["/invitations", "/groups", "/history::", "/history:1:", "/history:2:"],
  ],
  [
    "/groups/a",
    [
      "/groups",
      "/groups/a",
      "/groups/archived",
      "/history::",
      "/history:1:",
      "/history:2:",
    ],
  ],
  ["/groups", ["/groups"]],
  ["/events/1/process", []],
  ["/auth/activity", []],
] as const)("limits refresh after %s", async (path, keys) => {
  const changed = cache();
  await api(path, path === "/groups/a" ? "DELETE" : "POST");
  expect(changed()).toEqual([...keys].sort());
});

test("draw refreshes only the relevant counts, event, table and history", async () => {
  const changed = cache();
  await api("/events/1/draw", "POST");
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
  await expect(api("/events/1/writers", "PUT")).rejects.toMatchObject({
    status: 409,
  });
  expect(changed()).toEqual([
    "/events/1/contributions/me",
    "/events/1/manage",
    "/groups/a/events",
  ]);
});

test("one summary for simultaneous and adjacent invites, then drops withdrawn ones", () => {
  const pending = new Set(["a", "b", "c"]);
  const items = mergeNotice([], pending, [{ id: "a" }, { id: "b" }]);
  expect(items).toHaveLength(2);
  const batch = mergeNotice(items, pending, [{ id: "c" }]);
  expect(batch).toHaveLength(3);
  expect(mergeNotice(batch, pending, [])).toBe(batch);
  expect(mergeNotice(batch, new Set(["a"]), [])).toEqual([{ id: "a" }]);
  expect(mergeNotice([], pending, [])).toEqual([]);
});

test("typing pauses are throttled and neither idle time nor hidden interactions renew a session", () => {
  vi.useFakeTimers();
  const doc = { hidden: false };
  vi.stubGlobal("document", doc);
  const send = vi.fn();
  const interaction = activityHandler(send);
  for (let second = 0; second < 60; second++) {
    interaction({ isTrusted: true });
    vi.advanceTimersByTime(1000);
  }
  expect(send).toHaveBeenCalledTimes(2);
  interaction({ isTrusted: false });
  doc.hidden = true;
  interaction({ isTrusted: true });
  vi.advanceTimersByTime(168 * 3600 * 1000);
  expect(send).toHaveBeenCalledTimes(2);
});

test("removing a guest refreshes the member list, revoked invites, codes and portion counts for that table only", async () => {
  const changed = cache();
  await api("/groups/a/members/user", "PATCH", { action: "remove" });
  expect(changed()).toEqual([
    "/groups/a/codes",
    "/groups/a/counts?event_id=1",
    "/groups/a/invitations",
    "/groups/a/members",
  ]);
});

test("a guest catalog suggestion refreshes the same table and its picker", async () => {
  const changed = cache();
  client.setQueryData(["/events/1/catalog"], []);
  client.setQueryData(["/events/2/catalog"], []);
  await api("/events/1/fill-builtin", "POST", {
    builtin_ids: ["a"],
    expected_version: 1,
  });
  expect(changed()).toContain("/events/1/catalog");
  expect(changed()).toContain("/events/1/manage");
  expect(changed()).not.toContain("/events/2/catalog");
});

test("a failed request unrelated to a version conflict does not trigger a retry storm", async () => {
  const changed = cache(429);
  await expect(api("/events/1/draw", "POST")).rejects.toMatchObject({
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
    await api("/events/1/" + action, "POST");
    expect(changed().filter((key) => key.includes("?view="))).toEqual(
      action === "close"
        ? ["/groups/a/events?view=current", "/groups/a/events?view=past"]
        : ["/groups/a/events?view=current"],
    );
  },
);

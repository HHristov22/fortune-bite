import { expect, test } from "vitest";
import { onlyPageViews, pageName, safeReferrer } from "./PageAnalytics";
const origin = "https://fortune-bite.vercel.app";
const id = "32bf57d3-f7c1-4ba7-9655-8ac98d5ab060";
test.each([
  "/",
  "/login",
  "/register",
  "/groups",
  "/groups/new",
  "/groups/join",
  "/history",
  "/profile",
  "/invitations",
  ...["", "/manage"].map((x) => "/groups/" + id + x),
  "/events/" + id,
  "/events/" + id + "/manage",
])("sanitizes %s", (path) => {
  const event = onlyPageViews({
    type: "pageview",
    url: origin + path + "?email=a%40example.test#ABCD234567",
  });
  expect(event?.url).toBe(
    origin +
      path.replace(id, path.startsWith("/groups") ? ":groupId" : ":eventId"),
  );
});
test("old creation shortcuts are not a second page view", () => {
  expect(pageName("/groups/" + id + "/events/new")).toBeNull();
});
test("rejects unknown pages, other origins and events", () => {
  for (const url of [
    "https://example.test/",
    origin + "/unknown",
    origin + "/groups/person@example.test",
    "invalid",
    origin + "/api/v1/status",
  ])
    expect(onlyPageViews({ type: "pageview", url })).toBeNull();
  expect(onlyPageViews({ type: "event", url: origin + "/" })).toBeNull();
  expect(pageName("/groups/a/manage")).toBeNull();
});

test("skip visits with a detailed external referrer", () => {
  expect(safeReferrer("")).toBe(true);
  expect(safeReferrer("https://example.test/")).toBe(true);
  expect(safeReferrer("https://example.test/?code=private")).toBe(false);
  expect(safeReferrer("https://example.test/private")).toBe(false);
  expect(safeReferrer("invalid")).toBe(false);
});

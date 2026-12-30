import { expect, test } from "vitest";
import { nextBoundary } from "./live";

test("the first forthcoming change is independent of database writes", () => {
  const now = Date.parse("2026-12-30T21:59:30Z");
  const events = [
    { ends_at: "2026-12-31T00:00:00+02:00" },
    { starts_at: "2026-12-30T21:59:40Z" },
  ];
  expect(nextBoundary(events, now)).toBe(10100);
  expect(nextBoundary(events, now + 11000)).toBe(19100);
  expect(nextBoundary(events, now + 31000)).toBe(false);
  expect(
    nextBoundary([{ ends_at: null }, { starts_at: "2028-01-01" }], now),
  ).toBe(2_000_000_000);
  expect(nextBoundary([{ ends_at: null }], now)).toBe(false);
  expect(nextBoundary([events[0]], now - 60_000)).toBe(90100);
});

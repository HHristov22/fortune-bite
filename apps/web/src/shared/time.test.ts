import { expect, test } from "vitest";
import { calendarDay, lastDay } from "./time";
test("last day in Sofia includes both daylight saving transitions", () => {
  expect(lastDay("2026-03-29T21:00:00Z")).toBe("2026-03-29");
  expect(lastDay("2026-10-25T22:00:00Z")).toBe("2026-10-25");
  expect(calendarDay(new Date("2026-03-28T21:55Z"), 1)).toBe("2026-03-29");
  expect(calendarDay(new Date("2026-12-31T22:00Z"))).toBe("2027-01-01");
});

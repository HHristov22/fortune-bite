import { expect, test } from "vitest";
import { instant, local } from "./time";
test("Sofia UTC offsets and clock transitions", () => {
  const zone = "Europe/Sofia";
  expect(instant("2026-07-01T10:35", zone)).toBe("2026-07-01T07:35:00Z");
  expect(local("2026-12-01T08:35Z", zone)).toBe("2026-12-01T10:35");
  for (const d of ["03-29", "10-25"])
    expect(() => instant("2026-" + d + "T03:30", zone)).toThrow();
});

import { expect, test } from "vitest";
import { historyPollInterval } from "./queries";

test("history keeps checking a missing recording until its audio window ends", () => {
  const deadline = "2027-01-03T00:00:00+02:00";
  const end = Date.parse(deadline);
  const entry = {
    accessible: true,
    available_until: deadline,
    audio_url: null,
  };
  const text = { ...entry, available_until: null };
  const ready = { ...entry, audio_url: "/api/v1/events/e/me/audio" };
  expect(historyPollInterval([[text], [entry]], end - 1)).toBe(15000);
  expect(historyPollInterval([[ready]], end - 1)).toBe(15000);
  expect(historyPollInterval([[entry]], end)).toBe(false);
  expect(historyPollInterval([[ready]], end + 1)).toBe(false);
  expect(historyPollInterval([[text]], end - 1)).toBe(false);
  expect(
    historyPollInterval([[{ ...entry, accessible: false }]], end - 1),
  ).toBe(false);
});

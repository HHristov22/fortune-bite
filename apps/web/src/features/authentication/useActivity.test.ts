import { afterEach, expect, test, vi } from "vitest";
import { activityHandler } from "./useActivity";

afterEach(() => {
  vi.unstubAllGlobals();
  vi.useRealTimers();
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

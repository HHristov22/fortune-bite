import { createContext, useContext } from "react";

export const Live = createContext(false);

// Keep recovery reads independent of a healthy stream. A lost POST response
// needs confirmation even if the table itself hasn't changed again.
export function useFallback(interval: number) {
  return useContext(Live) ? undefined : interval;
}

type Window = { starts_at?: string | null; ends_at?: string | null };

// A scheduled start or deadline can pass without a database write.
export function nextBoundary(events: Window[], now = Date.now()) {
  let nearest = Infinity;
  for (const event of events) {
    for (const date of [event.starts_at, event.ends_at]) {
      const ms = date ? Date.parse(date) - now : 0;
      if (ms > 0) nearest = Math.min(nearest, ms);
    }
  }
  // No write is needed at midnight, even for an already closed table.
  // Re-evaluate very distant deadlines before they overflow a JS timer.
  return Number.isFinite(nearest)
    ? Math.min(nearest + 100, 2_000_000_000)
    : false;
}

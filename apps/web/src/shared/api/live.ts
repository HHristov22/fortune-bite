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
  // The stream reauthenticates within a minute. Don't overflow long JS timers.
  return nearest <= 60_000 ? nearest + 100 : false;
}

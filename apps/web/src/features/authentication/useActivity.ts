import { recordActivity } from "./api";
import { useEffect } from "react";
import { csrfCookie } from "../../shared/api/client";

// No trailing timer. A background tab must not renew an idle session.
export function activityHandler(touch: () => void) {
  let next = 0;
  return (event: Pick<Event, "isTrusted">) => {
    if (!event.isTrusted || document.hidden) return;
    const now = performance.now();
    if (now < next) return;
    next = now + 30_000;
    touch();
  };
}

export function useActivity(userId?: string) {
  useEffect(() => {
    if (!userId) return;
    const initial = csrfCookie(document.cookie);
    const valid = () => initial && csrfCookie(document.cookie) === initial;
    const interact = activityHandler(() => {
      if (!valid()) {
        window.dispatchEvent(new Event("session-ended"));
        return;
      }
      void recordActivity().catch(() => undefined);
    });
    const check = () => {
      if (!document.hidden && !valid())
        window.dispatchEvent(new Event("session-ended"));
    };
    const events = ["pointerdown", "keydown", "wheel", "touchstart"];
    for (const name of events)
      window.addEventListener(name, interact, { passive: true });
    document.addEventListener("visibilitychange", check);
    const timer = window.setInterval(check, 15000);
    check();
    return () => {
      for (const name of events) window.removeEventListener(name, interact);
      document.removeEventListener("visibilitychange", check);
      window.clearInterval(timer);
    };
  }, [userId]);
}

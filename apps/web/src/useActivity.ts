import { useEffect } from "react";
import { api, csrfCookie } from "./api";

// Only interactions extend the lease. Query refreshes and idle tabs never do.
export function useActivity(userId?: string) {
  useEffect(() => {
    if (!userId) return;
    let trailing: number | undefined;
    let lastSent = 0;
    const touch = () => {
      if (!csrfCookie(document.cookie)) {
        window.dispatchEvent(new Event("session-ended"));
        return;
      }
      lastSent = Date.now();
      void api("/auth/activity", "POST").catch(() => {
        lastSent = 0;
      });
    };
    const interact = (event: Event) => {
      if (!event.isTrusted || document.hidden) return;
      window.clearTimeout(trailing);
      if (Date.now() - lastSent > 30000) touch();
      else trailing = window.setTimeout(touch, 750);
    };
    const check = () => {
      if (!document.hidden && !csrfCookie(document.cookie))
        window.dispatchEvent(new Event("session-ended"));
    };
    const events = ["pointerdown", "keydown", "wheel", "touchstart"];
    for (const name of events)
      window.addEventListener(name, interact, { passive: true });
    document.addEventListener("visibilitychange", check);
    const timer = window.setInterval(check, 15000);
    if (!document.hidden) touch();
    return () => {
      for (const name of events) window.removeEventListener(name, interact);
      document.removeEventListener("visibilitychange", check);
      window.clearInterval(timer);
      window.clearTimeout(trailing);
    };
  }, [userId]);
}

import type { Refresh } from "./endpoints";

export function refreshKeys(...paths: string[]): Refresh {
  return (cache) => {
    void cache.invalidateQueries({
      predicate: ({ queryKey: [key] }) =>
        typeof key === "string" && paths.includes(key),
    });
  };
}

// A single event can be displayed by the editor, tray, history and group list.
// Determine its group from the cached event, including after navigation.
export function refreshEvent(
  id: string,
  change: "contents" | "settings" | "draw" | "close" | "writers",
): Refresh {
  return (cache, conflict) => {
    const base = "/events/" + id;
    const keys = new Set([base + "/contributions/me"]);
    if (change === "contents" || change === "writers")
      keys.add(base + "/catalog");
    // On success the writer editor merges the returned version directly.
    if (change !== "writers" || conflict) keys.add(base + "/manage");
    if (change !== "writers") {
      keys.add(base + "/me");
      keys.add(base + "/preparation");
      keys.add("/groups");
    }
    if (change === "draw" || change === "close") keys.add("/history");
    if (change === "close") keys.add(base + "/archive");
    const event =
      cache.getQueryData<{ group_id: string }>([base + "/manage"]) ??
      cache.getQueryData<{ group_id: string }>([base + "/contributions/me"]);
    if (event) {
      const group = "/groups/" + event.group_id;
      keys.add(group + "/events");
      if (change !== "writers") keys.add(group);
    }
    void cache.invalidateQueries({
      predicate: ({ queryKey: [key, historyEvent], state: { data } }) => {
        if (typeof key !== "string") return false;
        if (key === "/history" && historyEvent && historyEvent !== id)
          return false;
        if (keys.has(key)) return true;
        if (!key.startsWith("/groups/")) return false;
        if (key.endsWith("/events?view=past"))
          return change === "close" && keys.has(key.split("?")[0]);
        if (key.endsWith("/events?view=current") || key.endsWith("/events"))
          return (
            keys.has(key.split("?")[0]) ||
            (Array.isArray(data) && data.some((e) => e.id === id))
          );
        if (change === "draw" && key.endsWith("/counts?event_id=" + id))
          return true;
        return (
          (data as { nearest_event?: { id: string } } | undefined)
            ?.nearest_event?.id === id
        );
      },
    });
  };
}

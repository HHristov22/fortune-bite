import type { QueryClient } from "@tanstack/react-query";

// Mutation callbacks can wrap multiple requests. Scope each refresh to the
// resource actually written, including a version conflict from another tab.
export function invalidateWrite(
  client: QueryClient,
  path: string,
  conflict: boolean,
  method: string,
) {
  const [, resource, id, action] = path.split("/");
  const keys = new Set<string>();
  let eventId: string | undefined;
  let changedMembers: string | undefined;
  if (resource === "events") {
    if (action === "process") return; // preparation already polls the queue
    const base = "/events/" + id;
    eventId = id;
    if (["fill-builtin", "proposals", "fortunes", "writers"].includes(action))
      keys.add(base + "/catalog");
    // The writer editor applies the returned version directly on success.
    if (action !== "writers" || conflict) keys.add(base + "/manage");
    keys.add(base + "/contributions/me");
    if (action !== "writers") {
      keys.add(base + "/me");
      keys.add(base + "/preparation");
      keys.add("/groups");
    }
    if (action === "draw" || action === "close") keys.add("/history");
    if (action === "close") keys.add(base + "/archive");
    const event =
      client.getQueryData<{ group_id: string }>([base + "/manage"]) ??
      client.getQueryData<{ group_id: string }>([base + "/contributions/me"]);
    if (event) {
      const group = "/groups/" + event.group_id;
      keys.add(group + "/events");
      if (action !== "writers") keys.add(group);
    }
  } else if (resource === "groups") {
    const base = "/groups/" + id;
    if (action === "codes") return; // Issued codes only live in the invite dialog.
    if (action === "invitations") {
      keys.add(base + "/invitations");
    } else if (action === "members") {
      changedMembers = base;
      keys.add(base + "/members");
      keys.add(base + "/invitations");
    } else if (action === "events") {
      keys.add(base + "/events");
    } else {
      keys.add("/groups");
      if (id === "join") keys.add("/invitations");
      else if (id) keys.add(base);
      if (id) keys.add("/history");
      if (!action && method === "DELETE") keys.add("/groups/archived");
      if (action === "membership" && conflict) keys.add(base + "/members");
    }
  } else if (resource === "invitations") {
    keys.add("/invitations");
    if (action === "accept") {
      keys.add("/groups");
      keys.add("/history");
    }
  } else return;

  void client.invalidateQueries({
    predicate: ({ queryKey: [key, historyEvent], state }) => {
      if (typeof key !== "string") return false;
      if (
        key === "/history" &&
        eventId &&
        historyEvent &&
        historyEvent !== eventId
      )
        return false;
      if (keys.has(key)) return true;
      if (key.endsWith("/events?view=current"))
        return (
          keys.has(key.split("?")[0]) ||
          (Array.isArray(state.data) &&
            state.data.some((e) => e.id === eventId))
        );
      if (key.endsWith("/events?view=past"))
        return action === "close" && keys.has(key.split("?")[0]);
      if (changedMembers && key.startsWith(changedMembers + "/counts?"))
        return true;
      if (!eventId || !key.startsWith("/groups/")) return false;
      if (action === "draw" && key.endsWith("/counts?event_id=" + eventId))
        return true;
      // A late response can arrive after the event screen has unmounted.
      const data = state.data;
      if (key.endsWith("/events"))
        return Array.isArray(data) && data.some((e) => e.id === eventId);
      return (
        (data as { nearest_event?: { id: string } } | undefined)?.nearest_event
          ?.id === eventId
      );
    },
  });
}

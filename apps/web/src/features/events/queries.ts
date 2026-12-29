import type { QueryRule, QueryReader } from "../changes";

export function eventGroup(client: QueryReader, event: string) {
  const base = "/events/" + event;
  const source =
    client.getQueryData<{ group_id: string }>([base + "/manage"]) ??
    client.getQueryData<{ group_id: string }>([base + "/contributions/me"]);
  return source?.group_id;
}

export const eventQueries: QueryRule = (change, conflict, client) => {
  if (change.kind === "member")
    return (key) => key.startsWith("/groups/" + change.group + "/counts?");
  if (!("event" in change)) return () => false;
  const { event, kind } = change;
  const base = "/events/" + event;
  const group = eventGroup(client, event);
  const list = group && "/groups/" + group + "/events";
  return (key, data) => {
    // Writers merges the new settings directly after success.
    if (key === base + "/manage") return kind !== "writers" || conflict;
    if (key === base + "/archive") return kind === "close";
    if (!key.startsWith("/groups/")) return false;
    if (kind === "draw" && key.endsWith("/counts?event_id=" + event))
      return true;
    if (key.endsWith("/events?view=past"))
      return kind === "close" && key === list + "?view=past";
    if (!key.endsWith("/events?view=current") && !key.endsWith("/events"))
      return false;
    return (
      key.split("?")[0] === list ||
      (Array.isArray(data) && data.some((e) => e.id === event))
    );
  };
};

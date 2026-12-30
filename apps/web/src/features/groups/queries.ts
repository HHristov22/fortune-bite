import type { Overview } from "./api";
import type { QueryRule } from "../changes";
import { eventGroup } from "../events/queries";

export const groupQueries: QueryRule = (change, conflict, client) => {
  if ("event" in change) {
    const group = eventGroup(client, change.event);
    return (key, data) => {
      if (key.endsWith("/overview"))
        return (data as Overview | undefined)?.event?.id === change.event;
      if (
        change.kind !== "writers" &&
        (key === "/groups" || (group && key === "/groups/" + group))
      )
        return true;
      return (
        key.startsWith("/groups/") &&
        (data as { nearest_event?: { id: string } } | undefined)?.nearest_event
          ?.id === change.event
      );
    };
  }
  if (change.kind === "create" || change.kind === "join")
    return (key) => key === "/groups";
  if (!("group" in change)) return () => false;
  const base = "/groups/" + change.group;
  if (change.kind === "member")
    return (key) => key === base + "/members" || key === base + "/overview";
  if (change.kind === "invite") return () => false;
  return (key) =>
    key === "/groups" ||
    key === base ||
    key === base + "/overview" ||
    (change.kind === "delete" && key === "/groups/archived") ||
    (change.kind === "leave" && conflict && key === base + "/members");
};

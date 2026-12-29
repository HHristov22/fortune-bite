import type { components } from "../../api/generated/types";
import { read, write } from "../../shared/api/endpoints";
import type { Refresh } from "../changes";

export type Group = components["schemas"]["Group"];
type NewTable = components["schemas"]["NewTable"];

export const groups = read("/groups");
export const archives = read("/groups/archived");
export const group = (g: string) => read("/groups/{g}", { path: { g } });
export const groupMembers = (g: string) =>
  read("/groups/{g}/members", { path: { g } });

export function createGroup(body: NewTable, refresh: Refresh) {
  return write("post", "/groups", {
    body,
    refresh: refresh({ kind: "create" }),
  });
}

export function renameGroup(g: string, name: string, refresh: Refresh) {
  return write("patch", "/groups/{g}", {
    path: { g },
    body: { name },
    refresh: refresh({ kind: "rename", group: g }),
  });
}

export function deleteGroup(g: string, refresh: Refresh) {
  return write("delete", "/groups/{g}", {
    path: { g },
    refresh: refresh({ kind: "delete", group: g }),
  });
}

export function leaveGroup(g: string, refresh: Refresh) {
  return write("delete", "/groups/{g}/membership", {
    path: { g },
    refresh: refresh({ kind: "leave", group: g }),
  });
}

export function removeMember(g: string, u: string, refresh: Refresh) {
  return write("patch", "/groups/{g}/members/{u}", {
    path: { g, u },
    body: { action: "remove" },
    refresh: refresh({ kind: "member", group: g }),
  });
}

import type { components } from "../../api/generated/types";
import { read, write } from "../../shared/api/endpoints";
import { refreshKeys } from "../../shared/api/refresh";

export type Group = components["schemas"]["Group"];
type NewTable = components["schemas"]["NewTable"];

export const groups = read("/groups");
export const archives = read("/groups/archived");
export const group = (g: string) => read("/groups/{g}", { path: { g } });
export const groupMembers = (g: string) =>
  read("/groups/{g}/members", { path: { g } });

export function createGroup(body: NewTable) {
  return write("post", "/groups", { body, refresh: refreshKeys(groups.path) });
}

export function renameGroup(g: string, name: string) {
  return write("patch", "/groups/{g}", {
    path: { g },
    body: { name },
    refresh: refreshKeys(groups.path, group(g).path, "/history"),
  });
}

export function deleteGroup(g: string) {
  return write("delete", "/groups/{g}", {
    path: { g },
    refresh: refreshKeys(groups.path, group(g).path, archives.path, "/history"),
  });
}

export function leaveGroup(g: string) {
  return write("delete", "/groups/{g}/membership", {
    path: { g },
    refresh(cache, conflict) {
      const keys = [groups.path, group(g).path, "/history"];
      // A member leaving in another tab may have made this owner the last member.
      if (conflict) keys.push(groupMembers(g).path);
      refreshKeys(...keys)(cache, conflict);
    },
  });
}

export function removeMember(g: string, u: string) {
  const base = group(g).path;
  return write("patch", "/groups/{g}/members/{u}", {
    path: { g, u },
    body: { action: "remove" },
    refresh(cache) {
      void cache.invalidateQueries({
        predicate: ({ queryKey: [key] }) =>
          typeof key === "string" &&
          (key === base + "/members" ||
            key === base + "/invitations" ||
            key.startsWith(base + "/counts?")),
      });
    },
  });
}

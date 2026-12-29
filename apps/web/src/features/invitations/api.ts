import { read, write } from "../../shared/api/endpoints";
import { refreshKeys } from "../../shared/api/refresh";

export function openInboxStream() {
  return new EventSource("/api/v1" + read("/invitations/stream").path);
}
export const incoming = read("/invitations");
export const outgoing = (g: string) =>
  read("/groups/{g}/invitations", { path: { g } });
const refreshMembership = refreshKeys(incoming.path, "/groups", "/history");

export function invite(g: string, username: string) {
  return write("post", "/groups/{g}/invitations", {
    path: { g },
    body: { username },
    refresh: refreshKeys(outgoing(g).path),
  });
}

export function revoke(g: string, i: string) {
  return write("delete", "/groups/{g}/invitations/{i}", {
    path: { g, i },
    refresh: refreshKeys(outgoing(g).path),
  });
}

export function issueCode(g: string) {
  return write("post", "/groups/{g}/codes", { path: { g } });
}

export function joinGroup(code: string) {
  return write("post", "/groups/join", {
    body: { code },
    refresh: refreshMembership,
  });
}

export async function answerInvitation({
  id: i,
  accept,
}: {
  id: string;
  accept: boolean;
}) {
  return accept
    ? write("post", "/invitations/{i}/accept", {
        path: { i },
        refresh: refreshMembership,
      })
    : write("post", "/invitations/{i}/decline", {
        path: { i },
        refresh: refreshKeys(incoming.path),
      });
}

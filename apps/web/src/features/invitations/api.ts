import { read, write } from "../../shared/api/endpoints";
import type { Refresh } from "../changes";

export function openInboxStream() {
  return new EventSource("/api/v1" + read("/invitations/stream").path);
}
export const incoming = read("/invitations");
export const outgoing = (g: string) =>
  read("/groups/{g}/invitations", { path: { g } });

export function invite(g: string, username: string, refresh: Refresh) {
  return write("post", "/groups/{g}/invitations", {
    path: { g },
    body: { username },
    refresh: refresh({ kind: "invite", group: g }),
  });
}

export function revoke(g: string, i: string, refresh: Refresh) {
  return write("delete", "/groups/{g}/invitations/{i}", {
    path: { g, i },
    refresh: refresh({ kind: "invite", group: g }),
  });
}

export function issueCode(g: string) {
  return write("post", "/groups/{g}/codes", { path: { g } });
}

export function joinGroup(code: string, refresh: Refresh) {
  return write("post", "/groups/join", {
    body: { code },
    refresh: refresh({ kind: "join" }),
  });
}

export async function answerInvitation(
  {
    id: i,
    accept,
  }: {
    id: string;
    accept: boolean;
  },
  refresh: Refresh,
) {
  return accept
    ? write("post", "/invitations/{i}/accept", {
        path: { i },
        refresh: refresh({ kind: "join" }),
      })
    : write("post", "/invitations/{i}/decline", {
        path: { i },
        refresh: refresh({ kind: "decline" }),
      });
}

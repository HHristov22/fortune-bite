import type { QueryRule } from "../changes";

export const invitationQueries: QueryRule = (change) => {
  if (change.kind === "invite" || change.kind === "member")
    return (key) => key === "/groups/" + change.group + "/invitations";
  return (key) =>
    key === "/invitations" &&
    (change.kind === "join" || change.kind === "decline");
};

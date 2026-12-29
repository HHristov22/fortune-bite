import type { QueryRule } from "../changes";

export const historyQueries: QueryRule = (change) => {
  if (change.kind === "draw" || change.kind === "close")
    return (key, _, event) =>
      key === "/history" && (!event || event === change.event);
  return (key) =>
    key === "/history" &&
    ["join", "leave", "rename", "delete"].includes(change.kind);
};

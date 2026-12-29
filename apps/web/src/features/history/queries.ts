import type { QueryRule } from "../changes";
import type { components } from "../../api/generated/types";

type AudioWindow = Pick<
  components["schemas"]["History"],
  "accessible" | "available_until"
>;

// The URL can disappear during repair. The server keeps the audio deadline.
export function historyPollInterval(
  pages?: readonly AudioWindow[][],
  now = Date.now(),
) {
  const active = pages?.some((page) =>
    page.some(
      ({ accessible, available_until }) =>
        accessible &&
        available_until !== null &&
        Date.parse(available_until) > now,
    ),
  );
  return active ? 15000 : false;
}

export const historyQueries: QueryRule = (change) => {
  if (change.kind === "draw" || change.kind === "close")
    return (key, _, event) =>
      key === "/history" && (!event || event === change.event);
  return (key) =>
    key === "/history" &&
    ["join", "leave", "rename", "delete"].includes(change.kind);
};

import type { QueryRule } from "../changes";

export const drawQueries: QueryRule = (change) => (key) =>
  "event" in change &&
  change.kind !== "writers" &&
  key === "/events/" + change.event + "/me";

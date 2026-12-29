import type { QueryRule } from "../changes";

export const audioQueries: QueryRule = (change) => (key) =>
  "event" in change &&
  change.kind !== "writers" &&
  key === "/events/" + change.event + "/preparation";

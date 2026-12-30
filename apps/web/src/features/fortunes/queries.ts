import type { QueryRule } from "../changes";

export const fortuneQueries: QueryRule = (change) => {
  if (!("event" in change)) return () => false;
  const base = "/events/" + change.event;
  return (key) =>
    key === base + "/contributions/me" ||
    ((change.kind === "contents" || change.kind === "writers") &&
      key === base + "/catalog");
};

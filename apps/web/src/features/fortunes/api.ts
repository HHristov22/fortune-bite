import { day, minute } from "../../shared/api/client";
import type { components } from "../../api/generated/types";
import { read, write } from "../../shared/api/endpoints";
import type { Refresh } from "../changes";

// Legacy clients may omit the intent. Every new web submission includes it,
// even when the expected decision is direct entry.
type Intent = { expected_approval: boolean };

export const catalog = (e: string, version: number) => ({
  version,
  ...read("/events/{e}/catalog", { path: { e } }),
  freshFor: day,
  keepFor: 30 * minute,
});

export function addFortune(
  e: string,
  body: components["schemas"]["Write"] & Intent,
  refresh: Refresh,
) {
  return write("post", "/events/{e}/fortunes", {
    path: { e },
    body,
    refresh: refresh({ kind: "contents", event: e }),
  });
}

export function editFortune(
  e: string,
  f: string,
  body: components["schemas"]["Revise"],
  refresh: Refresh,
) {
  return write("patch", "/events/{e}/fortunes/{f}", {
    path: { e, f },
    body,
    refresh: refresh({ kind: "contents", event: e }),
  });
}

export function removeFortune(
  e: string,
  f: string,
  version: number,
  refresh: Refresh,
) {
  return write("delete", "/events/{e}/fortunes/{f}", {
    path: { e, f },
    version,
    refresh: refresh({ kind: "contents", event: e }),
  });
}

export function fillFromCatalog(
  e: string,
  body: components["schemas"]["Fill"] & Intent,
  refresh: Refresh,
) {
  return write("post", "/events/{e}/fill-builtin", {
    path: { e },
    body,
    refresh: refresh({ kind: "contents", event: e }),
  });
}

export function reviewProposal(
  e: string,
  p: string,
  action: "approve" | "reject" | "withdraw",
  refresh: Refresh,
) {
  const options = {
    path: { e, p },
    refresh: refresh({ kind: "contents", event: e }),
  };
  if (action === "withdraw")
    return write("delete", "/events/{e}/proposals/{p}", options);
  return write("post", `/events/{e}/proposals/{p}/${action}`, options);
}

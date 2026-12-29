import type { components } from "../../api/generated/types";
import { read, write } from "../../shared/api/endpoints";
import { refreshEvent } from "../../shared/api/refresh";

// Legacy clients may omit the intent. Every new web submission includes it,
// even when the expected decision is direct entry.
type Intent = { expected_approval: boolean };

export const catalog = (e: string) =>
  read("/events/{e}/catalog", { path: { e } });

export function addFortune(
  e: string,
  body: components["schemas"]["Write"] & Intent,
) {
  return write("post", "/events/{e}/fortunes", {
    path: { e },
    body,
    refresh: refreshEvent(e, "contents"),
  });
}

export function editFortune(
  e: string,
  f: string,
  body: components["schemas"]["Revise"],
) {
  return write("patch", "/events/{e}/fortunes/{f}", {
    path: { e, f },
    body,
    refresh: refreshEvent(e, "contents"),
  });
}

export function removeFortune(e: string, f: string, version: number) {
  return write("delete", "/events/{e}/fortunes/{f}", {
    path: { e, f },
    version,
    refresh: refreshEvent(e, "contents"),
  });
}

export function fillFromCatalog(
  e: string,
  body: components["schemas"]["Fill"] & Intent,
) {
  return write("post", "/events/{e}/fill-builtin", {
    path: { e },
    body,
    refresh: refreshEvent(e, "contents"),
  });
}

export function reviewProposal(
  e: string,
  p: string,
  action: "approve" | "reject" | "withdraw",
) {
  const options = { path: { e, p }, refresh: refreshEvent(e, "contents") };
  if (action === "withdraw")
    return write("delete", "/events/{e}/proposals/{p}", options);
  return write("post", `/events/{e}/proposals/{p}/${action}`, options);
}

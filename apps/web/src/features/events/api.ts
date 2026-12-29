import type { components } from "../../api/generated/types";
import { read, write } from "../../shared/api/endpoints";
import { refreshEvent } from "../../shared/api/refresh";

export const management = (e: string) =>
  read("/events/{e}/manage", { path: { e } });
export const archivedFortunes = (e: string) =>
  read("/events/{e}/archive", { path: { e } });
export const countsFor = (g: string, event_id: string) =>
  read("/groups/{g}/counts", { path: { g }, query: { event_id } });

// The OpenAPI response is a union. Narrow it here at the boundary for each view.
export function currentEvents(g: string) {
  const request = read("/groups/{g}/events", {
    path: { g },
    query: { view: "current" },
  });
  return {
    path: request.path,
    async load(signal: AbortSignal) {
      const current = await request.load(signal);
      if (!Array.isArray(current))
        throw new Error("Не успяхме да заредим баниците.");
      return current;
    },
  };
}

export function pastEvents(g: string, before?: string) {
  const request = read("/groups/{g}/events", {
    path: { g },
    query: { view: "past", before: before || undefined },
  });
  return {
    path: request.path,
    async load(signal: AbortSignal) {
      const archive = await request.load(signal);
      if (Array.isArray(archive))
        throw new Error("Не успяхме да заредим баниците.");
      return archive;
    },
  };
}

export function changeWriters(
  e: string,
  body: components["schemas"]["SetWriters"],
) {
  return write("put", "/events/{e}/writers", {
    path: { e },
    body,
    refresh: refreshEvent(e, "writers"),
  });
}

export function editEvent(e: string, body: components["schemas"]["Edit"]) {
  return write("patch", "/events/{e}", {
    path: { e },
    body,
    refresh: refreshEvent(e, "settings"),
  });
}

export function closeEvent(e: string, expected_version: number) {
  return write("post", "/events/{e}/close", {
    path: { e },
    body: { expected_version },
    refresh: refreshEvent(e, "close"),
  });
}

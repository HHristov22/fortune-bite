import { nextBoundary } from "../../shared/api/live";
import type { components } from "../../api/generated/types";
import { read, write } from "../../shared/api/endpoints";
import type { Refresh } from "../changes";

export const management = (e: string) => ({
  ...read("/events/{e}/manage", { path: { e } }),
  boundary: (event: components["schemas"]["Management"]) =>
    nextBoundary([event]),
  stopPolling: (event: components["schemas"]["Management"]) => event.read_only,
});
export const archivedFortunes = (e: string, ends_at: string | null) => ({
  ...read("/events/{e}/archive", { path: { e } }),
  boundary: () => nextBoundary([{ ends_at }]),
});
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
    boundary: nextBoundary,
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
  refresh: Refresh,
) {
  return write("put", "/events/{e}/writers", {
    path: { e },
    body,
    refresh: refresh({ kind: "writers", event: e }),
  });
}

export function editEvent(
  e: string,
  body: components["schemas"]["Edit"],
  refresh: Refresh,
) {
  return write("patch", "/events/{e}", {
    path: { e },
    body,
    refresh: refresh({ kind: "settings", event: e }),
  });
}

export function closeEvent(
  e: string,
  expected_version: number,
  refresh: Refresh,
) {
  return write("post", "/events/{e}/close", {
    path: { e },
    body: { expected_version },
    refresh: refresh({ kind: "close", event: e }),
  });
}

export function resumeDraft(
  e: string,
  expected_version: number,
  refresh: Refresh,
) {
  return write("post", "/events/{e}/collect", {
    path: { e },
    body: { expected_version, confirm: false, draft: false },
    refresh: refresh({ kind: "settings", event: e }),
  });
}

import { QueryClient, useQuery, useMutation } from "@tanstack/react-query";
export const client = new QueryClient({
  defaultOptions: { queries: { retry: false, staleTime: 0, gcTime: 0 } },
});
export class ApiError extends Error {
  constructor(
    public status: number,
    message: string,
  ) {
    super(message);
  }
}
export function csrfCookie(cookies: string) {
  return (
    cookies
      .split(";")
      .map((c) => c.trim())
      .find((c) => /^(__Host-)?csrf=/.test(c))
      ?.split("=")[1] ?? ""
  );
}
export async function api<T = void>(
  path: string,
  method = "GET",
  body?: unknown,
  signal?: AbortSignal,
  version?: number,
): Promise<T> {
  const headers = new Headers({ Accept: "application/json" });
  if (body !== undefined) headers.set("Content-Type", "application/json");
  if (method !== "GET")
    headers.set("X-CSRF-Token", csrfCookie(document.cookie));
  if (version !== undefined) headers.set("If-Match", String(version));
  let res: Response;
  try {
    res = await fetch("/api/v1" + path, {
      method,
      headers,
      body: JSON.stringify(body),
      signal,
      cache: "no-store",
    });
  } catch {
    throw new ApiError(
      0,
      "Няма връзка със сървъра. Провери интернет връзката си.",
    );
  }
  if (!res.ok) {
    if (
      res.status === 401 &&
      path != "/me" &&
      path !== "/auth/login" &&
      path !== "/auth/recover"
    )
      window.dispatchEvent(new Event("session-ended"));
    const data = await res.json().catch(() => ({}));
    if (res.status === 409 && method !== "GET")
      invalidateWrite(path, true, method);
    throw new ApiError(
      res.status,
      data.error?.message ?? "Заявката не успя. Опитай отново.",
    );
  }
  const result = res.status === 204 ? undefined : await res.json();
  if (method !== "GET") invalidateWrite(path, false, method);
  return result;
}
export function useData<T>(path: string, poll?: number, enabled = true) {
  return useQuery({
    queryKey: [path],
    queryFn: ({ signal }) => api<T>(path, "GET", undefined, signal),
    refetchInterval: poll
      ? ({ state }) =>
          (state.data as { read_only?: boolean } | undefined)?.read_only
            ? false
            : poll
      : false,
    enabled,
  });
}
// Mutation callbacks can wrap multiple requests. Scope each refresh to the
// resource actually written, including a version conflict from another tab.
function invalidateWrite(path: string, conflict: boolean, method: string) {
  const [, resource, id, action] = path.split("/");
  const keys = new Set<string>();
  let eventId: string | undefined;
  let changedMembers: string | undefined;
  if (resource === "events") {
    if (action === "process") return; // preparation already polls the queue
    const base = "/events/" + id;
    eventId = id;
    if (["fill-builtin", "proposals", "fortunes", "writers"].includes(action))
      keys.add(base + "/catalog");
    // The writer editor applies the returned version directly on success.
    if (action !== "writers" || conflict) keys.add(base + "/manage");
    keys.add(base + "/contributions/me");
    if (action !== "writers") {
      keys.add(base + "/me");
      keys.add(base + "/preparation");
      keys.add("/groups");
    }
    if (action === "draw" || action === "close") keys.add("/history");
    if (action === "close") keys.add(base + "/archive");
    const event =
      client.getQueryData<{ group_id: string }>([base + "/manage"]) ??
      client.getQueryData<{ group_id: string }>([base + "/contributions/me"]);
    if (event) {
      const group = "/groups/" + event.group_id;
      keys.add(group + "/events");
      if (action !== "writers") keys.add(group);
    }
  } else if (resource === "groups") {
    const base = "/groups/" + id;
    if (action === "codes" || action === "invitations") {
      keys.add(base + "/" + action);
    } else if (action === "members") {
      changedMembers = base;
      keys.add(base + "/members");
      keys.add(base + "/codes");
      keys.add(base + "/invitations");
    } else if (action === "events") {
      keys.add(base + "/events");
    } else {
      keys.add("/groups");
      if (id === "join") keys.add("/invitations");
      else if (id) keys.add(base);
      if (id) keys.add("/history");
      if (!action && method === "DELETE") keys.add("/groups/archived");
      if (action === "membership" && conflict) keys.add(base + "/members");
    }
  } else if (resource === "invitations") {
    keys.add("/invitations");
    if (action === "accept") {
      keys.add("/groups");
      keys.add("/history");
    }
  } else if (resource === "history") {
    keys.add("/history");
  } else return;

  void client.invalidateQueries({
    predicate: ({ queryKey: [key, historyEvent, historyDraw], state }) => {
      if (typeof key !== "string") return false;
      if (
        key === "/history" &&
        eventId &&
        historyEvent &&
        historyEvent !== eventId
      )
        return false;
      if (
        resource === "history" &&
        key === "/history" &&
        historyDraw &&
        historyDraw !== id
      )
        return false;
      if (keys.has(key)) return true;
      if (key.endsWith("/events?view=current"))
        return (
          keys.has(key.split("?")[0]) ||
          (Array.isArray(state.data) &&
            state.data.some((e) => e.id === eventId))
        );
      if (key.endsWith("/events?view=past"))
        return action === "close" && keys.has(key.split("?")[0]);
      if (changedMembers && key.startsWith(changedMembers + "/counts?"))
        return true;
      if (!eventId || !key.startsWith("/groups/")) return false;
      if (action === "draw" && key.endsWith("/counts?event_id=" + eventId))
        return true;
      // A late response can arrive after the event screen has unmounted.
      const data = state.data;
      if (key.endsWith("/events"))
        return Array.isArray(data) && data.some((e) => e.id === eventId);
      return (
        (data as { nearest_event?: { id: string } } | undefined)?.nearest_event
          ?.id === eventId
      );
    },
  });
}
export function useAction<T, R = void>(
  fn: (data: T) => Promise<R>,
  onSuccess?: (data: R) => void,
) {
  return useMutation({
    mutationFn: fn,
    onSuccess: (result) => onSuccess?.(result),
  });
}

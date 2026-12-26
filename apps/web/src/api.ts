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
    throw new ApiError(
      res.status,
      data.error?.message ?? "Заявката не успя. Опитай отново.",
    );
  }
  return res.status === 204 ? (undefined as T) : res.json();
}
export function useData<T>(path: string, poll?: number, enabled = true) {
  return useQuery({
    queryKey: [path],
    queryFn: ({ signal }) => api<T>(path, "GET", undefined, signal),
    refetchInterval: poll,
    enabled,
  });
}
export function refresh() {
  return client.invalidateQueries({ predicate: (q) => q.queryKey[0] != "/me" });
}
export function useAction<T, R = void>(
  fn: (data: T) => Promise<R>,
  onSuccess?: (data: R) => void,
) {
  return useMutation({
    mutationFn: fn,
    onSuccess: (r) => {
      onSuccess?.(r);
      void refresh();
    },
    onError: (err) => {
      if (err instanceof ApiError && err.status === 409) void refresh();
    },
  });
}

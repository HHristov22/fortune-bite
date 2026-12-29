import { QueryClient, useQuery, useMutation } from "@tanstack/react-query";
import { ApiError, request } from "./api/http";
import { invalidateWrite } from "./api/invalidateWrite";
export { ApiError, csrfCookie } from "./api/http";
export const client = new QueryClient({
  defaultOptions: { queries: { retry: false, staleTime: 0, gcTime: 0 } },
});
export async function api<T = void>(
  path: string,
  method = "GET",
  body?: unknown,
  signal?: AbortSignal,
  version?: number,
): Promise<T> {
  try {
    const result = await request<T>(path, method, body, signal, version);
    if (method !== "GET") invalidateWrite(client, path, false, method);
    return result;
  } catch (error) {
    if (error instanceof ApiError) {
      if (
        error.status === 401 &&
        path !== "/me" &&
        path !== "/auth/login" &&
        path !== "/auth/recover"
      )
        window.dispatchEvent(new Event("session-ended"));
      if (error.status === 409 && method !== "GET")
        invalidateWrite(client, path, true, method);
    }
    throw error;
  }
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
export function useAction<T, R = void>(
  fn: (data: T) => Promise<R>,
  onSuccess?: (data: R) => void,
) {
  return useMutation({
    mutationFn: fn,
    onSuccess: (result) => onSuccess?.(result),
  });
}

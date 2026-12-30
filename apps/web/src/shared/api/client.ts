import { useContext } from "react";
import { Live } from "./live";
import { useQuery, useMutation, type QueryClient } from "@tanstack/react-query";
export { ApiError, csrfCookie } from "./http";
export interface Resource<T> {
  path: string;
  load: (signal: AbortSignal) => Promise<T>;
  boundary?: (data: T) => number | false;
  stopPolling?: (data: T) => boolean;
  freshFor?: number | ((data: T) => number);
  keepFor?: number;
  version?: number;
}

export const minute = 60_000;
export const day = minute * 60 * 24;

function options<T>({ path, load, keepFor, version }: Resource<T>) {
  return {
    queryKey: version === undefined ? [path] : [path, version],
    queryFn: ({ signal }: { signal: AbortSignal }) => load(signal),
    gcTime: keepFor ?? 0,
  };
}

export function prefetch<T>(client: QueryClient, resource: Resource<T>) {
  const query = options(resource);
  const cached = client.getQueryData<T>(query.queryKey);
  const fresh = resource.freshFor;
  return client.prefetchQuery({
    ...query,
    staleTime:
      typeof fresh === "function" ? (cached ? fresh(cached) : 0) : fresh,
  });
}

export function useData<T>(
  resource: Resource<T>,
  poll?: number,
  enabled = true,
) {
  const live = useContext(Live);
  const { stopPolling, freshFor, boundary } = resource;
  return useQuery({
    ...options(resource),
    staleTime: ({ state }) =>
      typeof freshFor === "function"
        ? state.data === undefined
          ? 0
          : freshFor(state.data)
        : (freshFor ?? 0),
    refetchInterval: ({ state }) => {
      if (state.data !== undefined && stopPolling?.(state.data)) return false;
      const deadline = state.data !== undefined && boundary?.(state.data);
      if (poll) return deadline ? Math.min(poll, deadline) : poll;
      if (live && state.status === "error" && !state.data) return 15000;
      return deadline || false;
    },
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

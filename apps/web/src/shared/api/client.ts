import { QueryClient, useQuery, useMutation } from "@tanstack/react-query";
export { ApiError, csrfCookie } from "./http";
export const client = new QueryClient({
  defaultOptions: { queries: { retry: false, staleTime: 0, gcTime: 0 } },
});
export interface Resource<T> {
  path: string;
  load: (signal: AbortSignal) => Promise<T>;
}
export function useData<T>(
  { path, load }: Resource<T>,
  poll?: number,
  enabled = true,
) {
  return useQuery({
    queryKey: [path],
    queryFn: ({ signal }) => load(signal),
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

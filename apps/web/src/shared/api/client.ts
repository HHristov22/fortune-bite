import { useQuery, useMutation } from "@tanstack/react-query";
export { ApiError, csrfCookie } from "./http";
export interface Resource<T> {
  path: string;
  load: (signal: AbortSignal) => Promise<T>;
  stopPolling?: (data: T) => boolean;
}
export function useData<T>(
  { path, load, stopPolling }: Resource<T>,
  poll?: number,
  enabled = true,
) {
  return useQuery({
    queryKey: [path],
    queryFn: ({ signal }) => load(signal),
    refetchInterval: poll
      ? ({ state }) =>
          state.data !== undefined && stopPolling?.(state.data) ? false : poll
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

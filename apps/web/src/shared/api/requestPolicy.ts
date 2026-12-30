import { useFallback } from "./live";
import { useEffect, useState } from "react";
import { ApiError, useData, type Resource } from "./client";

export function isTransient(error: unknown) {
  return (
    error instanceof ApiError && (error.status === 0 || error.status >= 500)
  );
}

// Preserve a draft across a failed poll. Once access is denied even a
// subsequent network failure must not reveal stale data before a successful GET.
export function useReadableData<T>({
  data,
  error,
}: {
  data: T;
  error: Error | null;
}) {
  const [blocked, setBlocked] = useState(false);
  useEffect(() => {
    if (!error) setBlocked(false);
    else if (!isTransient(error)) setBlocked(true);
  }, [error]);
  return error && (blocked || !isTransient(error)) ? undefined : data;
}

export function useTableData<T>(resource: Resource<T>, interval: number) {
  const query = useData<T>(resource, useFallback(interval));
  return {
    data: useReadableData(query),
    error: query.error,
    isPending: query.isPending,
  };
}

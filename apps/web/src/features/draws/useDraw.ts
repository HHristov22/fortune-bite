import { useQueryClient } from "@tanstack/react-query";
import { useChange } from "../changes";
import { myDraws, drawFortune } from "./api";
import { useEffect, useRef, useState } from "react";
import type { components } from "../../api/generated/types";
import { isTransient, useTableData } from "../../shared/api/requestPolicy";

type Personal = components["schemas"]["Personal"];
type Result = components["schemas"]["Result"];

function readPending(key: string) {
  try {
    return sessionStorage.getItem(key);
  } catch {
    return null;
  }
}

function storePending(key: string, id: string | null) {
  try {
    if (id) sessionStorage.setItem(key, id);
    else sessionStorage.removeItem(key);
  } catch {
    // When storage is disabled the mounted draw still retains its request ID.
  }
}

function recordResult(old: Personal | undefined, result: Result) {
  if (!old || old.results.some((r) => r.draw_id === result.draw_id)) return old;
  const remaining = Math.max(0, old.remaining - 1);
  return {
    ...old,
    result,
    results: [result, ...old.results],
    remaining,
    can_draw: old.can_draw && remaining > 0,
  };
}

// The workspace is keyed by account and the draw by event. Retain the same
// request across retries and reloads until either endpoint confirms the result.
export function useDraw(eventId: string, userId: string) {
  const client = useQueryClient();
  const resource = myDraws(eventId);
  const { path } = resource;
  const me = useTableData(resource, 5000);
  const key = "draw:" + userId + ":/events/" + eventId;
  const pending = useRef<string | null>(null);
  const [result, setResult] = useState<Result>();

  useEffect(() => {
    pending.current = readPending(key);
    return () => {
      pending.current = null;
    };
  }, [key]);

  const { mutate, data, error, isPending, reset } = useChange(
    async (request_id: string, refresh) => {
      const send = () => drawFortune(eventId, request_id, refresh);
      try {
        return await send();
      } catch (failure) {
        // Navigation or an earlier GET may have settled this request already.
        if (pending.current !== request_id || !isTransient(failure))
          throw failure;
        return send();
      }
    },
  );

  useEffect(() => {
    const id = pending.current;
    if (!id) return;
    const polled = me.data?.results.find((r) => r.request_id === id);
    const confirmed = polled ?? (data?.request_id === id ? data : undefined);
    if (confirmed) {
      // Detach from a late POST so it cannot reopen a dismissed result or
      // replace a subsequent draw with an error.
      reset();
      setResult(confirmed);
      if (!polled && !me.error)
        client.setQueryData<Personal>([path], (old) =>
          recordResult(old, confirmed),
        );
    } else if (!error || isTransient(error)) return;
    storePending(key, null);
    pending.current = null;
  }, [me.data, me.error, data, error, key, path, reset, client]);

  function draw() {
    const id = (pending.current ??= crypto.randomUUID());
    storePending(key, id);
    mutate(id);
  }

  return {
    me,
    draw,
    error,
    isPending,
    result,
    dismiss: () => setResult(undefined),
  };
}

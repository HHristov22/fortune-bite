import { useFallback } from "../../shared/api/live";
import { useQueryClient } from "@tanstack/react-query";
import { useChange, useRefresh } from "../changes";
import { myDraws, drawFortune } from "./api";
import { useEffect, useRef, useState } from "react";
import type { components } from "../../api/generated/types";
import { useData } from "../../shared/api/client";
import { isTransient, useReadableData } from "../../shared/api/requestPolicy";

type Personal = components["schemas"]["Personal"];
export type Tray = Pick<
  Personal,
  "remaining" | "total" | "pending" | "failed" | "can_draw"
>;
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
export function useDraw(eventId: string, userId: string, tray?: Tray) {
  const client = useQueryClient();
  const refresh = useRefresh();
  const resource = myDraws(eventId);
  const { path } = resource;
  const key = "draw:" + userId + ":/events/" + eventId;
  const [restored] = useState(() => readPending(key));
  const pending = useRef<string | null>(restored);
  const [recover, setRecover] = useState(!!restored);
  const [result, setResult] = useState<Result>();
  // The table already knows the stock. Only look up private results when
  // recovering an interrupted draw or viewing a standalone legacy occasion.
  const interval = useFallback(5000);
  const personal = useData(
    resource,
    recover ? 5000 : interval,
    !tray || recover,
  );
  const mine = useReadableData(personal);
  useEffect(
    () => () => {
      pending.current = null;
    },
    [],
  );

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
    if (!tray || !isPending || recover) return;
    const slow = window.setTimeout(() => setRecover(true), 1800);
    return () => window.clearTimeout(slow);
  }, [!!tray, isPending, recover]);

  useEffect(() => {
    const id = pending.current;
    if (!id) return;
    const polled = mine?.results.find((r) => r.request_id === id);
    const confirmed = polled ?? (data?.request_id === id ? data : undefined);
    if (confirmed) {
      // Detach from a late POST so it cannot reopen a dismissed result or
      // replace a subsequent draw with an error.
      if (polled && !data) refresh({ kind: "draw", event: eventId })(false);
      reset();
      setResult(confirmed);
      if (!tray && !polled && !personal.error)
        client.setQueryData<Personal>([path], (old) =>
          recordResult(old, confirmed),
        );
    } else if (!error || isTransient(error)) {
      if (error) setRecover(true);
      return;
    }
    setRecover(false);
    storePending(key, null);
    pending.current = null;
  }, [
    mine,
    personal.error,
    data,
    error,
    key,
    path,
    reset,
    client,
    tray,
    refresh,
    eventId,
  ]);

  function draw() {
    const id = (pending.current ??= crypto.randomUUID());
    storePending(key, id);
    mutate(id);
  }

  return {
    me: {
      data: tray ?? mine,
      error: !tray || recover ? personal.error : null,
      isPending: personal.isPending,
    },
    draw,
    error,
    isPending,
    result,
    dismiss: () => setResult(undefined),
  };
}

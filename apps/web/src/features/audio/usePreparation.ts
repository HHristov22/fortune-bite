import { useFallback } from "../../shared/api/live";
import { preparation, processAudio } from "./api";
import { queryOptions, useQuery } from "@tanstack/react-query";
import { useEffect } from "react";
import type { Management } from "../../shared/api/events";

type RecordingState = Pick<
  Management,
  | "id"
  | "audio_mode"
  | "read_only"
  | "status"
  | "count"
  | "pending"
  | "failed"
  | "is_owner"
> & {
  fortunes: readonly Pick<
    Management["fortunes"][number],
    "id" | "content_version"
  >[];
};

// A recording can be ready before the next management poll ever sees it pending.
// Track visible content versions, not just totals or unrelated writer settings.
export function preparationQuery(event: RecordingState) {
  const { path, load } = preparation(event.id);
  const versions = Object.fromEntries(
    event.fortunes.map(({ id, content_version }) => [id, content_version]),
  );
  const snapshot = {
    owner: event.is_owner,
    count: event.count,
    pending: event.pending,
    failed: event.failed,
    versions,
  };
  return queryOptions({
    queryKey: [path, snapshot] as const,
    queryFn: ({ signal }) => load(signal),
    // Keep an unchanged player mounted when another recording changes.
    // Never carry preview data across events or changes of access.
    placeholderData: (previous, previousQuery) => {
      if (!previous || !previousQuery) return;
      const [oldPath, prior] = previousQuery.queryKey;
      if (oldPath !== path || prior.owner !== event.is_owner) return;
      return {
        ...previous,
        items: previous.items.filter(
          ({ fortune_id }) =>
            versions[fortune_id] === prior.versions[fortune_id],
        ),
      };
    },
  });
}

function stillPending(data?: { items: { status: string }[] }) {
  return data?.items.some((item) => item.status === "pending");
}

export function usePreparation(event: RecordingState) {
  const eventId = event.id;
  const enabled =
    event.audio_mode === "required" && event.count > 0 && !event.read_only;
  const poll = event.pending > 0 || event.status === "preparing";
  const fallback = useFallback(3000);
  const progress = useQuery({
    ...preparationQuery(event),
    enabled,
    refetchInterval: (query) =>
      poll || stillPending(query.state.data) ? (fallback ?? false) : false,
  });
  const pending = stillPending(progress.data);
  useEffect(() => {
    if (!import.meta.env.PROD || !enabled || !poll || !pending) return;
    const wake = () => {
      if (!document.hidden) void processAudio(eventId).catch(() => undefined);
    };
    const handle = window.setInterval(wake, 15000);
    return () => window.clearInterval(handle);
  }, [enabled, poll, pending, eventId]);
  return progress;
}

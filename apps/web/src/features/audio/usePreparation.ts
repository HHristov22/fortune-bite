import { preparation, processAudio } from "./api";
import { useEffect } from "react";
import { useData } from "../../shared/api/client";

export function usePreparation(
  eventId: string,
  enabled: boolean,
  poll: boolean,
) {
  const progress = useData(
    preparation(eventId),
    poll ? 3000 : undefined,
    enabled,
  );
  const pending = progress.data?.items.some(
    (item) => item.status === "pending",
  );
  // The event poll can observe the last completed recording before this query does.
  const { refetch } = progress;
  useEffect(() => {
    if (enabled && !poll && pending) void refetch();
  }, [enabled, poll, pending, refetch]);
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

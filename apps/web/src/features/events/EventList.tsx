import { useFallback } from "../../shared/api/live";
import { currentEvents, pastEvents } from "./api";
import { useEffect, useRef } from "react";
import { useInfiniteQuery } from "@tanstack/react-query";
import { Link } from "react-router-dom";
import { GroupCounts } from "./GroupCounts";
import { Pastry, trayCount } from "../../shared/components/Pastry";
import { Settings2, CalendarDays, ArrowRight } from "lucide-react";
import { useData } from "../../shared/api/client";
import { Feedback } from "../../shared/components/ui";
import type { Celebration } from "../../shared/api/events";
import { labels, Schedule } from "./EventHeading";

export function EventList({
  groupId,
  host,
}: {
  groupId: string;
  host: boolean;
}) {
  const events = useData(currentEvents(groupId), useFallback(5000));
  const current = events.data;
  const { path } = pastEvents(groupId);
  const archive = useInfiniteQuery({
    queryKey: [path],
    initialPageParam: "",
    enabled: !!current,
    queryFn: ({ pageParam, signal }) =>
      pastEvents(groupId, pageParam).load(signal),
    getNextPageParam: (last) => last.next_before,
  });
  const previous = useRef<Celebration[]>([]);
  const { refetch } = archive;
  useEffect(() => {
    if (!current) return;
    const active = new Set(current.map((e) => e.id));
    if (
      previous.current.some((e) => groupId === e.group_id && !active.has(e.id))
    )
      void refetch();
    previous.current = current;
  }, [groupId, current, refetch]);
  // An occasion can close between the current list and the archive response.
  const past = archive.data?.pages.flatMap((page) => page.items) ?? [];
  const archived = new Set(past.map((e) => e.id));
  const active = current?.filter((e) => !archived.has(e.id));
  return (
    <>
      <Feedback error={events.error} busy={events.isPending} />
      {active?.map((e) => (
        <EventCard key={e.id} event={e} host={host} />
      ))}
      {current && <Feedback error={archive.error} busy={archive.isPending} />}
      {archive.isError && !archive.isFetchNextPageError && (
        <button
          className="secondary self-start"
          disabled={archive.isFetching}
          onClick={() => void refetch()}
        >
          Зареди миналите празници отново
        </button>
      )}
      {!!past.length && (
        <>
          <h2 className="section-title mt-5">
            <CalendarDays />
            Минали празници
          </h2>
          {past.map((e) => (
            <EventCard key={e.id} event={e} host={host} />
          ))}
        </>
      )}
      {archive.hasNextPage && (
        <button
          className="secondary self-start"
          disabled={archive.isFetching}
          onClick={() => void archive.fetchNextPage()}
        >
          {archive.isFetchingNextPage ? "Зареждаме…" : "Още минали празници"}
        </button>
      )}
      {active && (
        <GroupCounts
          key={groupId}
          groupId={groupId}
          events={[...active, ...past]}
        />
      )}
    </>
  );
}

function EventCard({ event: e, host }: { event: Celebration; host: boolean }) {
  const tray = trayCount(e);
  return (
    <article className="card event-card">
      <Pastry {...tray} />
      <div className="event-details">
        <span className={"status-tag " + e.status}>
          {e.status === "open" && !e.remaining
            ? e.pending
              ? "Подготвяме още парчета"
              : e.failed
                ? "Липсват записи"
                : "Останаха само трохи!"
            : e.read_only && e.status !== "closed"
              ? "Срокът изтече"
              : labels[e.status]}
        </span>
        <h3>{e.title}</h3>
        {(e.status === "open" || e.status === "scheduled") && (
          <b>
            {tray.remaining === 1 ? "Остава" : "Остават"} {tray.remaining} от{" "}
            {tray.total}
          </b>
        )}
        <StockNotice event={e} />
        <Schedule event={e} />
      </div>
      <div className="row">
        {host && !e.read_only && (
          <Link className="btn secondary" to={"/events/" + e.id + "/manage"}>
            <Settings2 />
            Управление
          </Link>
        )}
        <Link className="btn" to={"/events/" + e.id}>
          {e.status === "closed" ? "Виж късметите" : "Отвори"}
          <ArrowRight />
        </Link>
      </div>
    </article>
  );
}

export function StockNotice({ event: e }: { event: Celebration }) {
  if (e.status !== "open" && e.status !== "scheduled") return null;
  return (
    <>
      {e.pending > 0 && (
        <p role="status">
          Подготвяме още {e.pending} {e.pending === 1 ? "парче" : "парчета"}.
        </p>
      )}
      {e.failed > 0 && <p role="status">Късмети без запис · {e.failed}</p>}
    </>
  );
}

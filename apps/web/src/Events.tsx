import type { components } from "./api/generated/types";
import { lastDay } from "./time";
import { usePreparation, Recording } from "./Voice";
import { Deadline, Reading } from "./TableFields";
import { FortuneCatalog } from "./FortuneCatalog";
import { Banitsa } from "./Banitsa";
import { Draw, authorLabel } from "./Draw";
import { useEffect, useRef, useState } from "react";
import { useInfiniteQuery } from "@tanstack/react-query";
import { Link, Navigate, useParams } from "react-router-dom";
import { GroupCounts, Pastry, trayCount } from "./GroupSummary";
import {
  Plus,
  BookOpen,
  Settings2,
  CalendarDays,
  ArrowRight,
} from "lucide-react";
import { api, client, useAction, useData } from "./api";
import { Back, Feedback, Modal } from "./ui";
import { ChangeWriters, Proposals } from "./Writers";

const labels = {
  draft: "Събираме късмети",
  collecting: "Събираме късмети",
  preparing: "Озвучаваме късметите",
  ready: "Баницата е на трапезата!",
  scheduled: "Насрочена",
  open: "Баницата е на трапезата!",
  closed: "Празникът приключи",
};
export type Celebration = components["schemas"]["Event"];
type Fortune = components["schemas"]["Fortune"];
export type Management = components["schemas"]["Management"];
function Schedule({ event: e }: { event: Celebration }) {
  if (e.read_only || !e.ends_at) return null;
  const day = new Date(lastDay(e.ends_at)).toLocaleDateString("bg-BG", {
    dateStyle: "long",
    timeZone: "UTC",
  });
  return <p>До {day} включително</p>;
}
function PastEvent({
  event: e,
  embedded = false,
}: {
  event: Management;
  embedded?: boolean;
}) {
  const archive = useData<components["schemas"]["ArchivedFortune"][]>(
    "/events/" + e.id + "/archive",
    undefined,
    e.status === "closed",
  );
  const items = e.status === "closed" ? archive.data : e.fortunes;
  return (
    <>
      {!embedded && <Heading event={e} />}
      <div className="banitsa-layout">
        <Plate event={e} />
        <section className="card stack fortune-box">
          <h2>Късметите от баницата</h2>
          {e.status === "closed" && (
            <Feedback error={archive.error} busy={archive.isPending} />
          )}
          {items?.length === 0 && <p>Няма късмети за показване.</p>}
          {!!items?.length && (
            <div
              className="fortune-sheets"
              role="region"
              aria-label="Късметите от баницата"
              tabIndex={0}
            >
              {items.map((f, i) => (
                <article className="fortune-sheet" key={i}>
                  <blockquote>{f.display_text}</blockquote>
                  <strong>{authorLabel(f)}</strong>
                </article>
              ))}
            </div>
          )}
        </section>
      </div>
    </>
  );
}

export function EventList({ base, host }: { base: string; host: boolean }) {
  const events = useData<Celebration[]>(base + "/events?view=current", 5000);
  const current = events.data;
  const path = base + "/events?view=past";
  const archive = useInfiniteQuery({
    queryKey: [path],
    initialPageParam: "",
    enabled: !!current,
    queryFn: ({ pageParam, signal }) =>
      api<components["schemas"]["ArchivePage"]>(
        path + (pageParam ? "&before=" + encodeURIComponent(pageParam) : ""),
        "GET",
        undefined,
        signal,
      ),
    getNextPageParam: (last) => last.next_before,
  });
  const previous = useRef<Celebration[]>([]);
  const { refetch } = archive;
  useEffect(() => {
    if (!current) return;
    const active = new Set(current.map((e) => e.id));
    if (
      previous.current.some(
        (e) => base === "/groups/" + e.group_id && !active.has(e.id),
      )
    )
      void refetch();
    previous.current = current;
  }, [base, current, refetch]);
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
        <GroupCounts key={base} base={base} events={[...active, ...past]} />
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

export function TableBanitsa({
  eventId,
  userId,
}: {
  eventId: string;
  userId: string;
}) {
  const { data: e, error } = useData<Management>(
    "/events/" + eventId + "/manage",
    4000,
  );
  if (!e || error) return <Feedback busy={!error} error={error} />;
  return <TableContent event={e} userId={userId} />;
}

function Plate({ event: e }: { event: Management }) {
  if (!e.read_only && (e.status === "open" || e.status === "scheduled"))
    return <Draw key={e.id} base={"/events/" + e.id} />;
  return (
    <section className="draw-stage stack" aria-label="Баница с късмети">
      <div className="tray">
        <Banitsa {...trayCount(e)} />
      </div>
      <strong>{e.read_only ? "Празникът приключи" : "Събираме късмети"}</strong>
      {!e.read_only && !e.count && <p>Още няма парчета.</p>}
    </section>
  );
}

function TableContent({
  event: e,
  userId,
}: {
  event: Management;
  userId?: string;
}) {
  const counts = <GroupCounts base={"/groups/" + e.group_id} events={[e]} />;
  if (e.read_only)
    return (
      <>
        <PastEvent event={e} embedded />
        {counts}
      </>
    );
  return (
    <>
      <div className="row spread">
        <div className="row">
          {e.status === "open" && (
            <span className="status-tag open">{labels.open}</span>
          )}
          <Schedule event={e} />
        </div>
        {e.is_owner && (
          <Link className="btn secondary" to={"/events/" + e.id + "/manage"}>
            <Settings2 /> Управление
          </Link>
        )}
      </div>
      <div className="banitsa-layout">
        <Plate event={e} />
        <div className="stack">
          <Writings event={e} userId={userId} />
          <Proposals event={e} />
          {e.is_owner && <WriterPolicy event={e} />}
        </div>
      </div>
      {counts}
    </>
  );
}

function WriterPolicy({ event: e }: { event: Management }) {
  const [open, show] = useState(false);
  return (
    <>
      <button className="secondary" onClick={() => show(true)}>
        <Settings2 />
        {e.writer_mode === "review" ? "С моето одобрение" : "Свободно добавяне"}
      </button>
      {open && <ChangeWriters event={e} close={() => show(false)} />}
    </>
  );
}

function StockNotice({ event: e }: { event: Celebration }) {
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

function Counter({ event: e }: { event: Celebration }) {
  return (
    <div className="stack" aria-live="polite">
      <b>Добавени късмети · {e.count}</b>
      {e.count >= 200 && <p>Баницата е пълна. В нея има 200 късмета.</p>}
    </div>
  );
}

function AddFortunes({ event: e }: { event: Celebration }) {
  const [mode, show] = useState<"editor" | "catalog">();
  const base = "/events/" + e.id;
  const review = e.writer_mode === "review" && !e.is_owner;
  if (!e.can_write || e.count >= 200 || e.read_only) return null;
  return (
    <>
      <button onClick={() => show("editor")}>
        <Plus />
        {review ? "Предложи късмет" : "Добави късмети"}
      </button>
      {(mode === "editor" || (mode === "catalog" && review)) && (
        <Modal
          title={review ? "Предложи късмет" : "Добави късмети"}
          onClose={() => show(undefined)}
        >
          <Editor
            key={e.audio_mode}
            base={base}
            withAudio={e.audio_mode === "required"}
            review={review}
            onBrowse={review ? undefined : () => show("catalog")}
            onDone={() => show(undefined)}
          />
        </Modal>
      )}
      {mode === "catalog" && !review && (
        <FortuneCatalog
          base={base}
          version={e.version}
          capacity={200 - e.count}
          dismiss={() => show("editor")}
          done={() => show(undefined)}
        />
      )}
    </>
  );
}

function Editor({
  base,
  item,
  onDone,
  withAudio,
  review = false,
  onBrowse,
}: {
  onBrowse?: () => void;
  review?: boolean;
  base: string;
  item?: Fortune;
  onDone: () => void;
  withAudio: boolean;
}) {
  const [display, set] = useState(item?.display_text ?? "");
  const save = useAction(
    () =>
      api(
        base + "/fortunes" + (item ? "/" + item.id : ""),
        item ? "PATCH" : "POST",
        {
          display_text: display,
          expected_audio_mode: withAudio ? "required" : "text_only",
          content_version: item?.content_version,
        },
      ),
    () => {
      set("");
      onDone();
    },
  );
  return (
    <form
      className="stack"
      onSubmit={(e) => {
        e.preventDefault();
        if (!save.isPending && display.trim()) save.mutate(undefined);
      }}
    >
      <label>
        Текст на късмета
        <textarea
          required
          maxLength={400}
          value={display}
          onChange={(e) => {
            save.reset();
            set(e.target.value);
          }}
        />
      </label>
      {review && <p>Късметът ще влезе в баницата след одобрение.</p>}
      <Feedback
        error={save.error}
        success={save.isSuccess ? "Късметът е записан." : ""}
      />
      <button disabled={save.isPending || !display.trim()}>
        {item
          ? "Запази промените"
          : review
            ? "Изпрати за одобрение"
            : "Добави късмет"}
      </button>
      {onBrowse && (
        <button
          className="secondary"
          type="button"
          disabled={save.isPending || !!display.trim()}
          onClick={onBrowse}
        >
          <BookOpen />
          Добави от каталога
        </button>
      )}
    </form>
  );
}

function Writings({
  event: e,
  userId,
}: {
  event: Management;
  userId?: string;
}) {
  const base = "/events/" + e.id;
  const recordings = usePreparation(
    base,
    e.audio_mode === "required" && e.count > 0 && !e.read_only,
    e.pending > 0 || e.status === "preparing",
  );
  const byFortune = new Map(
    recordings.data?.items.map((item) => [item.fortune_id, item]),
  );
  const [edit, set] = useState<Fortune>();
  const remove = useAction((f: Fortune) =>
    api(
      base + "/fortunes/" + f.id,
      "DELETE",
      undefined,
      undefined,
      f.content_version,
    ),
  );
  return (
    <section className="card stack fortune-box">
      <h2>{e.is_owner ? "Всички късмети" : "Моите текстове"}</h2>
      <Counter event={e} />
      <Feedback error={remove.error || recordings.error} />
      {e.audio_mode === "required" && e.count > 0 && recordings.data && (
        <p role="status">
          {recordings.data.total === 1
            ? recordings.data.ready === 1
              ? "Записът е готов"
              : "Записът още не е готов"
            : `Готови ${recordings.data.ready} от ${recordings.data.total} записа`}
          {recordings.data.failed > 0 &&
            ` · Неуспешни записи ${recordings.data.failed}`}
        </p>
      )}
      {!e.fortunes.length && (
        <p>
          {e.is_owner
            ? "Все още няма добавени късмети."
            : "Още нямаш свои късмети в баницата."}
        </p>
      )}
      {!!e.fortunes.length && (
        <div
          className="fortune-sheets"
          role="region"
          aria-label={e.is_owner ? "Всички късмети" : "Моите текстове"}
          tabIndex={0}
        >
          {e.fortunes.map((f) => {
            const recording = byFortune.get(f.id);
            return (
              <article key={f.id} className="entry fortune-sheet">
                <p>{f.display_text}</p>
                <strong>{authorLabel(f)}</strong>
                {e.audio_mode === "required" && recording && (
                  <Recording item={recording} base={base} />
                )}
                {!f.drawn &&
                  e.can_write &&
                  (e.is_owner || f.author_id === userId) && (
                    <div className="row sheet-actions">
                      {f.author_id === userId &&
                        (e.is_owner || e.writer_mode === "all") && (
                          <button className="quiet" onClick={() => set(f)}>
                            Редактирай
                          </button>
                        )}
                      <button
                        className="quiet"
                        disabled={remove.isPending}
                        onClick={() => {
                          if (confirm("Да премахна ли късмета?"))
                            remove.mutate(f);
                        }}
                      >
                        Премахни
                      </button>
                    </div>
                  )}
              </article>
            );
          })}
        </div>
      )}
      <AddFortunes event={e} />
      {edit && (
        <Modal title="Редактирай късмета" onClose={() => set(undefined)}>
          <Editor
            key={e.audio_mode}
            withAudio={e.audio_mode === "required"}
            base={base}
            item={edit}
            onDone={() => set(undefined)}
          />
        </Modal>
      )}
    </section>
  );
}
function EventSettings({ event: e }: { event: Management }) {
  const base = "/events/" + e.id;
  const save = useAction((data: FormData) =>
    api(base, "PATCH", {
      expected_version: e.version,
      ...Object.fromEntries(data),
    }),
  );
  const close = useAction(() =>
    api(base + "/close", "POST", { expected_version: e.version }),
  );
  return (
    <section className="card stack">
      <h2>Настройки на баницата</h2>
      <form
        key={[e.ends_at, e.voice_id, e.audio_mode].join(":")}
        className="stack"
        onChange={() => save.reset()}
        onSubmit={(ev) => {
          ev.preventDefault();
          if (!save.isPending) save.mutate(new FormData(ev.currentTarget));
        }}
      >
        <Deadline endsAt={e.ends_at} />
        {e.count === 0 && <Reading event={e} />}
        <Feedback
          error={save.error}
          success={save.isSuccess ? "Промените са запазени." : ""}
        />
        <button disabled={save.isPending}>Запази настройките</button>
      </form>
      <WriterPolicy event={e} />
      <p>
        Опитаха баницата · {e.drawn_count} от {e.member_count}
      </p>
      <Feedback error={close.error} />
      {(e.status === "open" || e.status === "scheduled") && (
        <button
          className="secondary"
          disabled={close.isPending}
          onClick={() => {
            if (
              confirm(
                `Да прибера ли „${e.title}“ за всички? Остават ${e.remaining} готови парчета. След това никой няма да може да взема парчета.`,
              )
            )
              close.mutate(undefined);
          }}
        >
          Прибери баницата
        </button>
      )}
    </section>
  );
}
function Heading({ event: e }: { event: Celebration }) {
  return (
    <>
      <Back to={"/groups/" + e.group_id}>Към трапезата</Back>
      <h1>{e.title}</h1>
    </>
  );
}

export function Manage({ userId }: { userId: string }) {
  const { data: e, error } = useData<Management>(
    "/events/" + useParams().eventId + "/manage",
    4000,
  );
  if (!e || error) return <Feedback busy={!error} error={error} />;
  if (!e.is_owner) return <Navigate to={"/groups/" + e.group_id} replace />;
  if (e.read_only) return <PastEvent event={e} />;
  return (
    <>
      <Heading event={e} />
      <div className="banitsa-layout">
        <div className="stack">
          <Plate event={e} />
          <EventSettings key={e.id} event={e} />
        </div>
        <div className="stack">
          <Writings event={e} userId={userId} />
          <Proposals event={e} />
        </div>
      </div>
    </>
  );
}

export function EventPage() {
  const { data: e, error } = useData<Management>(
    "/events/" + useParams().eventId + "/manage",
    4000,
  );
  if (!e || error) return <Feedback busy={!error} error={error} />;
  if (!e.has_legacy) return <Navigate to={"/groups/" + e.group_id} replace />;
  const user = client.getQueryData<{ id: string }>(["/me"]);
  return (
    <>
      <Heading event={e} />
      <TableContent event={e} userId={user?.id} />
    </>
  );
}

import type { components } from "./api/generated/types";
import { lastDay } from "./time";
import { AudioNotice, usePreparation, Recording } from "./Voice";
import { DraftCleanup } from "./DraftCleanup";
import { Draw } from "./Draw";
import { lazy, Suspense, useEffect, useRef, useState } from "react";
import { useInfiniteQuery } from "@tanstack/react-query";
import { Link, Navigate, useParams } from "react-router-dom";
import { GroupCounts, Pastry } from "./GroupSummary";
import {
  Plus,
  PencilLine,
  Settings2,
  CalendarDays,
  ArrowRight,
} from "lucide-react";
import { api, useAction, useData } from "./api";
import { Back, Feedback, Modal } from "./ui";
import { ChangeWriters, Proposals } from "./Writers";

const Draft = lazy(() => import("./Draft"));

const labels = {
  draft: "Чернова",
  collecting: "Събираме късмети",
  preparing: "Озвучаваме късметите",
  ready: "Готова за поднасяне",
  scheduled: "Насрочена",
  open: "Баницата е на трапезата!",
  closed: "Празникът приключи",
};
export type Celebration = components["schemas"]["Event"];
type Fortune = components["schemas"]["Fortune"];
export type Management = components["schemas"]["Management"];
type Mine = components["schemas"]["Contributions"];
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
  event: Management | Mine;
  embedded?: boolean;
}) {
  const archive = useData<components["schemas"]["ArchivedFortune"][]>(
    "/events/" + e.id + "/archive",
    undefined,
    e.status === "closed",
  );
  return (
    <>
      {!embedded && <Heading event={e} />}
      {e.status === "closed" ? (
        <>
          <h2>Късметите от баницата</h2>
          <Feedback error={archive.error} busy={archive.isPending} />
          {archive.data?.map((f, i) => (
            <article key={i} className="card stack">
              <blockquote>{f.display_text}</blockquote>
              <div className="row spread">
                <strong>
                  {f.source === "builtin"
                    ? "От FortuneBite"
                    : f.author_username
                      ? "От @" + f.author_username
                      : "Без подпис"}
                </strong>
              </div>
            </article>
          ))}
          {archive.data?.length === 0 && <p>Няма късмети за показване.</p>}
        </>
      ) : (
        <>
          <p>Срокът изтече, преди баницата да бъде поднесена.</p>
          {e.is_owner && "member_count" in e ? (
            <DraftCleanup event={e} />
          ) : (
            e.fortunes.map((f) => (
              <blockquote className="card" key={f.id}>
                {f.display_text}
              </blockquote>
            ))
          )}
        </>
      )}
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
  const expiredDraft = e.read_only && e.status !== "closed";
  return (
    <article className="card event-card">
      {(e.status === "open" || e.status === "scheduled") && (
        <Pastry total={e.total} remaining={e.remaining} />
      )}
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
            {e.remaining === 1 ? "Остава" : "Остават"} {e.remaining} от{" "}
            {e.total}
          </b>
        )}
        <StockNotice event={e} />
        <Schedule event={e} />
        {host && expiredDraft && (
          <p>
            Баницата остана неподнесена. Можеш да прегледаш черновата, но вече
            не можеш да я променяш.
          </p>
        )}
      </div>
      <div className="row">
        {!e.read_only && (
          <Link className="btn secondary" to={"/events/" + e.id + "/manage"}>
            <Settings2 />
            Управление
          </Link>
        )}
        {(e.status !== "draft" || e.read_only) && (
          <Link
            className="btn"
            to={"/events/" + e.id + (host && expiredDraft ? "/manage" : "")}
          >
            {e.status === "closed" ? "Виж късметите" : "Отвори"}
            <ArrowRight />
          </Link>
        )}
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
  const counts = <GroupCounts base={"/groups/" + e.group_id} events={[e]} />;
  if (e.read_only)
    return (
      <>
        <PastEvent event={e} embedded />
        {counts}
      </>
    );
  const served = e.status === "open" || e.status === "scheduled";
  const base = "/events/" + eventId;
  return (
    <>
      <div className="row spread">
        <div className="row">
          <span className={"status-tag " + e.status}>{labels[e.status]}</span>
          <Schedule event={e} />
        </div>
        {served && (
          <Link className="btn secondary" to={base + "/manage"}>
            <Settings2 />
            Управление
          </Link>
        )}
      </div>
      {served ? (
        <div className="columns">
          <Draw key={base} base={base} />
          <div className="stack">
            {counts}
            <AddFortunes event={e} />
            <Proposals event={e} />
          </div>
        </div>
      ) : (
        <ManagementBody event={e} userId={userId} />
      )}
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
  const [step, show] = useState<"choice" | "write" | "builtin">();
  const close = () => show(undefined);
  const review = e.writer_mode === "review" && !e.is_owner;
  const base = "/events/" + e.id;
  const fill = useAction(
    (count: number) =>
      api(base + "/fill-builtin", "POST", {
        expected_version: e.version,
        count,
      }),
    close,
  );
  if (
    !e.can_write ||
    e.count >= 200 ||
    !["collecting", "ready", "open", "scheduled"].includes(e.status)
  )
    return null;
  return (
    <>
      <button onClick={() => show(review ? "write" : "choice")}>
        <Plus />
        {review ? "Предложи късмет" : "Добави късмети"}
      </button>
      {step && (
        <Modal
          title={
            step === "write"
              ? "Нов късмет"
              : step === "builtin"
                ? "От каталога"
                : "Добави късмети"
          }
          onClose={close}
        >
          {step === "choice" && !review && (
            <div className="stack">
              <button onClick={() => show("write")}>
                <PencilLine />
                Напиши късмет
              </button>
              <button
                className="secondary"
                onClick={() => {
                  fill.reset();
                  show("builtin");
                }}
              >
                От каталога
              </button>
            </div>
          )}
          {step === "write" && (
            <Editor
              key={e.audio_mode}
              base={base}
              withAudio={e.audio_mode === "required"}
              onDone={close}
              review={review}
            />
          )}
          {review && step !== "write" && (
            <button onClick={() => show("write")}>Предложи късмет</button>
          )}
          {step === "builtin" && !review && (
            <form
              className="stack"
              onSubmit={(ev) => {
                ev.preventDefault();
                fill.mutate(
                  Number(new FormData(ev.currentTarget).get("count")),
                );
              }}
            >
              <p>Ще изберем случайни късмети без повторения.</p>
              <label>
                Брой от каталога
                <input
                  required
                  name="count"
                  type="number"
                  min={1}
                  max={200 - e.count}
                  defaultValue={1}
                />
              </label>
              <Feedback error={fill.error} />
              <button disabled={fill.isPending}>Добави от каталога</button>
            </form>
          )}
        </Modal>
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
}: {
  review?: boolean;
  base: string;
  item?: Fortune;
  onDone?: () => void;
  withAudio: boolean;
}) {
  const [display, set] = useState(item?.display_text ?? "");
  const [spoken, say] = useState(
    item && item.spoken_text !== item.display_text ? item.spoken_text : "",
  );
  const save = useAction(
    () =>
      api(
        base + "/fortunes" + (item ? "/" + item.id : ""),
        item ? "PATCH" : "POST",
        {
          display_text: display,
          expected_audio_mode: withAudio ? "required" : "text_only",
          spoken_text: withAudio ? spoken.trim() || undefined : undefined,
          content_version: item?.content_version,
        },
      ),
    () => {
      set("");
      say("");
      onDone?.();
    },
  );
  return (
    <form
      className="stack"
      onSubmit={(e) => {
        e.preventDefault();
        save.mutate(undefined);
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
      {withAudio && (
        <label>
          Текст за прочит (по избор)
          <textarea
            maxLength={400}
            value={spoken}
            onChange={(e) => say(e.target.value)}
          />
        </label>
      )}
      {withAudio && <AudioNotice />}
      <p>
        {review
          ? "Късметът ще влезе в баницата след одобрение."
          : "Под късмета ще пише твоето @име."}
      </p>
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
    </form>
  );
}
function Writings({
  event: e,
  userId,
}: {
  event: Management | Mine;
  userId?: string;
}) {
  const base = "/events/" + e.id;
  const recordings = usePreparation(
    base,
    !!userId && e.audio_mode === "required" && e.status !== "collecting",
    ["preparing", "scheduled", "open"].includes(e.status),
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
    <section className="card stack">
      <h2>{userId && e.is_owner ? "Всички късмети" : "Моите текстове"}</h2>
      <Feedback error={remove.error || recordings.error} />
      {recordings.data && (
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
      {e.fortunes.map((f) => (
        <div key={f.id} className="entry">
          <p>{f.display_text}</p>
          {f.display_text !== f.spoken_text && (
            <p>За прочит · {f.spoken_text}</p>
          )}
          <b>
            От{" "}
            {f.source === "builtin"
              ? "FortuneBite"
              : f.author_username
                ? "@" + f.author_username
                : "гост"}
          </b>
          {recordings.data?.items
            .filter((item) => item.fortune_id === f.id)
            .map((item) => (
              <Recording key={item.fortune_id} item={item} base={base} />
            ))}
          {e.status === "collecting" && (userId || e.can_write) && (
            <div className="row">
              {e.can_write &&
                (e.is_owner || e.writer_mode === "all") &&
                (!userId || f.author_id === userId) && (
                  <button className="quiet" onClick={() => set(f)}>
                    Редактирай
                  </button>
                )}
              <button
                className="quiet"
                disabled={remove.isPending}
                onClick={() => {
                  if (confirm("Да премахна ли късмета?")) remove.mutate(f);
                }}
              >
                Премахни
              </button>
            </div>
          )}
        </div>
      ))}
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
function Controls({ event: e }: { event: Management }) {
  const base = "/events/" + e.id;
  const action = useAction(({ path, body }: { path: string; body?: object }) =>
    api(base + "/" + path, "POST", { expected_version: e.version, ...body }),
  );
  const published = e.status === "open" || e.status === "scheduled";
  const [permissions, showPermissions] = useState(false);
  const suggested = Math.min(e.member_count, 200) - e.count;
  const review = e.writer_mode === "review" && !e.is_owner;
  return (
    <section className="card stack">
      {published ? (
        <>
          <h2>
            {e.remaining === 1 ? "Остава" : "Остават"} {e.remaining} от{" "}
            {e.total}
          </h2>
          <StockNotice event={e} />
        </>
      ) : (
        <Counter event={e} />
      )}
      {e.status === "open" || e.status === "closed" ? (
        <p>
          Опитаха баницата · {e.drawn_count} от {e.member_count}
        </p>
      ) : (
        <p>На трапезата · {e.member_count}</p>
      )}
      {e.status !== "closed" && (
        <>
          {e.is_owner && (
            <button className="secondary" onClick={() => showPermissions(true)}>
              <Settings2 />
              {e.writer_mode === "review"
                ? "С моето одобрение"
                : "Свободно добавяне"}
            </button>
          )}
          {permissions && e.is_owner && (
            <ChangeWriters event={e} close={() => showPermissions(false)} />
          )}
          <AddFortunes event={e} />
        </>
      )}
      <Feedback error={action.error} busy={action.isPending} />
      <fieldset disabled={action.isPending} className="stack">
        {e.status === "collecting" && (
          <>
            {suggested > 0 && e.can_write && !review && (
              <>
                <p>
                  {e.member_count > 200
                    ? "Една баница побира до 200 късмета."
                    : "Допълни баницата, за да има по парче за всеки."}
                </p>
                <button
                  className="secondary"
                  onClick={() =>
                    action.mutate({
                      path: "fill-builtin",
                      body: { count: suggested },
                    })
                  }
                >
                  Добави {suggested} от каталога
                </button>
              </>
            )}
            {e.audio_mode === "required" && <AudioNotice />}
            <p>
              {e.count
                ? "След тази стъпка няма да можеш да редактираш късметите. Можеш да добавяш нови и по-късно."
                : "За да подготвиш баницата, трябва да има поне един късмет."}
            </p>
            <button
              disabled={!e.count}
              onClick={() => action.mutate({ path: "prepare" })}
            >
              Подготви баницата
            </button>
          </>
        )}
        {e.status === "preparing" && (
          <button
            className="secondary"
            onClick={() => {
              if (
                confirm(
                  "Да спра ли озвучаването? Късметите ще останат само като текст.",
                )
              )
                action.mutate({ path: "text-only" });
            }}
          >
            Продължи само с текст
          </button>
        )}
        {e.status === "ready" && (
          <>
            <button onClick={() => action.mutate({ path: "publish" })}>
              Поднеси сега
            </button>
          </>
        )}
        {["ready", "preparing"].includes(e.status) && (
          <button
            className="secondary"
            onClick={() => {
              if (confirm("Да отключа ли текстовете и да спра подготовката?"))
                action.mutate({ path: "collect", body: { confirm: true } });
            }}
          >
            Отключи късметите
          </button>
        )}
        {["collecting", "ready", "preparing"].includes(e.status) && (
          <button
            className="quiet"
            onClick={() => {
              if (
                confirm(
                  "Да върна ли баницата в чернова и да спра подготовката?",
                )
              )
                action.mutate({
                  path: "collect",
                  body: { confirm: true, draft: true },
                });
            }}
          >
            Върни в чернова
          </button>
        )}
        {e.has_legacy && ["scheduled", "open", "closed"].includes(e.status) && (
          <Link className="btn" to={base}>
            Към баницата
          </Link>
        )}
        {["scheduled", "open"].includes(e.status) && (
          <button
            className="secondary"
            onClick={() => {
              const warning =
                e.audio_mode === "required"
                  ? " Записите ще бъдат изтрити."
                  : "";
              if (
                confirm(
                  `Да прибера ли „${e.title}“ за всички? ${e.remaining === 1 ? "Остава 1 готово парче" : "Готови парчета за вземане — " + e.remaining}. След това никой няма да може да взема парчета.` +
                    warning,
                )
              )
                action.mutate({ path: "close" });
            }}
          >
            Прибери баницата
          </button>
        )}
      </fieldset>
    </section>
  );
}
function Heading({ event: e }: { event: Celebration }) {
  return (
    <>
      <Back to={"/groups/" + e.group_id}>Към трапезата</Back>
      <div className="row spread">
        <h1>{e.title}</h1>
        <span className="badge">
          {e.status === "open" && !e.remaining
            ? "Няма готови парчета"
            : e.read_only && e.status !== "closed"
              ? "Срокът изтече"
              : labels[e.status]}
        </span>
      </div>
      <Schedule event={e} />
    </>
  );
}
export function Manage({ userId }: { userId: string }) {
  const { data: e, error } = useData<Management>(
    "/events/" + useParams().eventId + "/manage",
    4000,
  );
  if (!e || error) return <Feedback busy={!error} error={error} />;
  if (e.read_only) return <PastEvent event={e} />;
  return (
    <>
      <Heading event={e} />
      <ManagementBody event={e} userId={userId} />
    </>
  );
}

function ManagementBody({
  event: e,
  userId,
}: {
  event: Management;
  userId: string;
}) {
  return (
    <>
      {e.status === "draft" ? (
        <Suspense fallback={<Feedback busy />}>
          <Draft key={e.version} event={e} />
          <DraftCleanup key={"cleanup-" + e.version} event={e} />
        </Suspense>
      ) : (
        <div className="columns">
          <div className="stack">
            <Proposals event={e} />
            <Controls event={e} />
          </div>
          <Writings key={e.status} event={e} userId={userId} />
        </div>
      )}
    </>
  );
}
export function EventPage() {
  const base = "/events/" + useParams().eventId;
  const { data: e, error } = useData<Mine>(base + "/contributions/me", 5000);
  if (!e || error) return <Feedback busy={!error} error={error} />;
  if (!e.has_legacy) return <Navigate to={"/groups/" + e.group_id} replace />;
  if (e.read_only) return <PastEvent event={e} />;
  return (
    <>
      <Heading event={e} />
      {e.can_manage && (
        <Link className="btn secondary self-start" to={base + "/manage"}>
          <Settings2 />
          Управление
        </Link>
      )}
      {e.status === "collecting" && (
        <section className="card stack">
          <Counter event={e} />
          <p>Щом поднесем баницата, всеки може да си вземе парче.</p>
        </section>
      )}
      {["preparing", "ready"].includes(e.status) && (
        <p className="card" role="status">
          {e.status === "preparing"
            ? "Скоро ще можеш да чуеш своя късмет."
            : "Баницата е готова за поднасяне."}
        </p>
      )}
      {["scheduled", "open"].includes(e.status) && (
        <Draw key={base} base={base} />
      )}
      {e.can_add && <AddFortunes event={e} />}
      {e.status !== "draft" && <Proposals event={e} />}
      {e.fortunes.length > 0 && e.status === "collecting" && (
        <Writings event={e} />
      )}
    </>
  );
}

import type { components } from "./api/generated/types";
import { AudioNotice, usePreparation, Recording } from "./Voice";
import { Draw } from "./Draw";
import { lazy, Suspense, useState } from "react";
import { Link, useNavigate, useParams } from "react-router-dom";
import { Pastry } from "./GroupSummary";
import {
  Plus,
  PencilLine,
  Settings2,
  CalendarDays,
  ArrowRight,
} from "lucide-react";
import { api, useAction, useData } from "./api";
import { Back, Feedback, Modal } from "./ui";
import { modes } from "./Defaults";

const Draft = lazy(() => import("./Draft"));

const labels = {
  draft: "Чернова",
  collecting: "Събиране на късмети",
  preparing: "Подготовка на записи",
  ready: "Готов за публикуване",
  scheduled: "Насрочен",
  open: "Баницата е на масата!",
  closed: "Приключил",
};
export type Celebration = components["schemas"]["Event"];
type Fortune = components["schemas"]["Fortune"];
export type Management = components["schemas"]["Management"];
type Mine = components["schemas"]["Contributions"];
function Schedule({ event: e }: { event: Celebration }) {
  const format = (iso: string) =>
    new Date(iso).toLocaleString("bg-BG", {
      dateStyle: "medium",
      timeStyle: "short",
      timeZone: e.timezone,
    });
  return (
    <>
      {(e.starts_at || e.ends_at) && (
        <p>
          {e.starts_at && "От " + format(e.starts_at) + " "}
          {e.ends_at && "до " + format(e.ends_at)} · {e.timezone}
        </p>
      )}
    </>
  );
}
export function EventList({ base, host }: { base: string; host: boolean }) {
  const events = useData<Celebration[]>(base + "/events", 5000);
  return (
    <>
      <div className="row spread mt-5">
        <h2 className="section-title">
          <CalendarDays />
          Поводи
        </h2>
        {host && (
          <Link className="btn secondary" to={base + "/events/new"}>
            <Plus />
            Нов повод
          </Link>
        )}
      </div>
      <Feedback error={events.error} busy={events.isPending} />
      {events.data?.length === 0 && <p>Все още няма поводи.</p>}
      {events.data?.map((e) => (
        <article key={e.id} className="card event-card">
          {(e.status === "open" || e.status === "scheduled") && (
            <Pastry total={e.total} remaining={e.remaining} />
          )}
          <div className="event-details">
            <span className={"status-tag " + e.status}>
              {e.status === "open" && !e.remaining
                ? "Останаха само трохи!"
                : labels[e.status]}
            </span>
            <h3>{e.title}</h3>
            {(e.status === "open" || e.status === "scheduled") && (
              <b>
                {e.remaining === 1 ? "Остава" : "Остават"} {e.remaining} от{" "}
                {e.total}
              </b>
            )}
            <Schedule event={e} />
          </div>
          <div className="row">
            {host && (
              <Link
                className="btn secondary"
                to={"/events/" + e.id + "/manage"}
              >
                <Settings2 />
                Управление
              </Link>
            )}
            {(e.status === "collecting" ||
              (e.is_participant &&
                ["open", "scheduled", "closed"].includes(e.status))) && (
              <Link className="btn" to={"/events/" + e.id}>
                Отвори
                <ArrowRight />
              </Link>
            )}
          </div>
        </article>
      ))}
    </>
  );
}
export function NewEvent() {
  const base = "/groups/" + useParams().groupId;
  const nav = useNavigate();
  const create = useAction(
    (title: string) => api<Celebration>(base + "/events", "POST", { title }),
    (r) => nav("/events/" + r.id + "/manage", { replace: true }),
  );
  return (
    <>
      <Back to={base}>Група</Back>
      <h1>Нов повод</h1>
      <form
        className="card stack narrow"
        onSubmit={(e) => {
          e.preventDefault();
          create.mutate(String(new FormData(e.currentTarget).get("title")));
        }}
      >
        <label>
          Заглавие
          <input required maxLength={100} name="title" />
        </label>
        <Feedback error={create.error} />
        <button disabled={create.isPending}>Създай чернова</button>
      </form>
    </>
  );
}
function Counter({ event: e }: { event: Celebration }) {
  return (
    <div className="stack">
      <div className="row spread">
        <b aria-live="polite">
          {e.count} от {e.target_count}
        </b>
        <span>{modes[e.source_mode]}</span>
      </div>
      <progress
        aria-label="Попълнени късмети"
        className="w-full"
        value={e.count}
        max={e.target_count}
      />
    </div>
  );
}
function Editor({
  base,
  item,
  onDone,
  withAudio,
}: {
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
          spoken_text: spoken.trim() || undefined,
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
      <label>
        Текст за прочит (по избор)
        <textarea
          maxLength={400}
          value={spoken}
          onChange={(e) => say(e.target.value)}
        />
      </label>
      {withAudio && <AudioNotice />}
      <p>Получателят ще види потребителското ти име.</p>
      <Feedback
        error={save.error}
        success={save.isSuccess ? "Късметът е записан." : ""}
      />
      <button disabled={save.isPending || !display.trim()}>
        {item ? "Запази промените" : "Добави късмет"}
      </button>
    </form>
  );
}
function Writings({ event: e, userId }: { event: Management; userId: string }) {
  const base = "/events/" + e.id;
  const recordings = usePreparation(
    base,
    e.audio_mode === "required" && e.status !== "collecting",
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
      <h2>Всички късмети</h2>
      <Feedback error={remove.error || recordings.error} />
      {recordings.data && (
        <p role="status">
          Готови {recordings.data.ready} от {recordings.data.total} записа ·
          Неуспешни {recordings.data.failed}
        </p>
      )}
      {!e.fortunes.length && <p>Все още няма текстове.</p>}
      {e.fortunes.map((f) => (
        <div key={f.id} className="entry">
          <p>{f.display_text}</p>
          {f.display_text !== f.spoken_text && (
            <p>За прочит · {f.spoken_text}</p>
          )}
          <b>
            От {f.author_username ? "@" + f.author_username : "FortuneBite"}
          </b>
          {recordings.data?.items
            .filter((item) => item.fortune_id === f.id)
            .map((item) => (
              <Recording key={item.fortune_id} item={item} base={base} />
            ))}
          {e.status === "collecting" && (
            <div className="row">
              {f.author_id === userId && (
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
  const left = e.target_count - e.count;
  const published = e.status === "open" || e.status === "scheduled";
  const [adding, setAdding] = useState(false);
  const canWrite = published
    ? e.total < 200
    : e.status === "collecting" && left > 0 && e.source_mode !== "builtin";
  return (
    <section className="card stack">
      {published ? (
        <div className="row spread">
          <h2>
            {e.remaining === 1 ? "Остава" : "Остават"} {e.remaining} от{" "}
            {e.total}
          </h2>
        </div>
      ) : (
        <Counter event={e} />
      )}
      <p>
        Опитаха {e.drawn_count} от {e.participant_ids.length}
      </p>
      {canWrite && (
        <button onClick={() => setAdding(true)}>
          <PencilLine />
          Напиши късмет
        </button>
      )}
      {adding && canWrite && (
        <Modal title="Нов късмет" onClose={() => setAdding(false)}>
          <Editor
            withAudio={e.audio_mode === "required"}
            base={base}
            onDone={() => setAdding(false)}
          />
        </Modal>
      )}
      {published && e.total === 200 && (
        <p>Достигнат е лимитът от 200 късмета.</p>
      )}
      {published && canWrite && e.source_mode !== "manual" && (
        <form
          className="stack"
          onSubmit={(ev) => {
            ev.preventDefault();
            action.mutate({
              path: "fill-builtin",
              body: {
                count: Number(new FormData(ev.currentTarget).get("count")),
              },
            });
          }}
        >
          <label>
            Брой от каталога
            <input
              name="count"
              required
              type="number"
              min={1}
              max={200 - e.total}
              defaultValue={1}
            />
          </label>
          <button className="secondary" disabled={action.isPending}>
            Добави от каталога
          </button>
        </form>
      )}
      {published && canWrite && e.audio_mode === "required" && (
        <p>Новите късмети ще са достъпни, когато записите им са готови.</p>
      )}
      <Feedback error={action.error} busy={action.isPending} />
      <fieldset disabled={action.isPending} className="stack">
        {e.status === "collecting" && (
          <>
            {left > 0 && (
              <>
                <p>Свободни места · {left}</p>
                {e.source_mode !== "manual" && (
                  <button
                    className="secondary"
                    onClick={() => action.mutate({ path: "fill-builtin" })}
                  >
                    {e.source_mode === "mixed"
                      ? "Допълни от каталога"
                      : "Попълни от каталога"}
                  </button>
                )}
              </>
            )}
            {e.audio_mode === "required" && <AudioNotice />}
            <button
              disabled={left > 0}
              onClick={() => action.mutate({ path: "prepare" })}
            >
              Заключи и подготви
            </button>
          </>
        )}
        {e.status === "ready" && (
          <>
            <button
              onClick={() =>
                action.mutate({ path: "publish", body: { mode: "now" } })
              }
            >
              Публикувай сега
            </button>
            {e.starts_at && (
              <button
                className="secondary"
                onClick={() =>
                  action.mutate({
                    path: "publish",
                    body: { mode: "scheduled" },
                  })
                }
              >
                Насрочи
              </button>
            )}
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
            Отвори отново
          </button>
        )}
        {["collecting", "ready", "preparing"].includes(e.status) && (
          <button
            className="quiet"
            onClick={() => {
              if (
                confirm("Да върна ли повода в чернова и да спра подготовката?")
              )
                action.mutate({
                  path: "collect",
                  body: { confirm: true, draft: true },
                });
            }}
          >
            Промени настройките
          </button>
        )}
        {["scheduled", "open", "closed"].includes(e.status) &&
          e.is_participant && (
            <Link className="btn" to={base}>
              Моят късмет
            </Link>
          )}
        {["scheduled", "open"].includes(e.status) && (
          <button
            className="secondary"
            onClick={() => {
              if (confirm("Да прибера ли баницата за всички?"))
                action.mutate({ path: "close" });
            }}
          >
            Приключи
          </button>
        )}
      </fieldset>
    </section>
  );
}
function Heading({ event: e }: { event: Celebration }) {
  return (
    <>
      <Back to={"/groups/" + e.group_id}>Към групата</Back>
      <div className="row spread">
        <h1>{e.title}</h1>
        <span className="badge">
          {e.status === "open" && !e.remaining
            ? "Тавата е празна"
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
  return (
    <>
      <Heading event={e} />
      {e.status === "draft" ? (
        <Suspense fallback={<Feedback busy />}>
          <Draft key={e.version} event={e} />
        </Suspense>
      ) : (
        <div className="columns">
          <Controls event={e} />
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
  return (
    <>
      <Heading event={e} />
      {!e.is_participant && <p>За този повод още нямаш място на масата.</p>}
      {e.can_manage && (
        <Link className="btn secondary self-start" to={base + "/manage"}>
          <Settings2 />
          Управление
        </Link>
      )}
      {e.status === "collecting" && (
        <section className="card stack">
          <Counter event={e} />
          <p>
            Късметите се подготвят. Когато дойде време за баницата, избраните
            участници ще могат да си вземат парче.
          </p>
        </section>
      )}
      {e.is_participant &&
        ["scheduled", "open", "closed"].includes(e.status) && (
          <Draw key={base} base={base} />
        )}
    </>
  );
}

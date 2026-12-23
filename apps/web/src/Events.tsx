import { usePreparation, Recording } from "./Voice";
import { Draw } from "./Draw";
import { useState } from "react";
import { Link, useNavigate, useParams } from "react-router-dom";
import { Plus } from "lucide-react";
import { api, useAction, useData } from "./api";
import { Back, Feedback, Modal } from "./ui";
import { Defaults, modes } from "./Defaults";
import type { Member } from "./Groups";
import { instant, local } from "./time";

const labels = {
  draft: "Чернова",
  collecting: "Събиране на късмети",
  preparing: "Подготовка на записи",
  ready: "Готов за публикуване",
  scheduled: "Насрочен",
  open: "Тегленето е отворено",
  closed: "Приключил",
};
type Celebration = {
  id: string;
  title: string;
  group_id: string;
  version: number;
  status: keyof typeof labels;
  target_count: number;
  source_mode: keyof typeof modes;
  voice_id: string;
  timezone: string;
  starts_at: string | null;
  ends_at: string | null;
  audio_mode: "required" | "text_only";
  is_participant: boolean;
  count: number;
};
type Fortune = {
  id: string;
  content_version: number;
  display_text: string;
  spoken_text: string;
  author_username: string | null;
};
type Management = Celebration & {
  participant_ids: string[];
  fortunes: Fortune[];
  drawn_count: number;
};
type Mine = Celebration & { fortunes: Fortune[]; can_add: boolean };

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
  const events = useData<Celebration[]>(base + "/events", 10000);
  return (
    <>
      <div className="row spread mt-5">
        <h2>Празници</h2>
        {host && (
          <Link className="btn secondary" to={base + "/events/new"}>
            <Plus />
            Нов празник
          </Link>
        )}
      </div>
      <Feedback error={events.error} busy={events.isPending} />
      {events.data?.length === 0 && <p>Все още няма празници.</p>}
      {events.data?.map((e) => (
        <article key={e.id} className="card row spread">
          <div className="stack">
            <h3>{e.title}</h3>
            <span>{labels[e.status]}</span>
            <Schedule event={e} />
          </div>
          <div className="row">
            {host && (
              <Link
                className="btn secondary"
                to={"/events/" + e.id + "/manage"}
              >
                Управление
              </Link>
            )}
            {(e.status === "collecting" ||
              (e.is_participant &&
                ["open", "scheduled", "closed"].includes(e.status))) && (
              <Link className="btn" to={"/events/" + e.id}>
                Отвори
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
      <h1>Нов празник</h1>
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
function Draft({ event: e }: { event: Management }) {
  const members = useData<Member[]>("/groups/" + e.group_id + "/members");
  const [selected, set] = useState(e.participant_ids);
  const save = useAction(async (f: FormData) => {
    const zone = String(f.get("timezone"));
    const collect = f.has("collect");
    f.delete("collect");
    const draft = await api<Celebration>("/events/" + e.id, "PATCH", {
      ...Object.fromEntries(f),
      target_count: Number(f.get("target_count")),
      starts_at: instant(String(f.get("starts_at")), zone),
      ends_at: instant(String(f.get("ends_at")), zone),
      participant_ids: selected,
      expected_version: e.version,
    });
    if (collect)
      await api("/events/" + e.id + "/collect", "POST", {
        expected_version: draft.version,
      });
  });
  return (
    <form
      className="columns"
      onSubmit={(ev) => {
        ev.preventDefault();
        save.mutate(
          new FormData(
            ev.currentTarget,
            (ev.nativeEvent as SubmitEvent).submitter,
          ),
        );
      }}
    >
      <div className="card stack">
        <h2>Настройки</h2>
        <label>
          Заглавие
          <input name="title" defaultValue={e.title} required maxLength={100} />
        </label>
        <Defaults
          count={e.target_count}
          mode={e.source_mode}
          voice={e.voice_id}
        />
        <label>
          Звук
          <select name="audio_mode" defaultValue={e.audio_mode}>
            <option value="required">Със запис</option>
            <option value="text_only">Само текст</option>
          </select>
        </label>
        <label>
          Часова зона
          <input
            name="timezone"
            list="zones"
            defaultValue={e.timezone}
            required
          />
        </label>
        <datalist id="zones">
          {Intl.supportedValuesOf("timeZone").map((z) => (
            <option key={z}>{z}</option>
          ))}
        </datalist>
        <label>
          Начало при насрочване
          <input
            name="starts_at"
            type="datetime-local"
            defaultValue={local(e.starts_at, e.timezone)}
          />
        </label>
        <label>
          Край на тегленето
          <input
            name="ends_at"
            type="datetime-local"
            required
            defaultValue={local(e.ends_at, e.timezone)}
          />
        </label>
      </div>
      <div className="card stack">
        <h2>Участници · {selected.length}</h2>
        <p>
          Всеки член може да пише при отворено събиране в смесен или авторски
          режим. Само избраните участници ще теглят.
        </p>
        <Feedback busy={members.isPending} error={members.error} />
        <button
          className="secondary"
          type="button"
          onClick={() => set(members.data?.map((m) => m.id) ?? [])}
        >
          Избери всички
        </button>
        {members.data?.map((m) => (
          <label className="row min-h-11" key={m.id}>
            <input
              type="checkbox"
              checked={selected.includes(m.id)}
              onChange={(ev) =>
                set(
                  ev.target.checked
                    ? [...selected, m.id]
                    : selected.filter((id) => id !== m.id),
                )
              }
            />
            @{m.username}
          </label>
        ))}
        <Feedback
          error={save.error}
          success={save.isSuccess ? "Черновата е запазена." : ""}
        />
        <button className="secondary" disabled={save.isPending}>
          Запази чернова
        </button>
        <button
          name="collect"
          value="yes"
          disabled={!selected.length || save.isPending}
        >
          Отвори събирането
        </button>
      </div>
    </form>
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
  disabled,
}: {
  base: string;
  item?: Fortune;
  onDone?: () => void;
  disabled?: boolean;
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
      <p>
        Домакинът вижда текста и автора. Получателят ще види потребителското ти
        име.
      </p>
      <Feedback
        error={save.error}
        success={save.isSuccess ? "Късметът е записан." : ""}
      />
      <button disabled={disabled || save.isPending || !display.trim()}>
        {item ? "Запази промените" : "Добави късмет"}
      </button>
    </form>
  );
}
function Writings({
  event: e,
  personal = false,
}: {
  event: Management | Mine;
  personal?: boolean;
}) {
  const base = "/events/" + e.id;
  const recordings = usePreparation(
    base,
    !personal && e.audio_mode === "required" && e.status !== "collecting",
    e.status === "preparing",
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
      <h2>{personal ? "Моите текстове" : "Всички късмети"}</h2>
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
              {personal && (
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
          <Editor base={base} item={edit} onDone={() => set(undefined)} />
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
  const reserve = e.target_count - e.participant_ids.length;
  return (
    <section className="card stack">
      <Counter event={e} />
      <p>
        Изтеглили {e.drawn_count} от {e.participant_ids.length}
      </p>
      {reserve > 0 && (
        <p>
          Ако всички изтеглят, ще{" "}
          {reserve === 1
            ? "остане 1 късмет"
            : "останат " + reserve + " късмета"}
          .
        </p>
      )}
      <Feedback error={action.error} busy={action.isPending} />
      <fieldset disabled={action.isPending} className="stack">
        {e.status === "collecting" && (
          <>
            {e.source_mode !== "builtin" && (
              <Link className="btn secondary" to={base}>
                Моите текстове
              </Link>
            )}
            {left > 0 && (
              <>
                <p>Свободни места · {left}</p>
                {e.source_mode !== "manual" && (
                  <button
                    onClick={() => action.mutate({ path: "fill-builtin" })}
                  >
                    {e.source_mode === "mixed"
                      ? "Допълни от каталога"
                      : "Попълни от каталога"}
                  </button>
                )}
              </>
            )}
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
                confirm(
                  "Да върна ли празника в чернова и да спра подготовката?",
                )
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
              if (confirm("Да приключа ли тегленето за всички?"))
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
        <span className="badge">{labels[e.status]}</span>
      </div>
      <Schedule event={e} />
    </>
  );
}
export function Manage() {
  const { data: e, error } = useData<Management>(
    "/events/" + useParams().eventId + "/manage",
    4000,
  );
  if (!e || error) return <Feedback busy={!error} error={error} />;
  return (
    <>
      <Heading event={e} />
      {e.status === "draft" ? (
        <Draft key={e.version} event={e} />
      ) : (
        <div className="columns">
          <Controls event={e} />
          <Writings event={e} />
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
      {!e.is_participant && <p>Не си включен в тегленето за този празник.</p>}
      {e.status === "collecting" && (
        <div className="columns">
          <section className="card stack">
            <Counter event={e} />
            {!e.can_add && (
              <p>
                {e.source_mode === "builtin"
                  ? "Домакинът попълва от каталога."
                  : "Всички места са заети."}
              </p>
            )}
            {e.source_mode !== "builtin" && (
              <>
                <h2>Напиши късмет</h2>
                <Editor base={base} disabled={!e.can_add} />
              </>
            )}
          </section>
          {e.source_mode !== "builtin" && <Writings event={e} personal />}
        </div>
      )}
      {e.is_participant &&
        ["scheduled", "open", "closed"].includes(e.status) && (
          <Draw base={base} />
        )}{" "}
    </>
  );
}

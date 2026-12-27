import { useInitialFortunes } from "./InitialFortunes";
import { TableActions } from "./TableActions";
import { Person } from "./Avatar";
import type { components } from "./api/generated/types";
import { Options } from "./Defaults";
import { Deadline, Reading } from "./TableFields";
import { useWriters } from "./Writers";
import { EventList, TableBanitsa } from "./Events";
import { useState, useEffect } from "react";
import { lazy, Suspense } from "react";
import { Link, useNavigate, useParams } from "react-router-dom";
import {
  LogOut,
  Settings,
  UserPlus,
  Share2,
  Trash2,
  QrCode,
} from "lucide-react";
import { api, useData, useAction } from "./api";
import { Back, Clipboard, Feedback, Modal } from "./ui";

import { kinds, Role, GroupSummary } from "./GroupSummary";
const QRCodeSVG = lazy(() =>
  import("qrcode.react").then((m) => ({ default: m.QRCodeSVG })),
);
type ArchivedGroup = components["schemas"]["ArchivedGroup"];
type Group = components["schemas"]["Group"];
export type Member = components["schemas"]["Member"];
type Invite = components["schemas"]["Incoming"];
type Code = components["schemas"]["CodeInfo"];
type Joined = components["schemas"]["Joined"];
export const date = (s: string) =>
  new Date(s).toLocaleString("bg-BG", {
    dateStyle: "medium",
    timeStyle: "short",
  });
export function Dashboard() {
  const groups = useData<Group[]>("/groups", 10000);
  const archives = useData<ArchivedGroup[]>("/groups/archived");
  return (
    <>
      {(groups.data?.length ?? 0) > 1 && (
        <a className="sr-only focus:not-sr-only" href="#my-tables">
          Към моите трапези
        </a>
      )}
      <TableActions />
      <Feedback busy={groups.isPending} error={groups.error} />
      {!!groups.data?.length && (
        <section className="stack">
          <h2 id="my-tables" tabIndex={-1}>
            Моите трапези
          </h2>
          <div className="group-grid">
            {groups.data.map((g) => (
              <GroupSummary key={g.id} group={g} />
            ))}
          </div>
        </section>
      )}
      <Feedback error={archives.error} />
      {!!archives.data?.length && (
        <details className="card">
          <summary className="cursor-pointer font-bold">
            Стари трапези ({archives.data.length})
          </summary>
          {archives.data.map((group) => (
            <div className="entry row spread" key={group.id}>
              <span>
                {group.name} · {date(group.archived_at)}
              </span>
              <DeleteTable group={group} />
            </div>
          ))}
        </details>
      )}
    </>
  );
}

export function Inbox() {
  const inbox = useData<Invite[]>("/invitations");
  const nav = useNavigate();
  const answer = useAction(
    (path: string) => api<Joined | undefined>(path, "POST"),
    (r) => {
      if (r) nav("/groups/" + r.group_id);
    },
  );
  return (
    <>
      <Back to="/groups">Моите трапези</Back>
      <h1>Получени покани</h1>
      <Feedback busy={inbox.isPending} error={inbox.error || answer.error} />
      {!inbox.data?.length && inbox.data && <p>Нямаш нови покани.</p>}
      {inbox.data?.map((i) => (
        <article key={i.id} className="card stack">
          <h2>{i.group_name}</h2>
          <p>
            @{i.invited_by} те кани на трапезата. Поканата важи до{" "}
            {date(i.expires_at)}
          </p>
          <div className="intake-actions">
            <button
              disabled={answer.isPending}
              onClick={() => answer.mutate("/invitations/" + i.id + "/accept")}
            >
              Седни на трапезата
            </button>
            <button
              className="secondary"
              disabled={answer.isPending}
              onClick={() => answer.mutate("/invitations/" + i.id + "/decline")}
            >
              Откажи
            </button>
          </div>
        </article>
      ))}
    </>
  );
}
export function Join({
  invitation,
  clearInvitation,
}: {
  invitation: string;
  clearInvitation: (v: string) => void;
}) {
  const nav = useNavigate();
  const [code] = useState(invitation);
  useEffect(() => {
    clearInvitation("");
    if (location.hash) nav("/groups/join", { replace: true });
  }, [clearInvitation, nav]);
  const join = useAction(
    (code: string) => api<Joined>("/groups/join", "POST", { code }),
    (r) => nav("/groups/" + r.group_id),
  );
  return (
    <>
      <Back to="/groups">Моите трапези</Back>
      <h1>Седни на трапезата</h1>
      <form
        className="card stack narrow group-form"
        onSubmit={(e) => {
          e.preventDefault();
          join.mutate(String(new FormData(e.currentTarget).get("code")).trim());
        }}
      >
        <label>
          Код за трапезата
          <input
            name="code"
            required
            defaultValue={code}
            autoComplete="off"
            autoCapitalize="characters"
            spellCheck={false}
            placeholder="Въведи кода от поканата"
            maxLength={128}
          />
        </label>
        <Feedback error={join.error} />
        <button disabled={join.isPending}>Седни на трапезата</button>
      </form>
    </>
  );
}
function Issued({ code, close }: { code: string; close: () => void }) {
  const url = location.origin + "/groups/join#" + code;
  const [error, setError] = useState<Error>();
  async function share() {
    setError(undefined);
    try {
      await navigator.share({
        title: "FortuneBite",
        text: "Запазих ти място на трапезата във FortuneBite!",
        url,
      });
    } catch (e) {
      if (!(e instanceof DOMException && e.name === "AbortError"))
        setError(new Error("Не успяхме да споделим поканата. Копирай кода."));
    }
  }
  return (
    <Modal title="Код за трапезата" onClose={close}>
      <div className="stack">
        <p>Поканата е активна 24 часа.</p>
        <div className="row">
          <strong className="text-xl">{code}</strong>
          <Clipboard value={code} />
        </div>
        <Suspense
          fallback={
            <p
              role="status"
              className="self-center grid place-items-center w-40 h-40"
            >
              Подготвяме кода…
            </p>
          }
        >
          <QRCodeSVG
            className="self-center"
            value={url}
            size={160}
            marginSize={4}
            fgColor="#123b32"
            level="M"
            role="img"
            aria-label="QR код за трапезата"
          />
        </Suspense>
        {"share" in navigator && (
          <button className="secondary" onClick={share}>
            <Share2 />
            Сподели покана
          </button>
        )}
        <Feedback error={error} />
        <button onClick={close}>Готово</button>
      </div>
    </Modal>
  );
}
export type TableCode = { id: string; code: string };

export function SettingsForm({
  group: g,
  onCreated,
}: {
  group?: Group;
  onCreated?: (issued: TableCode) => void;
}) {
  const nav = useNavigate();
  const [withAudio, setWithAudio] = useState(true);
  const initial = useInitialFortunes(withAudio);
  const { rules, field } = useWriters({
    is_owner: true,
    writer_mode: "review",
  });
  const save = useAction(
    async ({
      form,
      fortunes,
    }: {
      form: FormData;
      fortunes: NonNullable<ReturnType<typeof initial.payload>>;
    }) => {
      const identity = {
        name: String(form.get("name")).trim(),
        kind: form.get("kind"),
      };
      if (g) {
        await api("/groups/" + g.id, "PATCH", identity);
        return;
      }
      const created = await api<components["schemas"]["NewGroup"]>(
        "/groups",
        "POST",
        {
          ...identity,
          ...rules,
          fortunes,
          ends_on: form.get("ends_on"),
          audio_mode: form.get("audio_mode"),
          default_voice_id: form.get("voice_id") ?? "lora",
        },
      );
      onCreated?.({ id: created.id, code: created.code });
      nav("/groups/" + created.id, { replace: true });
    },
  );
  return (
    <>
      {!g && (
        <>
          <Back to="/groups">Моите трапези</Back>
          <h1>Сложи трапеза</h1>
        </>
      )}
      <form
        className={"card stack group-form " + (g ? "narrow" : "table-setup")}
        onSubmit={(e) => {
          e.preventDefault();
          if (save.isPending) return;
          const fortunes = g ? [] : initial.payload();
          if (fortunes)
            save.mutate({ form: new FormData(e.currentTarget), fortunes });
        }}
      >
        {g && <h2>За трапезата</h2>}
        <fieldset disabled={save.isPending} className={g ? "stack" : "columns"}>
          <div className="stack">
            <label>
              Име на трапезата
              <input
                name="name"
                placeholder="Например Коледа у дома"
                required
                pattern=".*\S.*"
                maxLength={100}
                defaultValue={g?.name}
              />
            </label>
            <label>
              Кого ще поканиш?
              <select name="kind" defaultValue={g?.kind}>
                <Options items={kinds} />
              </select>
            </label>
            {!g && initial.field}
          </div>
          {!g && (
            <div className="stack">
              <Deadline />
              {field}
              <Reading onAudioChange={setWithAudio} />
            </div>
          )}
        </fieldset>
        <Feedback
          error={save.error}
          success={g && save.isSuccess ? "Промените са запазени." : ""}
        />
        <button disabled={save.isPending || initial.busy}>
          {g ? "Запази настройките" : "Сложи трапеза"}
        </button>
      </form>
    </>
  );
}

function Inviter({ base }: { base: string }) {
  const [visible, set] = useState(false);
  return (
    <>
      <button onClick={() => set(true)}>
        <UserPlus />
        Покани гости
      </button>
      {visible && (
        <Modal title="Покани гости" onClose={() => set(false)}>
          <div className="stack">
            <InviteByName path={base + "/invitations"} />
            <Codes base={base} />
          </div>
        </Modal>
      )}
    </>
  );
}

function InviteByName({ path }: { path: string }) {
  const list = useData<components["schemas"]["Outgoing"][]>(path);
  const [name, setName] = useState("");
  const send = useAction(
    (username: string) => api(path, "POST", { username }),
    () => setName(""),
  );
  const revoke = useAction(
    (id: string) => api(path + "/" + id, "DELETE"),
    () => send.reset(),
  );
  return (
    <form
      className="stack"
      onSubmit={(e) => {
        e.preventDefault();
        send.mutate(name.trim());
      }}
    >
      <label>
        Потребителско име
        <input
          name="username"
          required
          value={name}
          disabled={send.isPending}
          onChange={(ev) => {
            setName(ev.target.value);
            send.reset();
          }}
          pattern="@?[a-zA-Z]{3}[0-9]{4}"
          placeholder="@hrh...."
          autoComplete="off"
          autoCapitalize="none"
          spellCheck={false}
        />
      </label>
      <Feedback
        error={send.error || list.error || revoke.error}
        success={send.isSuccess ? "Поканата е изпратена." : ""}
      />
      <button disabled={send.isPending}>Изпрати покана</button>
      {!!list.data?.length && (
        <details>
          <summary className="cursor-pointer font-bold">
            Изпратени покани ({list.data.length})
          </summary>
          {list.data.map((i) => (
            <div className="row spread" key={i.id}>
              @{i.username}
              <button
                type="button"
                className="quiet"
                disabled={revoke.isPending}
                onClick={() => revoke.mutate(i.id)}
              >
                Оттегли
              </button>
            </div>
          ))}
        </details>
      )}
    </form>
  );
}

function Members({ base, host }: { base: string; host: boolean }) {
  const path = base + "/members";
  const members = useData<Member[]>(path);
  const remove = useAction((id: string) =>
    api(path + "/" + id, "PATCH", { action: "remove" }),
  );
  return (
    <section className="card stack">
      <h2>На трапезата</h2>
      <Feedback
        busy={members.isPending}
        error={members.error || remove.error}
      />
      {members.data?.map((m) => (
        <div className="entry table-member" key={m.id}>
          <Person person={m} />
          <Role role={m.role} label={m.role_label} />
          {host && m.role !== "owner" && (
            <button
              className="quiet"
              disabled={remove.isPending}
              onClick={() => {
                if (confirm("Да премахна ли @" + m.username + " от трапезата?"))
                  remove.mutate(m.id);
              }}
            >
              Премахни
            </button>
          )}
        </div>
      ))}
    </section>
  );
}

function Codes({ base }: { base: string }) {
  const path = base + "/codes";
  const create = useAction(() => api<{ code: string }>(path, "POST"));
  return (
    <section className="entry stack">
      <button
        className="secondary"
        disabled={create.isPending}
        onClick={() => create.mutate(undefined)}
      >
        <QrCode />
        Генерирай код
      </button>
      {create.data && (
        <Issued code={create.data.code} close={() => create.reset()} />
      )}
      <Feedback error={create.error} />
    </section>
  );
}

function ActiveCodes({ base, name }: { base: string; name: string }) {
  const path = base + "/codes";
  const codes = useData<Code[]>(path);
  const revoke = useAction((id: string) => api(path + "/" + id, "DELETE"));
  const active = codes.data?.filter(
    (c) => Date.parse(c.expires_at) > Date.now(),
  );
  if (!active?.length && !codes.error && !revoke.error) return null;
  return (
    <section className="card stack">
      <Feedback error={codes.error || revoke.error} />
      {!!active?.length && (
        <details>
          <summary className="cursor-pointer font-bold">
            Активни кодове ({active.length})
          </summary>
          {active.map((c) => (
            <div className="entry" key={c.id}>
              <div className="row spread">
                <span>
                  От @{c.created_by} · до {date(c.expires_at)}
                </span>
                <button
                  className="quiet"
                  disabled={revoke.isPending}
                  onClick={() => {
                    if (
                      confirm(
                        `Да отменя ли кода от @${c.created_by} за „${name}“? Никой няма да може да го използва отново.`,
                      )
                    )
                      revoke.mutate(c.id);
                  }}
                >
                  Отмени
                </button>
              </div>
            </div>
          ))}
        </details>
      )}
    </section>
  );
}

function DeleteTable({ group }: { group: Pick<Group, "id" | "name"> }) {
  const nav = useNavigate();
  const [open, setOpen] = useState(false);
  const remove = useAction(
    () => api("/groups/" + group.id, "DELETE"),
    () => {
      setOpen(false);
      nav("/groups", { replace: true });
    },
  );
  return (
    <>
      <button
        className="delete-table"
        onClick={() => {
          remove.reset();
          setOpen(true);
        }}
      >
        <Trash2 />
        Изтрий трапезата
      </button>
      {open && (
        <Modal
          title="Да изтрия ли трапезата?"
          onClose={() => {
            if (!remove.isPending) setOpen(false);
          }}
        >
          <div className="stack">
            <p>
              „{group.name}“ ще бъде изтрита за всички заедно с баницата и
              поканите. Това действие е необратимо.
            </p>
            <p>Всеки ще запази получените текстове в „Моите късмети“.</p>
            <Feedback error={remove.error} />
            <button
              className="delete-table"
              disabled={remove.isPending}
              onClick={() => remove.mutate(undefined)}
            >
              <Trash2 />
              Изтрий завинаги
            </button>
            <button
              className="secondary"
              disabled={remove.isPending}
              onClick={() => setOpen(false)}
            >
              Отказ
            </button>
          </div>
        </Modal>
      )}
    </>
  );
}

export function GroupPage({
  manage = false,
  userId,
  issued,
}: {
  manage?: boolean;
  userId: string;
  issued?: TableCode;
}) {
  const [showCode, setShowCode] = useState(false);
  const base = "/groups/" + useParams().groupId;
  const { data: g, error } = useData<Group>(base, 15000);
  if (!g || error)
    return (
      <>
        <Back to="/groups">Моите трапези</Back>
        <Feedback busy={!error} error={error} />
      </>
    );
  const host = g.role === "owner";
  if (manage)
    return (
      <>
        <Back to={base}>{g.name}</Back>
        <h1>Настройки на трапезата</h1>
        <div className="columns">
          <div className="stack">
            <SettingsForm group={g} />
            <ActiveCodes base={base} name={g.name} />
            {host && <DeleteTable group={g} />}
          </div>
          <div className="stack">
            <Members base={base} host={host} />
          </div>
        </div>
      </>
    );
  return (
    <>
      <Back to="/groups">Моите трапези</Back>
      <div className="page-title">
        <div>
          <h1>{g.name}</h1>
          <div className="row group-meta">
            <Role role={g.role} label={g.role_label} />
            <span>{kinds[g.kind]}</span>
          </div>
        </div>
        <div className="page-actions">
          <Inviter base={base} />
          {issued?.id === g.id && (
            <>
              <button
                type="button"
                className="secondary"
                onClick={() => setShowCode(true)}
              >
                <QrCode />
                Код за трапезата
              </button>
              {showCode && (
                <Issued code={issued.code} close={() => setShowCode(false)} />
              )}
            </>
          )}
          <Link className="btn secondary" to={base + "/manage"}>
            <Settings />
            Настройки
          </Link>
        </div>
      </div>
      {g.has_legacy ? (
        <EventList base={base} host={host} />
      ) : g.event_id ? (
        <TableBanitsa key={g.event_id} eventId={g.event_id} userId={userId} />
      ) : (
        <p>Трапезата е вдигната.</p>
      )}
      <LeaveTable key={base} base={base} name={g.name} host={host} />
    </>
  );
}

function LeaveTable({
  base,
  name,
  host,
}: {
  base: string;
  name: string;
  host: boolean;
}) {
  const nav = useNavigate();
  const [open, setOpen] = useState(false);
  const members = useData<Member[]>(base + "/members", undefined, host && open);
  const alone = host && members.data?.length === 1;
  const leave = useAction(
    () => api(base + "/membership", "DELETE"),
    () => nav("/groups", { replace: true }),
  );
  const close = () => {
    if (!leave.isPending) setOpen(false);
  };
  return (
    <>
      <button
        className="quiet self-start"
        onClick={() => {
          leave.reset();
          setOpen(true);
        }}
      >
        <LogOut /> Стани от трапезата
      </button>
      {open && (
        <Modal title="Да станеш ли от трапезата?" onClose={close}>
          <div className="stack">
            {host && (
              <Feedback busy={members.isPending} error={members.error} />
            )}
            {alone ? (
              <>
                <p>
                  На „{name}“ няма друг човек, който да поеме трапезата. Можеш
                  да поканиш гост или да я изтриеш.
                </p>
                <Link className="btn" to={base + "/manage"}>
                  Към настройките
                </Link>
              </>
            ) : (
              (!host || members.isSuccess) && (
                <>
                  {host && (
                    <p>
                      Случайно избран гост ще поеме „{name}“. Ако се върнеш, ще
                      си гост.
                    </p>
                  )}
                  <p>
                    Поканите и кодовете ти за „{name}“ ще спрат да важат. За да
                    се върнеш, ще ти трябва нов код или нова покана.
                  </p>
                  <Feedback error={leave.error} />
                  <button
                    disabled={leave.isPending}
                    onClick={() => leave.mutate(undefined)}
                  >
                    Стани от трапезата
                  </button>
                </>
              )
            )}
            <button
              className="secondary"
              disabled={leave.isPending}
              onClick={close}
            >
              Оставам
            </button>
          </div>
        </Modal>
      )}
    </>
  );
}

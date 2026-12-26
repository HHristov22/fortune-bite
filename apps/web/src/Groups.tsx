import { TableActions } from "./TableActions";
import { Person } from "./Avatar";
import type { components } from "./api/generated/types";
import { Options, Defaults } from "./Defaults";
import { EventList } from "./Events";
import { useState, useEffect } from "react";
import { lazy, Suspense } from "react";
import { Link, useNavigate, useParams } from "react-router-dom";
import {
  LogOut,
  Settings,
  UserPlus,
  Share2,
  Archive,
  Crown,
  RotateCcw,
} from "lucide-react";
import { api, useData, useAction } from "./api";
import { Back, Clipboard, Feedback, Modal } from "./ui";

import { kinds, Role, GroupSummary, GroupCounts } from "./GroupSummary";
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
  const restore = useAction((id: string) =>
    api("/groups/" + id + "/restore", "POST"),
  );
  return (
    <>
      {groups.data && <TableActions first={!groups.data.length} />}
      <Feedback busy={groups.isPending} error={groups.error} />
      {!!groups.data?.length && (
        <div className="group-grid">
          {groups.data.map((g) => (
            <GroupSummary key={g.id} group={g} />
          ))}
        </div>
      )}
      <Feedback error={archives.error || restore.error} />
      {!!archives.data?.length && (
        <details className="card">
          <summary className="cursor-pointer font-bold">
            Архивирани трапези ({archives.data.length})
          </summary>
          {archives.data.map((group) => (
            <div className="entry row spread" key={group.id}>
              <span>
                {group.name} · {date(group.archived_at)}
              </span>
              <button
                className="secondary"
                disabled={restore.isPending}
                onClick={() => restore.mutate(group.id)}
              >
                <RotateCcw />
                Възстанови
              </button>
            </div>
          ))}
        </details>
      )}
    </>
  );
}

export function Inbox() {
  const inbox = useData<Invite[]>("/invitations", 10000);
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
        <p>
          Копирай кода, преди да затвориш този прозорец. После можеш да създадеш
          нов в настройките.
        </p>
        <div className="row">
          <strong className="text-xl">{code}</strong>
          <Clipboard value={code} />
        </div>
        <Suspense fallback={<p>Подготвяме кода…</p>}>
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
        <p>Гостите могат да сканират кода с телефона си.</p>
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
export function SettingsForm({ group: g }: { group?: Group }) {
  const nav = useNavigate();
  const save = useAction((form: FormData) =>
    api<Group & { code?: string }>(
      g ? "/groups/" + g.id : "/groups",
      g ? "PATCH" : "POST",
      {
        name: form.get("name"),
        kind: form.get("kind"),
        default_voice_id: form.get("voice_id") ?? undefined,
      },
    ),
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
        className="card stack narrow group-form"
        onSubmit={(e) => {
          e.preventDefault();
          save.mutate(new FormData(e.currentTarget));
        }}
      >
        {g && <h2>За трапезата</h2>}
        <label>
          Име на трапезата
          <input
            name="name"
            placeholder="Например Коледа у дома"
            required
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
        <Defaults voice={g?.default_voice_id ?? "lora"} />
        <p>За всяка баница можеш да избереш друг глас.</p>
        <Feedback
          error={save.error}
          success={g && save.isSuccess ? "Промените са запазени." : ""}
        />
        <button disabled={save.isPending}>
          {g ? "Запази настройките" : "Сложи трапеза"}
        </button>
      </form>
      {save.data?.code && (
        <Issued
          code={save.data.code}
          close={() => nav("/groups/" + save.data?.id, { replace: true })}
        />
      )}
    </>
  );
}

function Inviter({ base }: { base: string }) {
  const [visible, set] = useState(false);
  const path = base + "/invitations";
  const list = useData<{ id: string; username: string }[]>(
    path,
    undefined,
    visible,
  );
  const send = useAction((username: string) => api(path, "POST", { username }));
  const revoke = useAction((id: string) => api(path + "/" + id, "DELETE"));
  return (
    <>
      <button
        onClick={() => {
          send.reset();
          set(true);
        }}
      >
        <UserPlus />
        Покани гости
      </button>
      {visible && (
        <Modal title="Покани гости" onClose={() => set(false)}>
          <form
            className="stack"
            onSubmit={(e) => {
              e.preventDefault();
              send.mutate(
                String(new FormData(e.currentTarget).get("username")).trim(),
              );
            }}
          >
            <label>
              Потребителско име
              <input
                name="username"
                required
                pattern="@?[a-zA-Z]{3}[0-9]{4}"
                placeholder="@hrh2212"
                autoComplete="off"
              />
            </label>
            <Feedback
              error={send.error || list.error || revoke.error}
              success={send.isSuccess ? "Поканата е изпратена." : ""}
            />
            <button disabled={send.isPending}>Изпрати покана</button>
            {list.data?.map((i) => (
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
          </form>
        </Modal>
      )}
    </>
  );
}
function Members({ base, owner }: { base: string; owner: boolean }) {
  const path = base + "/members";
  const members = useData<Member[]>(path);
  const change = useAction(({ id, action }: { id: string; action: string }) =>
    api(path + "/" + id, "PATCH", { action }),
  );
  return (
    <section className="card stack">
      <h2>Гости</h2>
      <Feedback
        busy={members.isPending}
        error={members.error || change.error}
      />
      {members.data?.map((m) => (
        <div className="entry" key={m.id}>
          <div className="row spread">
            <Person person={m} />
            <Role role={m.role} />
          </div>
          <div className="row">
            {m.role !== "owner" && owner && (
              <button
                className="quiet"
                disabled={change.isPending}
                onClick={() =>
                  change.mutate({
                    id: m.id,
                    action: m.role === "member" ? "promote" : "demote",
                  })
                }
              >
                {m.role === "member"
                  ? "Направи съдомакин"
                  : "Върни ролята на гост"}
              </button>
            )}
            {owner && m.role !== "owner" && (
              <button
                className="quiet"
                disabled={change.isPending}
                onClick={() => {
                  if (
                    confirm(
                      "Да предам ли домакинството на @" +
                        m.username +
                        "? Ще станеш съдомакин. Само новият домакин ще може да ти го върне.",
                    )
                  )
                    change.mutate({ id: m.id, action: "transfer" });
                }}
              >
                <Crown />
                Предай домакинството
              </button>
            )}
            {m.role === "member" && (
              <button
                className="quiet"
                disabled={change.isPending}
                onClick={() => {
                  if (
                    confirm("Да премахна ли @" + m.username + " от трапезата?")
                  )
                    change.mutate({ id: m.id, action: "remove" });
                }}
              >
                Премахни
              </button>
            )}
          </div>
        </div>
      ))}
    </section>
  );
}
function Codes({ base }: { base: string }) {
  const path = base + "/codes";
  const codes = useData<Code[]>(path);
  const create = useAction((f: FormData) =>
    api<{ code: string }>(path, "POST", {
      expires_in_days: Number(f.get("days")),
      max_uses: Number(f.get("uses")) || null,
    }),
  );
  const revoke = useAction((id: string) => api(path + "/" + id, "DELETE"));
  return (
    <section className="card stack">
      <h2>Кодове за трапезата</h2>
      <form
        className="stack"
        onSubmit={(e) => {
          e.preventDefault();
          create.mutate(new FormData(e.currentTarget));
        }}
      >
        <label>
          Колко дни да важи кодът?
          <input
            name="days"
            type="number"
            min={1}
            max={90}
            required
            defaultValue="7"
          />
        </label>
        <label>
          Колко пъти може да се използва?
          <input
            name="uses"
            type="number"
            min={1}
            max={10000}
            placeholder="Без ограничение"
          />
        </label>
        <button disabled={create.isPending}>Създай нов код</button>
      </form>
      {create.data && (
        <Issued code={create.data.code} close={() => create.reset()} />
      )}
      <Feedback error={create.error || codes.error || revoke.error} />
      {codes.data
        ?.filter((c) => !c.revoked_at && Date.parse(c.expires_at) > Date.now())
        .map((c) => (
          <div className="entry" key={c.id}>
            До {date(c.expires_at)} ·{" "}
            {c.max_uses === null
              ? "Използван " + c.uses + (c.uses === 1 ? " път" : " пъти")
              : (c.max_uses - c.uses === 1 ? "Остава " : "Остават ") +
                (c.max_uses - c.uses) +
                " от " +
                c.max_uses}
            <button
              className="quiet"
              disabled={revoke.isPending}
              onClick={() => revoke.mutate(c.id)}
            >
              Отмени
            </button>
          </div>
        ))}
    </section>
  );
}

function ArchiveGroup({ group }: { group: Group }) {
  const nav = useNavigate();
  const [open, setOpen] = useState(false);
  const archive = useAction(
    () => api("/groups/" + group.id + "/archive", "POST"),
    () => nav("/groups", { replace: true }),
  );
  return (
    <>
      <button className="secondary" onClick={() => setOpen(true)}>
        <Archive />
        Архивирай трапезата
      </button>
      {open && (
        <Modal title="Архивиране на трапезата" onClose={() => setOpen(false)}>
          <div className="stack">
            <p>
              „{group.name}“ ще се скрие за всички. Поканите и кодовете ще бъдат
              отменени. Началните и крайните часове на празниците остават
              същите.
            </p>
            <p>Можеш да върнеш трапезата от „Моите трапези“.</p>
            <Feedback error={archive.error} />
            <button
              disabled={archive.isPending}
              onClick={() => archive.mutate(undefined)}
            >
              Архивирай
            </button>
            <button
              className="quiet"
              disabled={archive.isPending}
              onClick={() => setOpen(false)}
            >
              Откажи
            </button>
          </div>
        </Modal>
      )}
    </>
  );
}

export function GroupPage({ manage = false }: { manage?: boolean }) {
  const base = "/groups/" + useParams().groupId;
  const { data: g, error } = useData<Group>(base, 15000);
  if (!g || error)
    return (
      <>
        <Back to="/groups">Моите трапези</Back>
        <Feedback busy={!error} error={error} />
      </>
    );
  const host = g.role !== "member";
  if (manage && host)
    return (
      <>
        <Back to={base}>{g.name}</Back>
        <h1>Настройки на трапезата</h1>
        <div className="columns">
          <div className="stack">
            <SettingsForm group={g} />
            <AudioOverview base={base} />
            {g.role === "owner" && <ArchiveGroup group={g} />}
          </div>
          <div className="stack">
            <Members base={base} owner={g.role === "owner"} />
            <Codes base={base} />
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
            <Role role={g.role} />
            <span>{kinds[g.kind]}</span>
          </div>
        </div>
        <div className="page-actions">
          <Inviter base={base} />
          {host && (
            <Link className="btn secondary" to={base + "/manage"}>
              <Settings />
              Настройки
            </Link>
          )}
        </div>
      </div>
      <EventList base={base} host={host} />
      <GroupCounts base={base} />
      {g.role !== "owner" && <LeaveTable base={base} name={g.name} />}
    </>
  );
}

function AudioOverview({ base }: { base: string }) {
  const state = useData<components["schemas"]["AudioOverview"]>(
    base + "/audio-status",
    30000,
  );
  const audio = state.data;
  return (
    <section className="card stack">
      <h2>Озвучаване</h2>
      <Feedback busy={state.isPending} error={state.error} />
      {audio && (
        <>
          <p>
            Готови записи <strong>{audio.ready}</strong> · В подготовка{" "}
            <strong>{audio.pending}</strong> · Неуспешни{" "}
            <strong>{audio.failed}</strong>
          </p>
          {audio.failed > 0 && <Link to={base}>Към трапезата</Link>}
        </>
      )}
      <button
        type="button"
        className="secondary"
        disabled={state.isFetching}
        onClick={() => void state.refetch()}
      >
        Провери отново
      </button>
    </section>
  );
}

function LeaveTable({ base, name }: { base: string; name: string }) {
  const nav = useNavigate();
  const [open, setOpen] = useState(false);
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
            <p>
              Ще напуснеш „{name}“. Поканите и кодовете ти за тази трапеза ще
              спрат да важат. Текстовете остават в „Моите късмети“, но няма да
              можеш да слушаш записите.
            </p>
            <p>За да се върнеш, ще ти трябва нов код или нова покана.</p>
            <Feedback error={leave.error} />
            <button
              disabled={leave.isPending}
              onClick={() => leave.mutate(undefined)}
            >
              Стани от трапезата
            </button>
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

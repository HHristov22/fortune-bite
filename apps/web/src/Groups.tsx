import { Person } from "./Avatar";
import type { components } from "./api/generated/types";
import { Options, Defaults } from "./Defaults";
import { EventList } from "./Events";
import { useState } from "react";
import { Link, useNavigate, useParams } from "react-router-dom";
import {
  Sparkles,
  Plus,
  UsersRound,
  Settings,
  KeyRound,
  UserPlus,
} from "lucide-react";
import { api, useData, useAction } from "./api";
import { Back, Clipboard, Feedback, Modal } from "./ui";

import { kinds, Role, GroupSummary, GroupCounts } from "./GroupSummary";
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
  return (
    <>
      <div className="page-title">
        <h1>Моите групи</h1>
        <div className="page-actions">
          <Link className="btn" to="/groups/new">
            <Plus />
            Създай група
          </Link>
          <Link className="btn secondary" to="/groups/join">
            <KeyRound />
            Влез с код
          </Link>
        </div>
      </div>
      <Feedback busy={groups.isPending} error={groups.error} />
      {groups.data?.length === 0 && (
        <section className="empty-groups">
          <div className="empty-emblem">
            <UsersRound />
            <Sparkles />
          </div>
          <h2>Все още нямаш група.</h2>
          <p>Създай своя група или въведи кода, който си получил.</p>
        </section>
      )}
      <div className="group-grid">
        {groups.data?.map((g) => (
          <GroupSummary key={g.id} group={g} />
        ))}
      </div>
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
      <Back to="/groups">Моите групи</Back>
      <h1>Получени покани</h1>
      <Feedback busy={inbox.isPending} error={inbox.error || answer.error} />
      {!inbox.data?.length && inbox.data && <p>Нямаш нови покани.</p>}
      {inbox.data?.map((i) => (
        <article key={i.id} className="card stack">
          <h2>{i.group_name}</h2>
          <p>
            От @{i.invited_by} · Валидна до {date(i.expires_at)}
          </p>
          <div className="row">
            <button
              disabled={answer.isPending}
              onClick={() => answer.mutate("/invitations/" + i.id + "/accept")}
            >
              Приеми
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
export function Join() {
  const nav = useNavigate();
  const join = useAction(
    (code: string) => api<Joined>("/groups/join", "POST", { code }),
    (r) => nav("/groups/" + r.group_id),
  );
  return (
    <>
      <Back to="/groups">Моите групи</Back>
      <h1>Влез с код</h1>
      <form
        className="card stack narrow group-form"
        onSubmit={(e) => {
          e.preventDefault();
          join.mutate(String(new FormData(e.currentTarget).get("code")).trim());
        }}
      >
        <label>
          Код на групата
          <input name="code" required autoComplete="off" maxLength={128} />
        </label>
        <Feedback error={join.error} />
        <button disabled={join.isPending}>Влез в групата</button>
      </form>
    </>
  );
}
function Issued({ code, close }: { code: string; close: () => void }) {
  return (
    <Modal title="Код на групата" onClose={close}>
      <div className="stack">
        <p>
          Кодът се показва само веднъж. Сподели го лично с хората, които каниш.
        </p>
        <div className="row">
          <strong className="text-xl">{code}</strong>
          <Clipboard value={code} />
        </div>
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
        default_target_count: Number(form.get("target_count")),
        default_source_mode: form.get("source_mode"),
        default_voice_id: form.get("voice_id"),
      },
    ),
  );
  return (
    <>
      {!g && (
        <>
          <Back to="/groups">Моите групи</Back>
          <h1>Създай група</h1>
        </>
      )}
      <form
        className="card stack narrow group-form"
        onSubmit={(e) => {
          e.preventDefault();
          save.mutate(new FormData(e.currentTarget));
        }}
      >
        <h2 className="section-title">
          <UsersRound />
          {g ? "Данни за групата" : "Основни данни"}
        </h2>
        <label>
          Име на групата
          <input name="name" required maxLength={100} defaultValue={g?.name} />
        </label>
        <label>
          Вид
          <select name="kind" defaultValue={g?.kind}>
            <Options items={kinds} />
          </select>
        </label>
        <h2 className="section-title entry">
          <Sparkles />
          Късмети
        </h2>
        <Defaults
          count={g?.default_target_count ?? 12}
          mode={g?.default_source_mode ?? "mixed"}
          voice={g?.default_voice_id ?? "woman2"}
        />
        <p>Можеш да промениш тези настройки за всеки повод.</p>
        <Feedback
          error={save.error}
          success={g && save.isSuccess ? "Промените са запазени." : ""}
        />
        <button disabled={save.isPending}>
          {g ? "Запази настройките" : "Създай"}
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
        Покани приятел
      </button>
      {visible && (
        <Modal title="Покани приятел" onClose={() => set(false)}>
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
                placeholder="@hkh2212"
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
      <h2>Участници</h2>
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
                  ? "Дай права на домакин"
                  : "Върни ролята на късметлия"}
              </button>
            )}
            {m.role === "member" && (
              <button
                className="quiet"
                disabled={change.isPending}
                onClick={() => {
                  if (confirm("Да премахна ли @" + m.username + " от групата?"))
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
      <h2>Кодове за достъп</h2>
      <form
        className="stack"
        onSubmit={(e) => {
          e.preventDefault();
          create.mutate(new FormData(e.currentTarget));
        }}
      >
        <label>
          Валидност в дни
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
          Брой използвания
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
            До {date(c.expires_at)} · {c.uses} от {c.max_uses ?? "∞"}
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

export function GroupPage({ manage = false }: { manage?: boolean }) {
  const base = "/groups/" + useParams().groupId;
  const { data: g, error } = useData<Group>(base, 15000);
  if (!g || error)
    return (
      <>
        <Back to="/groups">Моите групи</Back>
        <Feedback busy={!error} error={error} />
      </>
    );
  const host = g.role !== "member";
  if (manage && host)
    return (
      <>
        <Back to={base}>{g.name}</Back>
        <h1>Настройки на групата</h1>
        <div className="columns">
          <SettingsForm group={g} />
          <div className="stack">
            <Members base={base} owner={g.role === "owner"} />
            <Codes base={base} />
          </div>
        </div>
      </>
    );
  return (
    <>
      <Back to="/groups">Моите групи</Back>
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
    </>
  );
}

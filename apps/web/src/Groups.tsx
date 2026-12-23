import { useState } from "react";
import { Link, useNavigate, useParams } from "react-router-dom";
import {
  ChevronRight,
  Mail,
  Plus,
  Users,
  Settings,
  KeyRound,
  UserPlus,
} from "lucide-react";
import { api, useData, useAction } from "./api";
import { Back, Clipboard, Feedback, Modal } from "./ui";

const kinds = {
  family: "Семейство",
  friends: "Приятели",
  community: "Общност",
};
const roles = { owner: "Собственик", admin: "Администратор", member: "Член" };
export const modes = {
  manual: "От групата",
  builtin: "От FortuneBite",
  mixed: "Смесено",
};
const voices = {
  woman: "Жена 1",
  woman2: "Жена 2",
  woman3: "Жена 3",
  man: "Мъж 1",
  man2: "Мъж 2",
  man3: "Мъж 3",
};
export type Group = {
  id: string;
  name: string;
  kind: keyof typeof kinds;
  role: keyof typeof roles;
  default_target_count: number;
  default_source_mode: keyof typeof modes;
  default_voice_id: string;
};
export type Member = { id: string; username: string; role: Group["role"] };
type Invite = {
  id: string;
  group_name: string;
  invited_by: string;
  expires_at: string;
};
type Code = {
  id: string;
  expires_at: string;
  max_uses?: number;
  uses: number;
  revoked_at?: string;
};
type Joined = { group_id: string };
export const date = (s: string) =>
  new Date(s).toLocaleString("bg-BG", {
    dateStyle: "medium",
    timeStyle: "short",
  });
export function Options({ items }: { items: Record<string, string> }) {
  return Object.entries(items).map(([v, label]) => (
    <option key={v} value={v}>
      {label}
    </option>
  ));
}

export function Dashboard({ username }: { username: string }) {
  const groups = useData<Group[]>("/groups");
  const inbox = useData<Invite[]>("/invitations", 15000);
  return (
    <>
      <div className="row spread">
        <h1>Моите групи</h1>
        <Link className="link" to="/invitations">
          <Mail />
          Покани {inbox.data?.length ?? "…"}
        </Link>
      </div>
      <div className="banner stack">
        <div className="row">
          <Link className="btn" to="/groups/new">
            <Plus />
            Създай група
          </Link>
          <Link className="btn secondary" to="/groups/join">
            <KeyRound />
            Влез с код
          </Link>
        </div>
        <div className="row">
          <b>@{username}</b>
          <Clipboard value={"@" + username} />
          <p>Приятелите ти могат да те поканят с това име.</p>
        </div>
      </div>
      <Feedback busy={groups.isPending} error={groups.error || inbox.error} />
      {groups.data?.length === 0 && (
        <div className="card text-center">Все още нямаш група.</div>
      )}
      <div className="tiles">
        {groups.data?.map((g) => (
          <Link className="card stack tile" key={g.id} to={"/groups/" + g.id}>
            <div className="row spread">
              <span className="badge">
                <Users />
                {kinds[g.kind]}
              </span>
              <ChevronRight />
            </div>
            <h2>{g.name}</h2>
            <p>{roles[g.role]}</p>
          </Link>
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
        className="card stack narrow"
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
export function Defaults({
  count,
  mode,
  voice,
}: {
  count: number;
  mode: string;
  voice: string;
}) {
  return (
    <>
      <label>
        Брой късмети
        <input
          required
          type="number"
          min={1}
          max={200}
          name="target_count"
          defaultValue={count}
        />
      </label>
      <label>
        Режим
        <select name="source_mode" defaultValue={mode}>
          <Options items={modes} />
        </select>
      </label>
      <label>
        Глас
        <select name="voice_id" defaultValue={voice}>
          <Options items={voices} />
        </select>
      </label>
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
        className="card stack narrow"
        onSubmit={(e) => {
          e.preventDefault();
          save.mutate(new FormData(e.currentTarget));
        }}
      >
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
        <Defaults
          count={g?.default_target_count ?? 12}
          mode={g?.default_source_mode ?? "mixed"}
          voice={g?.default_voice_id ?? "woman2"}
        />
        <p>Настройките важат за новите празници.</p>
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
      <h2>Членове</h2>
      <Feedback
        busy={members.isPending}
        error={members.error || change.error}
      />
      {members.data?.map((m) => (
        <div className="entry" key={m.id}>
          <b>@{m.username}</b> · {roles[m.role]}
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
                {m.role === "member" ? "Направи администратор" : "Направи член"}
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
  const { data: g, error } = useData<Group>(base);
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
      <div className="row spread">
        <h1>{g.name}</h1>
        <div className="row">
          <Inviter base={base} />
          {host && (
            <Link className="btn secondary" to={base + "/manage"}>
              <Settings />
              Настройки
            </Link>
          )}
        </div>
      </div>
      <p>
        {kinds[g.kind]} · {roles[g.role]} · {g.default_target_count} късмета ·{" "}
        {modes[g.default_source_mode]}
      </p>
    </>
  );
}

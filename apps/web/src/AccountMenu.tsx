import { useEffect, useRef, useState } from "react";
import { Link, NavLink, useLocation } from "react-router-dom";
import {
  History,
  Mail,
  Menu,
  UserRound,
  UsersRound,
  LogOut,
  X,
} from "lucide-react";
import { PasswordField } from "./PasswordField";
import { Logo } from "./Logo";
import { Avatar, AvatarPicker } from "./Avatar";
import { api, client, useAction, useData } from "./api";
import { Clipboard, Feedback, Modal } from "./ui";
import type { components } from "./api/generated/types";

type Profile = components["schemas"]["Profile"];
type Props = {
  me: Profile;
  signOut: () => void;
  busy: boolean;
  error: Error | null;
};

export function AccountMenu({ me, signOut, busy, error }: Props) {
  const invitations = useData<components["schemas"]["Incoming"][]>(
    "/invitations",
    20000,
  );
  const count = invitations.data?.length;
  const [open, setOpen] = useState(false);
  const ref = useRef<HTMLDialogElement>(null);
  const location = useLocation();
  useEffect(() => setOpen(false), [location]);
  useEffect(() => {
    const dialog = ref.current!;
    if (!open) return;
    dialog.showModal();
    const wide = matchMedia("(min-width: 64rem)");
    const close = () => setOpen(false);
    wide.addEventListener("change", close);
    return () => {
      wide.removeEventListener("change", close);
      dialog.close();
    };
  }, [open]);
  const links = (
    <nav className="account-nav" aria-label="Меню">
      <div className="account-summary">
        <Avatar id={me.avatar_id} />
        <div>
          <strong>
            {me.first_name} {me.last_name}
          </strong>
          <p>@{me.username}</p>
        </div>
      </div>
      <NavLink to="/groups">
        <UsersRound />
        Моите трапези
      </NavLink>
      <NavLink to="/invitations">
        <Mail />
        Покани
        {count !== undefined && <span className="menu-count">{count}</span>}
      </NavLink>
      <NavLink to="/history">
        <History />
        Моите късмети
      </NavLink>
      <NavLink to="/profile">
        <UserRound />
        Моят профил
      </NavLink>
      <button type="button" className="quiet" disabled={busy} onClick={signOut}>
        <LogOut />
        Изход
      </button>
      <Feedback error={error} />
    </nav>
  );
  return (
    <>
      <header className="masthead">
        <div className="wrap masthead-inner">
          <Link className="brand" to="/groups">
            <Logo compact />
          </Link>
          <button
            type="button"
            className="menu-trigger"
            aria-label="Меню"
            aria-haspopup="dialog"
            aria-expanded={open}
            onClick={() => setOpen(true)}
          >
            <Menu />
            {!!count && <span className="unread-dot" />}
          </button>
        </div>
      </header>
      <aside className="menu-rail">{links}</aside>
      <dialog
        className="menu-sheet"
        ref={ref}
        aria-label="Меню"
        onCancel={() => setOpen(false)}
        onClick={(ev) => {
          if (
            ev.target === ev.currentTarget &&
            ev.clientX < ev.currentTarget.getBoundingClientRect().left
          )
            setOpen(false);
        }}
      >
        <div className="row spread">
          <h2>Меню</h2>
          <button
            className="quiet"
            aria-label="Затвори"
            onClick={() => setOpen(false)}
          >
            <X />
          </button>
        </div>
        {open && links}
      </dialog>
    </>
  );
}

export function ProfilePage({ me }: { me: Profile }) {
  const [choice, choose] = useState<number>();
  const save = useAction(
    (avatar_id: number) => api<Profile>("/me/avatar", "PATCH", { avatar_id }),
    (profile) => {
      client.setQueryData(["/me"], profile);
      choose(undefined);
    },
  );

  return (
    <>
      <h1>Моят профил</h1>
      <section className="card stack profile-card">
        <Avatar id={me.avatar_id} />
        <button
          type="button"
          className="secondary self-start"
          onClick={() => {
            save.reset();
            choose(me.avatar_id);
          }}
        >
          Смени героя
        </button>
        {choice !== undefined && (
          <Modal title="Смени героя" onClose={() => choose(undefined)}>
            <div className="stack">
              <AvatarPicker value={choice} onChange={choose} />
              <Feedback error={save.error} />
              <button
                disabled={save.isPending || choice === me.avatar_id}
                onClick={() => save.mutate(choice)}
              >
                Запази героя
              </button>
            </div>
          </Modal>
        )}
        <h2>
          {me.first_name} {me.middle_name} {me.last_name}
        </h2>
        {me.email && <p>{me.email}</p>}
        <div className="entry">
          <p>Потребителско име</p>
          <div className="row spread">
            <strong>@{me.username}</strong>
            <Clipboard value={"@" + me.username} />
          </div>
          <p>Приятелите ти могат да те поканят с това име.</p>
        </div>
      </section>
      <Security username={me.email ? undefined : me.username} />
    </>
  );
}

function Security({ username }: { username?: string }) {
  const [deleting, setDeleting] = useState(false);
  const end = () => window.dispatchEvent(new Event("session-ended"));
  const logout = useAction(() => api("/auth/logout-all", "POST"), end);
  const remove = useAction(
    (password: string) => api("/me", "DELETE", { password }),
    end,
  );
  return (
    <section className="card stack profile-card">
      <h2>Сигурност</h2>
      {username && <RecoveryKey username={username} />}
      <p>Сесията на всяко устройство изтича след 7 дни без активност.</p>
      <button
        className="secondary self-start"
        type="button"
        disabled={logout.isPending}
        onClick={() => logout.mutate(undefined)}
      >
        <LogOut />
        Изход от всички устройства
      </button>
      <Feedback error={logout.error} />
      <div className="entry">
        <button
          type="button"
          className="quiet text-red-800"
          disabled={logout.isPending}
          onClick={() => {
            remove.reset();
            setDeleting(true);
          }}
        >
          Изтрий акаунта
        </button>
      </div>
      {deleting && (
        <Modal
          title="Изтриване на акаунта"
          onClose={() => {
            if (!remove.isPending) setDeleting(false);
          }}
        >
          <form
            className="stack"
            onSubmit={(ev) => {
              ev.preventDefault();
              remove.mutate(
                String(new FormData(ev.currentTarget).get("password")),
              );
            }}
          >
            <p>
              Ще загубиш профила, личната си история и достъпа до трапезите.
              Късметите, които си написал, ще останат без подпис. Действието е
              необратимо.
            </p>
            <p>
              Първо архивирай трапезите, които си създал. След изтриването никой
              няма да може да ги отвори. Личните късмети на другите ще останат в
              историята им.
            </p>
            <PasswordField
              name="password"
              label="Текуща парола"
              autoComplete="current-password"
            />
            <Feedback error={remove.error} />
            <button disabled={remove.isPending}>Изтрий окончателно</button>
            <button
              className="quiet"
              type="button"
              disabled={remove.isPending}
              onClick={() => setDeleting(false)}
            >
              Отказ
            </button>
          </form>
        </Modal>
      )}
    </section>
  );
}

function RecoveryKey({ username }: { username: string }) {
  const [open, setOpen] = useState(false);
  const [busy, setBusy] = useState(false);
  const [key, setKey] = useState("");
  const [error, setError] = useState<Error>();
  function close() {
    if (!busy) {
      setOpen(false);
      setKey("");
      setError(undefined);
    }
  }
  return (
    <>
      <button className="secondary self-start" onClick={() => setOpen(true)}>
        Ключ за възстановяване
      </button>
      {open && (
        <Modal title="Ключ за възстановяване" onClose={close}>
          {key ? (
            <div className="stack">
              <p>
                Запази ключа на сигурно място заедно с името си @{username}.
                Няма да можеш да го видиш отново.
              </p>
              <code className="break-all">{key}</code>
              <Clipboard value={key} />
              <button onClick={close}>Готово</button>
            </div>
          ) : (
            <form
              className="stack"
              onSubmit={async (ev) => {
                ev.preventDefault();
                if (busy) return;
                setBusy(true);
                setError(undefined);
                try {
                  const result = await api<
                    components["schemas"]["RecoveryKey"]
                  >("/me/recovery-key", "POST", {
                    password: new FormData(ev.currentTarget).get("password"),
                  });
                  setKey(result.recovery_key);
                } catch (err) {
                  setError(err as Error);
                } finally {
                  setBusy(false);
                }
              }}
            >
              <p>
                Този ключ е единственият начин да си върнеш достъпа, ако
                забравиш паролата си. Можеш да го използваш веднъж. Новият ключ
                отменя стария.
              </p>
              <PasswordField
                name="password"
                label="Текуща парола"
                autoComplete="current-password"
              />
              <Feedback error={error} />
              <button disabled={busy}>Създай ключ</button>
            </form>
          )}
        </Modal>
      )}
    </>
  );
}

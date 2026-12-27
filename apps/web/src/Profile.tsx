import { useEffect, useState } from "react";
import { LogOut, Trash2 } from "lucide-react";
import { PasswordField } from "./PasswordField";
import { Avatar, AvatarPicker } from "./Avatar";
import { api, ApiError, client, useAction } from "./api";
import { EmailRelease } from "./EmailRelease";
import { Clipboard, Feedback, Modal } from "./ui";
import type { components } from "./api/generated/types";
import "./profile.css";

type Profile = components["schemas"]["Profile"];
export function ProfilePage({ me }: { me: Profile }) {
  const [editing, setEditing] = useState(false);
  const [confirming, setConfirming] = useState(false);
  const incomplete = !me.gender || !me.email;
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
        {incomplete || editing ? (
          <Details
            me={me}
            required={incomplete}
            done={() => setEditing(false)}
          />
        ) : (
          <>
            <div className="profile-details">
              <p>{me.email}</p>
              <p>{me.gender === "female" ? "Жена" : "Мъж"}</p>
            </div>
            <div className="row">
              <button
                type="button"
                className="secondary"
                onClick={() => setEditing(true)}
              >
                Редактирай профила
              </button>
              {!me.email_verified && (
                <button
                  type="button"
                  className="secondary"
                  onClick={() => setConfirming(true)}
                >
                  Потвърди имейла
                </button>
              )}
            </div>
          </>
        )}
        {confirming && (
          <VerifyEmail me={me} close={() => setConfirming(false)} />
        )}
        <div className="entry profile-handle">
          <p>Потребителско име</p>
          <div className="row spread">
            <strong>@{me.username}</strong>
            <Clipboard value={"@" + me.username} />
          </div>
          <p>
            Сподели това потребителско име, за да получиш покана за трапеза.
          </p>
        </div>
      </section>
      <Security me={me} />
    </>
  );
}

function Security({ me }: { me: Profile }) {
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
      <div role="status">
        <h3>Възстановяване на паролата</h3>
        <p>
          {me.email_verified
            ? "Можеш да получиш код на потвърдения си имейл."
            : me.has_recovery_key
              ? "Имаш активен еднократен ключ. Използвай го заедно с потребителското си име."
              : me.email
                ? "Все още няма как да си върнеш достъпа, ако забравиш паролата си. Потвърди имейла си или запази ключ за възстановяване."
                : "Добави имейл и го потвърди или запази ключ за възстановяване."}
        </p>
      </div>
      {!me.email_verified && <RecoveryKey username={me.username} />}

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
          className="delete-account"
          disabled={logout.isPending}
          onClick={() => {
            remove.reset();
            setDeleting(true);
          }}
        >
          <Trash2 /> Изтрий акаунта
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
              На всяка трапеза, която водиш, случаен гост ще поеме твоята роля.
              Ако на някоя трапеза няма други хора, първо покани гост или я
              изтрий. Личните късмети на останалите ще се запазят.
            </p>
            <PasswordField
              name="password"
              label="Текуща парола"
              autoComplete="current-password"
            />
            <Feedback error={remove.error} />
            <button className="delete-account" disabled={remove.isPending}>
              Изтрий окончателно
            </button>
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
                  void client.invalidateQueries({ queryKey: ["/me"] });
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

function Details({
  me,
  required,
  done,
}: {
  me: Profile;
  required: boolean;
  done: () => void;
}) {
  const [released, setReleased] = useState(false);
  const update = useAction(
    (data: FormData) =>
      api<Profile>("/me/profile", "PATCH", Object.fromEntries(data)),
    (profile) => {
      client.setQueryData(["/me"], profile);
      done();
    },
  );
  return (
    <form
      className="stack entry"
      onSubmit={(ev) => {
        ev.preventDefault();
        setReleased(false);
        update.mutate(new FormData(ev.currentTarget));
      }}
    >
      <h3>{required ? "Допълни профила си" : "Редактирай профила"}</h3>
      <label>
        Пол
        <select
          aria-label="Пол"
          required
          name="gender"
          defaultValue={me.gender ?? ""}
        >
          <option value="" disabled>
            Избери
          </option>
          <option value="female">Жена</option>
          <option value="male">Мъж</option>
        </select>
      </label>
      <label>
        Имейл
        <input
          type="email"
          autoComplete="email"
          name="email"
          required
          readOnly={me.email_verified}
          maxLength={254}
          defaultValue={me.email ?? ""}
          onChange={() => {
            update.reset();
            setReleased(false);
          }}
        />
      </label>
      <PasswordField
        name="password"
        autoComplete="current-password"
        label="Текуща парола"
      />
      <Feedback
        error={update.error}
        success={
          released
            ? "Имейлът е свободен. Запази промените в профила си."
            : undefined
        }
      />
      {!me.email_verified &&
        update.error instanceof ApiError &&
        update.error.status === 409 &&
        update.variables && (
          <EmailRelease
            email={String(update.variables.get("email"))}
            onReleased={() => {
              update.reset();
              setReleased(true);
            }}
          />
        )}
      <div className="row">
        <button disabled={update.isPending}>Запази</button>
        {!required && (
          <button
            className="quiet"
            type="button"
            disabled={update.isPending}
            onClick={done}
          >
            Отказ
          </button>
        )}
      </div>
    </form>
  );
}

function VerifyEmail({ me, close }: { me: Profile; close: () => void }) {
  const [challenge, setChallenge] =
    useState<components["schemas"]["Challenge"]>();
  const [remaining, setRemaining] = useState(0);
  useEffect(() => {
    if (remaining <= 0) return;
    const timer = setTimeout(() => setRemaining(remaining - 1), 1000);
    return () => clearTimeout(timer);
  }, [remaining]);
  const start = useAction(
    (password: string) =>
      api<components["schemas"]["Challenge"]>("/me/email/start", "POST", {
        password,
      }),
    (result) => {
      setChallenge(result);
      setRemaining(result.retry_after);
    },
  );
  const verify = useAction(
    (code: string) =>
      api<Profile>("/me/email/verify", "POST", {
        challenge_id: challenge?.challenge_id,
        code,
      }),
    (profile) => {
      client.setQueryData(["/me"], profile);
      close();
    },
  );
  const busy = start.isPending || verify.isPending;
  return (
    <Modal title="Потвърди имейла" onClose={close}>
      <form
        className="stack"
        onSubmit={(ev) => {
          ev.preventDefault();
          const data = new FormData(ev.currentTarget);
          if (challenge) verify.mutate(String(data.get("code")));
          else start.mutate(String(data.get("password")));
        }}
      >
        {challenge ? (
          <>
            <p>
              Изпратихме код до <strong>{me.email}</strong>. Важи 10 минути.
            </p>
            <label>
              Код от имейла
              <input
                required
                autoFocus
                name="code"
                inputMode="numeric"
                autoComplete="one-time-code"
                pattern="[0-9]{6}"
                maxLength={6}
              />
            </label>
          </>
        ) : (
          <>
            <p>
              След потвърждение ще можеш да възстановиш паролата си чрез{" "}
              <strong>{me.email}</strong>. Ако имаш ключ за възстановяване, той
              ще спре да действа.
            </p>
            <PasswordField
              name="password"
              autoComplete="current-password"
              label="Текуща парола"
            />
          </>
        )}
        <Feedback error={start.error || verify.error} />
        <button disabled={busy}>
          {challenge ? "Потвърди" : "Изпрати код"}
        </button>
        {challenge && (
          <button
            type="button"
            className="quiet"
            disabled={busy || remaining > 0}
            onClick={() => {
              verify.reset();
              setChallenge(undefined);
            }}
          >
            Поискай нов код {remaining > 0 && "(" + remaining + ")"}
          </button>
        )}
      </form>
    </Modal>
  );
}

import { logoutAll } from "../authentication/api";
import { deleteAccount, type Profile } from "./api";
import { useState } from "react";
import { LogOut, Trash2 } from "lucide-react";
import { PasswordField } from "../../shared/components/PasswordField";
import { useAction } from "../../shared/api/client";
import { Feedback, Modal } from "../../shared/components/ui";
import { RecoveryKey } from "./RecoveryKey";

export function Security({ me }: { me: Profile }) {
  const [deleting, setDeleting] = useState(false);
  const end = () => window.dispatchEvent(new Event("session-ended"));
  const logout = useAction(logoutAll, end);
  const remove = useAction(deleteAccount, end);
  return (
    <section className="card stack profile-card">
      <h2>Сигурност</h2>
      {!me.email && <RecoveryKey username={me.username} />}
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

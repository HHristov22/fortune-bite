import { useAccountCache } from "../authentication/queries";
import { issueRecoveryKey } from "./api";
import { useState } from "react";
import { PasswordField } from "../../shared/components/PasswordField";
import { Clipboard, Feedback, Modal } from "../../shared/components/ui";

export function RecoveryKey({ username }: { username: string }) {
  const account = useAccountCache();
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
                  const result = await issueRecoveryKey(
                    String(new FormData(ev.currentTarget).get("password")),
                  );
                  setKey(result.recovery_key);
                  void account.reload();
                } catch (err) {
                  setError(err as Error);
                } finally {
                  setBusy(false);
                }
              }}
            >
              <p>
                Използвай ключа еднократно, ако нямаш имейл в профила си. Новият
                ключ отменя стария.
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

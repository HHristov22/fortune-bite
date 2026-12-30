import { useAccountCache } from "./queries";
import { recoverByKey } from "./api";
import { useEffect, useRef, useState } from "react";
import { useNavigate } from "react-router-dom";
import { PasswordField } from "../../shared/components/PasswordField";
import { Feedback } from "../../shared/components/ui";
import { emailInput } from "./schema";

export function KeyRecovery({
  initial,
  back,
  byEmail,
}: {
  initial?: string;
  back: () => void;
  byEmail: () => void;
}) {
  const account = useAccountCache();
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<Error>();
  const nav = useNavigate();
  const controller = useRef<AbortController | null>(null);
  useEffect(() => () => controller.current?.abort(), []);
  return (
    <form
      className="stack card"
      onSubmit={async (ev) => {
        ev.preventDefault();
        if (busy) return;
        const data = new FormData(ev.currentTarget);
        setBusy(true);
        setError(undefined);
        controller.current = new AbortController();
        try {
          await recoverByKey(
            {
              identifier: String(data.get("identifier")),
              password: String(data.get("password")),
              recovery_key: String(data.get("recovery_key")),
            },
            controller.current.signal,
          );
          await account.reload();
          nav("/groups", { replace: true });
        } catch (err) {
          setError(err as Error);
        } finally {
          setBusy(false);
        }
      }}
    >
      <p>Използвай еднократния ключ, който си запазил от профила си.</p>
      <label>
        Потребителско име
        <input
          name="identifier"
          autoComplete="username"
          required
          autoCapitalize="none"
          defaultValue={emailInput(initial) ? "" : initial}
        />
      </label>
      <label>
        Ключ за възстановяване
        <input
          type="password"
          autoComplete="off"
          name="recovery_key"
          required
          maxLength={128}
        />
      </label>
      <PasswordField
        name="password"
        label="Нова парола"
        autoComplete="new-password"
      />
      <p>Поне 8 знака. След смяната ще излезеш от другите устройства.</p>
      <Feedback error={error} />
      <button disabled={busy}>Запази и влез</button>
      <button
        disabled={busy}
        type="button"
        className="secondary"
        onClick={byEmail}
      >
        Възстанови по имейл
      </button>
      <button disabled={busy} type="button" className="quiet" onClick={back}>
        Обратно към входа
      </button>
    </form>
  );
}

import { useAccountCache } from "./queries";
import { useCountdown } from "../../shared/hooks/useCountdown";
import { startReset, verifyReset } from "./api";
import { useEffect, useRef, useState } from "react";
import { useNavigate } from "react-router-dom";
import { PasswordField } from "../../shared/components/PasswordField";
import { Feedback } from "../../shared/components/ui";
import { emailInput, type Challenge } from "./schema";

export function Recovery({
  back,
  initial,
  byKey,
}: {
  back: () => void;
  initial?: string;
  byKey: () => void;
}) {
  const account = useAccountCache();
  const [address, setAddress] = useState(() => emailInput(initial));
  const [challenge, setChallenge] = useState<Challenge>();
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<Error>();
  const [wait, setWait] = useCountdown(0);
  const request = useRef<AbortController | null>(null);
  const nav = useNavigate();
  useEffect(() => () => request.current?.abort(), []);
  async function submit(data?: FormData) {
    if (busy) return;
    setError(undefined);
    const controller = new AbortController();
    request.current = controller;
    setBusy(true);
    try {
      if (!data || !challenge) {
        const next = await startReset(address.trim(), controller.signal);
        setChallenge(next);
        setWait(next.retry_after);
      } else {
        const password = String(data.get("password"));
        if (Array.from(password).length < 8)
          throw new Error("Паролата трябва да съдържа поне 8 знака.");
        await verifyReset(
          {
            challenge_id: challenge.challenge_id,
            code: String(data.get("code")),
            password,
          },
          controller.signal,
        );
        await account.reload();
        nav("/groups", { replace: true });
      }
    } catch (e) {
      setError(e as Error);
    } finally {
      setBusy(false);
    }
  }
  return (
    <form
      className="stack card"
      onSubmit={(ev) => {
        ev.preventDefault();
        void submit(new FormData(ev.currentTarget));
      }}
    >
      {!challenge ? (
        <>
          <p>Въведи имейла от профила си.</p>
          <label>
            Имейл
            <input
              type="email"
              autoComplete="email"
              value={address}
              disabled={busy}
              autoCapitalize="none"
              spellCheck={false}
              maxLength={254}
              required
              onChange={(ev) => setAddress(ev.target.value)}
            />
          </label>
        </>
      ) : (
        <>
          <p>
            Ако има профил с имейл <strong>{address}</strong>, ще получиш
            шестцифрен код. Той важи {Math.ceil(challenge.expires_in / 60)}{" "}
            минути.
          </p>
          <label key={challenge.challenge_id}>
            Код от имейла
            <input
              autoFocus
              autoComplete="one-time-code"
              name="code"
              inputMode="numeric"
              pattern="[0-9]{6}"
              maxLength={6}
              required
            />
          </label>
          <PasswordField
            label="Нова парола"
            name="password"
            autoComplete="new-password"
            aria-describedby="password-hint"
          />
          <p id="password-hint">
            Поне 8 знака. След смяната ще излезеш от другите устройства.
          </p>
        </>
      )}
      <Feedback error={error} />
      <button disabled={busy}>
        {busy ? "Момент…" : challenge ? "Запази и влез" : "Изпрати код"}
      </button>
      {!challenge && (
        <button disabled={busy} type="button" className="quiet" onClick={byKey}>
          Стар профил без имейл?
        </button>
      )}
      {challenge && (
        <button
          className="quiet"
          type="button"
          disabled={busy || wait > 0}
          onClick={() => void submit()}
        >
          Изпрати отново {wait > 0 && "(" + wait + ")"}
        </button>
      )}
      <button className="quiet" type="button" disabled={busy} onClick={back}>
        Обратно към входа
      </button>
    </form>
  );
}

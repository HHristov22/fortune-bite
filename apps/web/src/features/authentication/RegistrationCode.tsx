import { useCountdown } from "../../shared/hooks/useCountdown";
import { useEffect, useState } from "react";
import { Feedback } from "../../shared/components/ui";
import type { SignupChallenge } from "./schema";

export function RegistrationCode({
  email,
  challenge,
  verify,
  back,
  resend,
  busy,
  resendError,
}: {
  email: string;
  challenge: SignupChallenge;
  verify: (code: string) => Promise<void>;
  back: () => void;
  resend: () => Promise<void>;
  busy: boolean;
  resendError?: Error;
}) {
  const [wait, setWait] = useCountdown(challenge.retry_after);
  const [checking, setChecking] = useState(false);
  const [error, setError] = useState<Error>();
  useEffect(() => setWait(challenge.retry_after), [challenge]);
  const disabled = busy || checking;
  return (
    <form
      key="signup-code"
      className="stack card"
      onSubmit={async (event) => {
        event.preventDefault();
        if (disabled) return;
        setChecking(true);
        setError(undefined);
        try {
          await verify(String(new FormData(event.currentTarget).get("code")));
        } catch (e) {
          setError(e as Error);
        } finally {
          setChecking(false);
        }
      }}
    >
      <p>
        {challenge.test_mail ? (
          <>
            Кодът за <strong>{email}</strong> е само в локалната тестова поща
            {import.meta.env.DEV ? (
              <>
                {" "}
                <a
                  className="link"
                  href="http://localhost:8025"
                  target="_blank"
                  rel="noreferrer"
                >
                  Mailpit
                </a>
              </>
            ) : (
              " Mailpit"
            )}
            .
          </>
        ) : (
          <>
            Изпратихме шестцифрен код на <strong>{email}</strong>.
          </>
        )}{" "}
        Въведи го до {Math.ceil(challenge.expires_in / 60)} минути, за да
        завършиш регистрацията.
      </p>
      <label key={challenge.challenge_id}>
        Код от имейла
        <input
          className="signup-code"
          name="code"
          autoComplete="one-time-code"
          inputMode="numeric"
          pattern="[0-9]{6}"
          maxLength={6}
          required
          autoFocus
        />
      </label>
      <Feedback error={error ?? resendError} />
      <button disabled={disabled}>
        {checking ? "Проверка…" : "Потвърди и влез"}
      </button>
      <button
        type="button"
        className="quiet"
        disabled={disabled || wait > 0}
        onClick={() => {
          setError(undefined);
          void resend();
        }}
      >
        Изпрати отново {wait > 0 && "(" + wait + ")"}
      </button>
      <button
        type="button"
        className="quiet"
        disabled={disabled}
        onClick={back}
      >
        Обратно към регистрацията
      </button>
    </form>
  );
}

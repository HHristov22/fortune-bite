import { useAccountCache } from "../authentication/queries";
import { useCountdown } from "../../shared/hooks/useCountdown";
import { requestChallenge, verifyAddress, type Profile } from "./api";
import { useState } from "react";
import { PasswordField } from "../../shared/components/PasswordField";
import { useAction } from "../../shared/api/client";
import { Feedback, Modal } from "../../shared/components/ui";
import type { components } from "../../api/generated/types";

export function VerifyEmail({ me, close }: { me: Profile; close: () => void }) {
  const account = useAccountCache();
  const [challenge, setChallenge] =
    useState<components["schemas"]["Challenge"]>();
  const [remaining, setRemaining] = useCountdown(0);
  const start = useAction(requestChallenge, (result) => {
    setChallenge(result);
    setRemaining(result.retry_after);
  });
  const verify = useAction(
    async (code: string) => {
      if (!challenge) throw new Error("Поискай код.");
      return verifyAddress(challenge.challenge_id, code);
    },
    (profile) => {
      account.replace(profile);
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
              Ще изпратим код до <strong>{me.email}</strong>, за да потвърдиш
              адреса си.
              {me.has_recovery_key &&
                " След потвърждението старият ключ за възстановяване ще спре да действа."}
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

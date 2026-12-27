import { useEffect, useState } from "react";
import { createPortal } from "react-dom";
import { api } from "./api";
import type { components } from "./api/generated/types";
import { Feedback, Modal } from "./ui";

// An exceptional path for an address collision. No login, profile lookup or
// automatic form submission follows the release.
export function EmailRelease({
  email,
  onReleased,
}: {
  email: string;
  onReleased: () => void;
}) {
  const [open, setOpen] = useState(false);
  return (
    <>
      <button type="button" className="secondary" onClick={() => setOpen(true)}>
        Някой е посочил моя имейл
      </button>
      {open &&
        createPortal(
          <ReleaseDialog
            email={email}
            onReleased={onReleased}
            close={() => setOpen(false)}
          />,
          document.body,
        )}
    </>
  );
}

function ReleaseDialog({
  email,
  onReleased,
  close,
}: {
  email: string;
  onReleased: () => void;
  close: () => void;
}) {
  const [challenge, setChallenge] =
    useState<components["schemas"]["Challenge"]>();
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<Error>();
  const [wait, setWait] = useState(0);
  useEffect(() => {
    if (!wait) return;
    const timer = setTimeout(() => setWait(wait - 1), 1000);
    return () => clearTimeout(timer);
  }, [wait]);
  async function submit(code?: FormDataEntryValue | null) {
    if (busy) return;
    setBusy(true);
    setError(undefined);
    try {
      if (challenge && code) {
        await api("/auth/email-release/verify", "POST", {
          email,
          challenge_id: challenge.challenge_id,
          code,
        });
        close();
        onReleased();
      } else {
        const issued = await api<components["schemas"]["Challenge"]>(
          "/auth/email-release/start",
          "POST",
          { email },
        );
        setChallenge(issued);
        setWait(issued.retry_after);
      }
    } catch (err) {
      setError(err as Error);
    } finally {
      setBusy(false);
    }
  }
  return (
    <Modal
      title="Освободи имейла си"
      onClose={() => {
        if (!busy) close();
      }}
    >
      <form
        className="stack"
        onSubmit={(event) => {
          event.preventDefault();
          event.stopPropagation();
          void submit(new FormData(event.currentTarget).get("code"));
        }}
      >
        {challenge ? (
          <>
            <p>
              Ако адресът <strong>{email}</strong> не е потвърден, ще получиш
              код. Въведи го тук до 10 минути.
            </p>
            <label key={challenge.challenge_id}>
              Код от имейла
              <input
                autoFocus
                required
                autoComplete="one-time-code"
                name="code"
                inputMode="numeric"
                pattern="[0-9]{6}"
                maxLength={6}
              />
            </label>
          </>
        ) : (
          <>
            <p>
              Ако някой е въвел <strong>{email}</strong> по погрешка, можеш да
              освободиш адреса с код от пощата си. Профилът и данните му ще
              останат при неговия собственик.
            </p>
            <p>
              Ако вече си потвърдил адреса, влез в профила си или избери
              „Забравена парола?“.
            </p>
          </>
        )}
        <Feedback error={error} />
        <button disabled={busy}>
          {challenge ? "Освободи имейла" : "Изпрати код"}
        </button>
        {challenge && (
          <button
            className="secondary"
            type="button"
            disabled={busy || wait > 0}
            onClick={() => void submit()}
          >
            Изпрати отново {wait > 0 && "(" + wait + ")"}
          </button>
        )}
        <button className="quiet" type="button" disabled={busy} onClick={close}>
          Отказ
        </button>
      </form>
    </Modal>
  );
}

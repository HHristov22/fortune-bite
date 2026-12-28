import type { components } from "./api/generated/types";
import { useEffect, useLayoutEffect, useRef, useState } from "react";
import { Link, useLocation, useNavigate } from "react-router-dom";
import { ArrowRight, X } from "lucide-react";
import { z } from "zod";
import { useForm } from "react-hook-form";
import { zodResolver } from "@hookform/resolvers/zod";
import { api, ApiError, client } from "./api";
import { EmailRelease } from "./EmailRelease";
import { PasswordField } from "./PasswordField";
import { Feedback } from "./ui";
import { AvatarPicker } from "./Avatar";
const fields = [
  ["first_name", "Собствено име", "given-name"],
  ["middle_name", "Бащино име", "additional-name"],
  ["last_name", "Фамилия", "family-name"],
] as const;
const name = z.string().trim().min(1, "Въведи име.").max(80, "До 80 знака.");
const schema = z.object({
  first_name: name.optional(),
  middle_name: name.optional(),
  last_name: name.optional(),
  email: z.string().trim().email("Въведи валиден имейл.").max(254).optional(),
  gender: z.enum(["male", "female"]).optional(),
  identifier: z
    .string()
    .trim()
    .min(1, "Въведи потребителско име или имейл.")
    .optional(),
  password: z
    .string()
    .refine(
      (value) => Array.from(value).length >= 8,
      "Използвай поне 8 знака.",
    ),
});
const emailInput = (value?: string) => {
  const trimmed = value?.trim() ?? "";
  return trimmed.indexOf("@") > 0 ? trimmed : "";
};
type Challenge = components["schemas"]["Challenge"];
type SignupChallenge = components["schemas"]["SignupChallenge"];
export function Auth({
  signup,
  onCreated,
}: {
  signup: boolean;
  onCreated?: () => void;
}) {
  const {
    register,
    handleSubmit,
    formState: { errors, isSubmitting },
    getValues,
  } = useForm<z.infer<typeof schema>>({ resolver: zodResolver(schema) });
  const [error, setError] = useState<Error>();
  const [pending, setPending] = useState<SignupChallenge>();
  const [conflict, setConflict] = useState("");
  const [released, setReleased] = useState(false);
  const [recover, setRecover] = useState<"email" | "legacy">();
  const [avatarId, setAvatarId] = useState<number>();
  const dialog = useRef<HTMLDialogElement>(null);
  const request = useRef<AbortController | null>(null);
  const nav = useNavigate();
  const { state } = useLocation();
  const trigger = state?.trigger;
  const fromHome = trigger === "login" || trigger === "register";
  const title = pending
    ? "Потвърди имейла си"
    : recover
      ? "Забравена парола"
      : signup
        ? "Създай акаунт"
        : "Вход";
  function dismiss() {
    if (fromHome) nav(-1);
    else nav("/", { replace: true });
  }
  useLayoutEffect(() => {
    const popup = dialog.current!;
    popup.showModal();
    return () => {
      request.current?.abort();
      popup.close();
      const origin = fromHome ? trigger : signup ? "register" : "login";
      document.getElementById(origin + "-link")?.focus({ preventScroll: true });
    };
  }, [fromHome, trigger, signup]);
  useLayoutEffect(() => {
    const popup = dialog.current!;
    popup.scrollTop = 0;
    popup
      .querySelector<HTMLInputElement>("input")
      ?.focus({ preventScroll: true });
  }, [recover, pending]);
  function beginRequest() {
    request.current?.abort();
    request.current = new AbortController();
    return request.current.signal;
  }

  const submit = handleSubmit(async (data) => {
    setError(undefined);
    setConflict("");
    setReleased(false);
    if (
      signup &&
      (!avatarId ||
        !Number.isInteger(avatarId) ||
        avatarId < 1 ||
        avatarId > 20)
    ) {
      setError(new Error("Избери аватар."));
      dialog.current
        ?.querySelector<HTMLInputElement>('input[name="avatar_id"]')
        ?.focus();
      return;
    }
    try {
      if (signup) {
        const { password: _password, ...details } = data;
        setPending(
          await api<SignupChallenge>(
            "/auth/register/start",
            "POST",
            { ...details, avatar_id: avatarId },
            beginRequest(),
          ),
        );
        return;
      }
      await api("/auth/login", "POST", data, beginRequest());
      await client.invalidateQueries({ queryKey: ["/me"] });
    } catch (e) {
      if (signup && e instanceof ApiError && e.status === 409 && data.email)
        setConflict(data.email);
      setError(e as Error);
    }
  });
  return (
    <dialog
      className={"auth" + (signup && !pending ? " signup" : "")}
      aria-labelledby="auth-title"
      ref={dialog}
      onCancel={(event) => {
        if (event.defaultPrevented || event.target !== event.currentTarget)
          return;
        event.preventDefault();
        dismiss();
      }}
      onClick={(event) => {
        if (event.currentTarget !== event.target) return;
        const rect = event.currentTarget.getBoundingClientRect();
        if (
          event.clientX < rect.left ||
          event.clientX > rect.right ||
          event.clientY < rect.top ||
          event.clientY > rect.bottom
        )
          dismiss();
      }}
    >
      <div className="auth-heading">
        <h2 id="auth-title">{title}</h2>
        <button
          type="button"
          className="quiet"
          aria-label="Затвори"
          onClick={dismiss}
        >
          <X />
        </button>
      </div>
      {pending ? (
        <RegistrationCode
          email={getValues("email")!}
          challenge={pending}
          back={() => setPending(undefined)}
          resend={submit}
          busy={isSubmitting}
          resendError={error}
          verify={async (code) => {
            await api(
              "/auth/register",
              "POST",
              {
                ...getValues(),
                avatar_id: avatarId,
                challenge_id: pending.challenge_id,
                code,
              },
              beginRequest(),
            );
            onCreated?.();
            await client.invalidateQueries({ queryKey: ["/me"] });
          }}
        />
      ) : recover === "email" ? (
        <Recovery
          byKey={() => setRecover("legacy")}
          initial={getValues("identifier")}
          back={() => setRecover(undefined)}
        />
      ) : recover === "legacy" ? (
        <KeyRecovery
          initial={getValues("identifier")}
          back={() => setRecover(undefined)}
          byEmail={() => setRecover("email")}
        />
      ) : (
        <form className="stack card" onSubmit={submit}>
          <fieldset className="auth-inputs" disabled={isSubmitting}>
            <div className="auth-fields">
              {signup ? (
                <>
                  {fields.map(([key, label, auto]) => (
                    <label key={key}>
                      {label}
                      <input
                        {...register(key)}
                        required
                        autoComplete={auto}
                        aria-invalid={Boolean(errors[key])}
                      />
                      {errors[key] && (
                        <span className="error" role="alert">
                          {errors[key].message}
                        </span>
                      )}
                    </label>
                  ))}
                  <label>
                    Пол
                    <select
                      aria-label="Пол"
                      required
                      defaultValue=""
                      {...register("gender")}
                    >
                      <option disabled value="">
                        Избери
                      </option>
                      <option value="female">Жена</option>
                      <option value="male">Мъж</option>
                    </select>
                  </label>
                  <label className="signup-email">
                    Имейл
                    <input
                      type="email"
                      autoComplete="email"
                      autoCapitalize="none"
                      spellCheck={false}
                      required
                      maxLength={254}
                      aria-invalid={Boolean(errors.email)}
                      {...register("email", {
                        onChange: () => {
                          setConflict("");
                          setReleased(false);
                          setError(undefined);
                        },
                      })}
                    />
                    {errors.email && (
                      <span className="error" role="alert">
                        {errors.email.message}
                      </span>
                    )}
                  </label>
                </>
              ) : (
                <label>
                  Потребителско име или имейл
                  <input
                    required
                    autoComplete="username"
                    autoCapitalize="none"
                    spellCheck={false}
                    {...register("identifier")}
                    placeholder="@hrh.... или name@example.com"
                    autoCorrect="off"
                    maxLength={254}
                  />
                  {errors.identifier && (
                    <span className="error" role="alert">
                      {errors.identifier.message}
                    </span>
                  )}
                </label>
              )}
              <PasswordField
                {...register("password")}
                autoComplete={signup ? "new-password" : "current-password"}
                error={errors.password?.message}
                aria-describedby={signup ? "password-hint" : undefined}
              />
              {signup ? (
                <p id="password-hint">Поне 8 знака.</p>
              ) : (
                <button
                  className="quiet justify-self-end"
                  type="button"
                  disabled={isSubmitting}
                  onClick={() => {
                    setError(undefined);
                    setRecover("email");
                  }}
                >
                  Забравена парола?
                </button>
              )}
            </div>
            {signup && (
              <AvatarPicker
                value={avatarId}
                onChange={(id: number) => {
                  setAvatarId(id);
                  setError(undefined);
                }}
              />
            )}
          </fieldset>
          <Feedback
            error={error}
            success={
              released
                ? "Имейлът е свободен. Вече можеш да създадеш акаунта си."
                : undefined
            }
          />
          {conflict && (
            <EmailRelease
              email={conflict}
              onReleased={() => {
                setConflict("");
                setError(undefined);
                setReleased(true);
              }}
            />
          )}
          <button disabled={isSubmitting}>
            {isSubmitting ? "Момент…" : signup ? "Създай акаунт" : "Влез"}{" "}
            <ArrowRight />
          </button>
          <Link
            className="link mx-auto"
            to={signup ? "/login" : "/register"}
            state={state}
            replace
          >
            {signup ? "Вход" : "Създай акаунт"}
          </Link>
        </form>
      )}
    </dialog>
  );
}

function RegistrationCode({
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
  const [wait, setWait] = useState(challenge.retry_after);
  const [checking, setChecking] = useState(false);
  const [error, setError] = useState<Error>();
  useEffect(() => setWait(challenge.retry_after), [challenge]);
  useEffect(() => {
    if (!wait) return;
    const id = setTimeout(() => setWait(wait - 1), 1000);
    return () => clearTimeout(id);
  }, [wait]);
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

function KeyRecovery({
  initial,
  back,
  byEmail,
}: {
  initial?: string;
  back: () => void;
  byEmail: () => void;
}) {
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
          await api(
            "/auth/recover",
            "POST",
            Object.fromEntries(data),
            controller.current.signal,
          );
          await client.invalidateQueries({ queryKey: ["/me"] });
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

function Recovery({
  back,
  initial,
  byKey,
}: {
  back: () => void;
  initial?: string;
  byKey: () => void;
}) {
  const [address, setAddress] = useState(() => emailInput(initial));
  const [challenge, setChallenge] = useState<Challenge>();
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<Error>();
  const [wait, setWait] = useState(0);
  const request = useRef<AbortController | null>(null);
  const nav = useNavigate();
  useEffect(() => () => request.current?.abort(), []);
  useEffect(() => {
    if (!wait) return;
    const timer = setTimeout(() => setWait(wait - 1), 1000);
    return () => clearTimeout(timer);
  }, [wait]);
  async function submit(data?: FormData) {
    if (busy) return;
    setError(undefined);
    const controller = new AbortController();
    request.current = controller;
    setBusy(true);
    try {
      if (!data || !challenge) {
        const next = await api<Challenge>(
          "/auth/reset/start",
          "POST",
          { email: address.trim() },
          controller.signal,
        );
        setChallenge(next);
        setWait(next.retry_after);
      } else {
        const password = String(data.get("password"));
        if (Array.from(password).length < 8)
          throw new Error("Паролата трябва да съдържа поне 8 знака.");
        await api(
          "/auth/reset/verify",
          "POST",
          {
            challenge_id: challenge.challenge_id,
            code: data.get("code"),
            password,
          },
          controller.signal,
        );
        await client.invalidateQueries({ queryKey: ["/me"] });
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

import type { components } from "./api/generated/types";
import { useEffect, useLayoutEffect, useRef, useState } from "react";
import { Link, Outlet, useLocation, useNavigate } from "react-router-dom";
import { ArrowRight, MailCheck, X } from "lucide-react";
import { z } from "zod";
import { useForm } from "react-hook-form";
import { zodResolver } from "@hookform/resolvers/zod";
import { api, ApiError, client } from "./api";
import { PasswordField } from "./PasswordField";
import { Feedback } from "./ui";
import { Winter } from "./Winter";
import { Snowfall } from "./Snowfall";
import { AvatarPicker } from "./Avatar";
import { Logo } from "./Logo";

export function Home() {
  return (
    <main className="welcome">
      <Winter />
      <div className="intro">
        <h1>
          <Logo />
        </h1>
        <p className="tagline">One bite. One fortune.</p>
        <p className="motto">Коледни късмети</p>
        <div className="actions">
          <Link
            to="/login"
            state={{ trigger: "login" }}
            id="login-link"
            className="btn"
            aria-haspopup="dialog"
          >
            Вход <ArrowRight />
          </Link>
          <Link
            to="/register"
            state={{ trigger: "register" }}
            id="register-link"
            className="btn secondary"
            aria-haspopup="dialog"
          >
            Създай акаунт
          </Link>
        </div>
      </div>
      <Snowfall />
      <Outlet />
    </main>
  );
}

const fields = [
  ["first_name", "Собствено име", "given-name"],
  ["middle_name", "Бащино име", "additional-name"],
  ["last_name", "Фамилия", "family-name"],
  ["email", "Имейл", "email"],
] as const;
const name = z.string().trim().min(1, "Въведи име.").max(80, "До 80 знака.");
const schema = z.object({
  first_name: name.optional(),
  middle_name: name.optional(),
  last_name: name.optional(),
  email: z.string().trim().min(1, "Въведи имейл или потребителско име."),
  password: z
    .string()
    .refine(
      (value) => Array.from(value).length >= 8,
      "Използвай поне 8 знака.",
    ),
});
type Challenge = components["schemas"]["Challenge"];
export function Auth({ signup }: { signup: boolean }) {
  const {
    register,
    handleSubmit,
    formState: { errors, isSubmitting },
    getValues,
  } = useForm<z.infer<typeof schema>>({ resolver: zodResolver(schema) });
  const [challenge, setChallenge] = useState<Challenge>();
  const [wait, setWait] = useState(0);
  const [error, setError] = useState<Error>();
  const [recover, setRecover] = useState(false);
  const [otp, setOtp] = useState("");
  const [avatarId, setAvatarId] = useState<number>();
  const dialog = useRef<HTMLDialogElement>(null);
  const request = useRef<AbortController | null>(null);
  const nav = useNavigate();
  const { state } = useLocation();
  const trigger = state?.trigger;
  const fromHome = trigger === "login" || trigger === "register";
  const title = recover
    ? "Забравена парола"
    : challenge
      ? "Провери пощата си"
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
  }, [challenge, recover]);
  function beginRequest() {
    request.current?.abort();
    request.current = new AbortController();
    return request.current.signal;
  }

  const path = "/auth/" + (signup ? "register" : "login");
  useEffect(() => {
    if (wait) {
      const timer = setTimeout(() => setWait(wait - 1), 1000);
      return () => clearTimeout(timer);
    }
  }, [wait]);
  const send = async (data: z.infer<typeof schema>) => {
    setError(undefined);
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
      const { password, ...registration } = data;
      const next = await api<Challenge | components["schemas"]["Identity"]>(
        path + "/start",
        "POST",
        signup
          ? { ...registration, avatar_id: avatarId }
          : { identifier: data.email, password },
        beginRequest(),
      );
      if ("username" in next) {
        await client.invalidateQueries({ queryKey: ["/me"] });
        nav("/groups", { replace: true });
        return;
      }

      setChallenge(next);
      setWait(next.retry_after);
      setOtp("");
    } catch (e) {
      setError(e as Error);
    }
  };
  const submit = handleSubmit(async (data) => {
    if (!challenge) return send(data);
    const { email: _, ...names } = data;
    setError(undefined);
    try {
      await api(
        path + "/verify",
        "POST",
        {
          ...names,
          ...(signup ? { avatar_id: avatarId } : {}),
          challenge_id: challenge.challenge_id,
          code: otp,
        },
        beginRequest(),
      );
      await client.invalidateQueries({ queryKey: ["/me"] });
      nav("/groups", { replace: true });
    } catch (e) {
      setError(e as Error);
    }
  });
  return (
    <dialog
      className={"auth" + (signup && !challenge ? " signup" : "")}
      aria-labelledby="auth-title"
      ref={dialog}
      onCancel={(event) => {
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
        {challenge && <MailCheck aria-hidden="true" />}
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
      {recover ? (
        <Recovery
          email={getValues("email") || ""}
          back={() => setRecover(false)}
        />
      ) : (
        <form className="stack card" onSubmit={submit}>
          {challenge ? (
            <>
              <p>
                Въведи шестцифрения код от имейла за <b>{getValues("email")}</b>
                . Той важи {Math.ceil(challenge.expires_in / 60)} минути.
              </p>
              <label>
                Код от имейла
                <input
                  autoFocus
                  autoComplete="one-time-code"
                  inputMode="numeric"
                  pattern="[0-9]{6}"
                  maxLength={6}
                  required
                  value={otp}
                  onChange={(e) => setOtp(e.target.value)}
                />
              </label>
            </>
          ) : (
            <>
              <p>
                {signup
                  ? "Ще ти изпратим код за потвърждение на имейла."
                  : "След 7 дни без активност ще поискаме и код по имейл."}
              </p>
              <fieldset className="auth-inputs" disabled={isSubmitting}>
                <div className="auth-fields">
                  {fields
                    .filter(([k]) => signup || k === "email")
                    .map(([key, label, auto]) => (
                      <label key={key}>
                        {signup ? label : "Имейл или потребителско име"}
                        <input
                          {...register(key)}
                          required
                          autoComplete={signup ? auto : "username"}
                          type={signup && key === "email" ? "email" : "text"}
                          aria-invalid={Boolean(errors[key])}
                        />
                        {errors[key] && (
                          <span className="error" role="alert">
                            {errors[key].message}
                          </span>
                        )}
                      </label>
                    ))}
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
                        setRecover(true);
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
            </>
          )}
          <Feedback error={error} />
          {signup &&
            challenge &&
            error instanceof ApiError &&
            error.status === 409 && (
              <Link className="btn secondary" to="/login" state={state} replace>
                Вход
              </Link>
            )}
          <button disabled={isSubmitting}>
            {isSubmitting
              ? "Момент…"
              : challenge
                ? "Потвърди"
                : signup
                  ? "Изпрати код"
                  : "Влез"}{" "}
            <ArrowRight />
          </button>
          {challenge ? (
            <div className="row spread">
              <button
                type="button"
                className="quiet"
                disabled={isSubmitting}
                onClick={() => {
                  setChallenge(undefined);
                  setError(undefined);
                }}
              >
                Промени данните
              </button>
              <button
                type="button"
                className="quiet"
                onClick={handleSubmit(send)}
                disabled={wait > 0 || isSubmitting}
              >
                Изпрати отново {wait > 0 && "(" + wait + ")"}
              </button>
            </div>
          ) : (
            <Link
              className="link mx-auto"
              to={signup ? "/login" : "/register"}
              state={state}
              replace
            >
              {signup ? "Вход" : "Създай акаунт"}
            </Link>
          )}
        </form>
      )}
    </dialog>
  );
}

function Recovery({ email, back }: { email: string; back: () => void }) {
  const [address, setAddress] = useState(
    email.includes("@") && !email.startsWith("@") ? email : "",
  );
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
          <p>Въведи имейла, с който си се регистрирал.</p>
          <label>
            Имейл
            <input
              type="email"
              autoComplete="email"
              value={address}
              required
              onChange={(ev) => setAddress(ev.target.value)}
            />
          </label>
        </>
      ) : (
        <>
          <p>
            Ако има профил с адрес <strong>{address}</strong>, ще получиш код.
            Той важи {Math.ceil(challenge.expires_in / 60)} минути.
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
      <button
        className="quiet"
        type="button"
        disabled={busy}
        onClick={() => {
          if (challenge) {
            setChallenge(undefined);
            setError(undefined);
          } else back();
        }}
      >
        {challenge ? "Промени имейла" : "Обратно към входа"}
      </button>
    </form>
  );
}

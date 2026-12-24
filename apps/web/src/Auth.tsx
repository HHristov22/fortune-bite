import type { components } from "./api/generated/types";
import { useEffect, useState } from "react";
import { Link, useNavigate } from "react-router-dom";
import { ArrowRight, Eye, EyeOff, MailCheck } from "lucide-react";
import { z } from "zod";
import { useForm } from "react-hook-form";
import { zodResolver } from "@hookform/resolvers/zod";
import { api, ApiError, client } from "./api";
import { Back, Feedback } from "./ui";
import { Winter } from "./Winter";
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
          <Link to="/login" className="btn">
            Вход <ArrowRight />
          </Link>
          <Link to="/register" className="btn secondary">
            Създай акаунт
          </Link>
        </div>
      </div>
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
  const [visible, setVisible] = useState(false);
  const [otp, setOtp] = useState("");
  const nav = useNavigate();
  const path = "/auth/" + (signup ? "register" : "login");
  useEffect(() => {
    if (wait) {
      const timer = setTimeout(() => setWait(wait - 1), 1000);
      return () => clearTimeout(timer);
    }
  }, [wait]);
  const send = async (data: z.infer<typeof schema>) => {
    setError(undefined);
    try {
      const { password, ...registration } = data;
      const next = await api<Challenge | components["schemas"]["Identity"]>(
        path + "/start",
        "POST",
        signup ? registration : { identifier: data.email, password },
      );
      if ("username" in next) {
        await client.invalidateQueries({ queryKey: ["/me"] });
        nav("/groups", { replace: true });
        return;
      }
      setVisible(false);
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
      await api(path + "/verify", "POST", {
        ...names,
        challenge_id: challenge.challenge_id,
        code: otp,
      });
      await client.invalidateQueries({ queryKey: ["/me"] });
      nav("/groups", { replace: true });
    } catch (e) {
      setError(e as Error);
    }
  });
  return (
    <main className="welcome">
      <Winter />
      <div className="auth stack">
        <Back>Начало</Back>
        <form className="stack card" onSubmit={submit}>
          {challenge ? (
            <>
              <MailCheck size={36} />
              <h1>Провери пощата си</h1>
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
              <h1>{signup ? "Създай акаунт" : "Вход"}</h1>
              <p>
                {signup
                  ? "Ще ти изпратим код за потвърждение на имейла."
                  : "След 7 дни без активност ще поискаме и код по имейл."}
              </p>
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
              <div>
                <label htmlFor="password">Парола</label>
                <div className="password-field">
                  <input
                    id="password"
                    type={visible ? "text" : "password"}
                    autoComplete={signup ? "new-password" : "current-password"}
                    required
                    {...register("password")}
                    aria-invalid={Boolean(errors.password)}
                    aria-describedby="password-hint"
                  />
                  <button
                    type="button"
                    className="quiet"
                    aria-label={visible ? "Скрий паролата" : "Покажи паролата"}
                    aria-controls="password"
                    onClick={() => setVisible((v) => !v)}
                  >
                    {visible ? (
                      <EyeOff aria-hidden="true" />
                    ) : (
                      <Eye aria-hidden="true" />
                    )}
                  </button>
                </div>
                {errors.password && (
                  <span className="error" role="alert">
                    {errors.password.message}
                  </span>
                )}
              </div>
              <p id="password-hint">
                {signup
                  ? "Избери парола с поне 8 знака."
                  : "Ако профилът ти още няма парола, въведи нова с поне 8 знака и я потвърди с код по имейл."}
              </p>
            </>
          )}
          <Feedback error={error} />
          {signup &&
            challenge &&
            error instanceof ApiError &&
            error.status === 409 && (
              <Link className="btn secondary" to="/login">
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
            <Link className="link mx-auto" to={signup ? "/login" : "/register"}>
              {signup ? "Вход" : "Създай акаунт"}
            </Link>
          )}
        </form>
      </div>
    </main>
  );
}

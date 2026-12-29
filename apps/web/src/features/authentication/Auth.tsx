import { useAccountCache } from "./queries";
import { startSignup, completeSignup, login } from "./api";
import { useLayoutEffect, useRef, useState } from "react";
import { Link, useLocation, useNavigate } from "react-router-dom";
import { ArrowRight, X } from "lucide-react";
import { useForm } from "react-hook-form";
import { zodResolver } from "@hookform/resolvers/zod";
import { ApiError } from "../../shared/api/client";
import { EmailRelease } from "./EmailRelease";
import { Feedback } from "../../shared/components/ui";
import { CredentialsFields } from "./CredentialsFields";
import {
  type Credentials,
  schema,
  signupDetails,
  type PendingSignup,
} from "./schema";
import { RegistrationCode } from "./RegistrationCode";
import { KeyRecovery } from "./KeyRecovery";
import { Recovery } from "./Recovery";

export function Auth({
  signup,
  onCreated,
}: {
  signup: boolean;
  onCreated?: () => void;
}) {
  const account = useAccountCache();
  const {
    register,
    handleSubmit,
    formState: { errors, isSubmitting },
    getValues,
  } = useForm<Credentials>({ resolver: zodResolver(schema) });
  const [error, setError] = useState<Error>();
  const [pending, setPending] = useState<PendingSignup>();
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
        const details = signupDetails.parse({ ...data, avatar_id: avatarId });
        const challenge = await startSignup(details, beginRequest());
        setPending({ details, challenge });
        return;
      }
      await login(
        { identifier: data.identifier ?? "", password: data.password },
        beginRequest(),
      );
      await account.reload();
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
          email={pending.details.email}
          challenge={pending.challenge}
          back={() => setPending(undefined)}
          resend={submit}
          busy={isSubmitting}
          resendError={error}
          verify={async (code) => {
            await completeSignup(
              {
                ...pending.details,
                password: getValues("password"),
                challenge_id: pending.challenge.challenge_id,
                code,
              },
              beginRequest(),
            );
            onCreated?.();
            await account.reload();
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
          <CredentialsFields
            signup={signup}
            register={register}
            errors={errors}
            isSubmitting={isSubmitting}
            avatarId={avatarId}
            onAvatarChange={(id) => {
              setAvatarId(id);
              setError(undefined);
            }}
            onEmailChange={() => {
              setConflict("");
              setReleased(false);
              setError(undefined);
            }}
            recover={() => {
              setError(undefined);
              setRecover("email");
            }}
          />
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

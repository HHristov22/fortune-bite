import { useAccountCache } from "../authentication/queries";
import { editProfile, type Profile } from "./api";
import { useState } from "react";
import { PasswordField } from "../../shared/components/PasswordField";
import { ApiError, useAction } from "../../shared/api/client";
import { EmailRelease } from "../authentication/EmailRelease";
import { Feedback } from "../../shared/components/ui";

export function Details({
  me,
  required,
  done,
}: {
  me: Profile;
  required: boolean;
  done: () => void;
}) {
  const account = useAccountCache();
  const [released, setReleased] = useState(false);
  const update = useAction(
    async (data: FormData) => {
      const gender = data.get("gender");
      if (gender !== "male" && gender !== "female")
        throw new Error("Избери пол.");
      return editProfile({
        gender,
        email: String(data.get("email")),
        password: String(data.get("password")),
      });
    },
    (profile) => {
      account.replace(profile);
      done();
    },
  );
  return (
    <form
      className="stack entry"
      onSubmit={(ev) => {
        ev.preventDefault();
        setReleased(false);
        update.mutate(new FormData(ev.currentTarget));
      }}
    >
      <h3>{required ? "Допълни профила си" : "Редактирай профила"}</h3>
      <label>
        Пол
        <select
          aria-label="Пол"
          required
          name="gender"
          defaultValue={me.gender ?? ""}
        >
          <option value="" disabled>
            Избери
          </option>
          <option value="female">Жена</option>
          <option value="male">Мъж</option>
        </select>
      </label>
      <label>
        Имейл
        <input
          type="email"
          autoComplete="email"
          name="email"
          required
          readOnly={me.email_verified}
          maxLength={254}
          defaultValue={me.email ?? ""}
          onChange={() => {
            update.reset();
            setReleased(false);
          }}
        />
      </label>
      <PasswordField
        name="password"
        autoComplete="current-password"
        label="Текуща парола"
      />
      <Feedback
        error={update.error}
        success={
          released
            ? "Имейлът е свободен. Запази промените в профила си."
            : undefined
        }
      />
      {!me.email_verified &&
        update.error instanceof ApiError &&
        update.error.status === 409 &&
        update.variables && (
          <EmailRelease
            email={String(update.variables.get("email"))}
            onReleased={() => {
              update.reset();
              setReleased(true);
            }}
          />
        )}
      <div className="row">
        <button disabled={update.isPending}>Запази</button>
        {!required && (
          <button
            className="quiet"
            type="button"
            disabled={update.isPending}
            onClick={done}
          >
            Отказ
          </button>
        )}
      </div>
    </form>
  );
}

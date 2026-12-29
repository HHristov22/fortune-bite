import type { FieldErrors, UseFormRegister } from "react-hook-form";
import { fields, type Credentials } from "./schema";
import { PasswordField } from "../../shared/components/PasswordField";
import { AvatarPicker } from "../../shared/components/Avatar";

type Props = {
  signup: boolean;
  register: UseFormRegister<Credentials>;
  errors: FieldErrors<Credentials>;
  isSubmitting: boolean;
  avatarId?: number;
  onAvatarChange: (id: number) => void;
  onEmailChange: () => void;
  recover: () => void;
};

export function CredentialsFields({
  signup,
  register,
  errors,
  isSubmitting,
  avatarId,
  onAvatarChange,
  onEmailChange,
  recover,
}: Props) {
  return (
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
                  onChange: onEmailChange,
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
            onClick={recover}
          >
            Забравена парола?
          </button>
        )}
      </div>
      {signup && <AvatarPicker value={avatarId} onChange={onAvatarChange} />}
    </fieldset>
  );
}

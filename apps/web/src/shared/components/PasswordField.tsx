import { useId, useState, type ComponentProps } from "react";
import { Eye, EyeOff } from "lucide-react";

type Props = ComponentProps<"input"> & { label?: string; error?: string };

export function PasswordField({ label = "Парола", error, ...input }: Props) {
  const id = useId();
  const [visible, setVisible] = useState(false);
  return (
    <div className="auth-password">
      <label htmlFor={id}>{label}</label>
      <div className="password-field">
        <input
          {...input}
          id={id}
          type={visible ? "text" : "password"}
          required
          aria-invalid={Boolean(error)}
          aria-describedby={error ? id + "-error" : input["aria-describedby"]}
        />
        <button
          type="button"
          className="quiet"
          aria-label={visible ? "Скрий паролата" : "Покажи паролата"}
          aria-controls={id}
          onClick={() => setVisible((v) => !v)}
        >
          {visible ? <EyeOff aria-hidden="true" /> : <Eye aria-hidden="true" />}
        </button>
      </div>
      {error && (
        <span id={id + "-error"} className="error" role="alert">
          {error}
        </span>
      )}
    </div>
  );
}

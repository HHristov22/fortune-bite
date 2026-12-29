import { useEffect, useRef, useState, type ReactNode } from "react";
import { Link } from "react-router-dom";
import { ArrowLeft, Check, Copy, X } from "lucide-react";
export function Feedback({
  error,
  busy,
  success,
}: {
  error?: Error | null;
  busy?: boolean;
  success?: string;
}) {
  return error ? (
    <p className="error" role="alert">
      {error.message}
    </p>
  ) : busy ? (
    <p role="status">Зареждане…</p>
  ) : success ? (
    <p className="success" role="status">
      {success}
    </p>
  ) : null;
}
export function Back({
  to = "/",
  children = "Назад",
}: {
  to?: string;
  children?: ReactNode;
}) {
  return (
    <Link className="link" to={to}>
      <ArrowLeft />
      {children}
    </Link>
  );
}
export function Clipboard({ value }: { value: string }) {
  const [state, set] = useState("");
  return (
    <>
      <button
        type="button"
        className="quiet"
        onClick={async () => {
          try {
            await navigator.clipboard.writeText(value);
            set("Копирано");
          } catch {
            set("Копирай ръчно");
          }
        }}
      >
        {state === "Копирано" ? <Check /> : <Copy />}
        <span aria-live="polite">{state || "Копирай"}</span>
      </button>
    </>
  );
}
export function Modal({
  title,
  children,
  onClose,
  closeDisabled = false,
}: {
  title: string;
  children: ReactNode;
  onClose: () => void;
  closeDisabled?: boolean;
}) {
  const ref = useRef<HTMLDialogElement>(null);
  useEffect(() => {
    const dialog = ref.current!;
    const trigger = document.activeElement;
    dialog.showModal();
    return () => {
      dialog.close();
      if (trigger instanceof HTMLElement && trigger.isConnected)
        trigger.focus({ preventScroll: true });
    };
  }, []);
  return (
    <dialog
      aria-label={title}
      ref={ref}
      onCancel={(e) => {
        e.preventDefault();
        if (!closeDisabled) onClose();
      }}
    >
      <div className="dialog-heading">
        <h2>{title}</h2>
        <button
          className="quiet"
          type="button"
          aria-label="Затвори"
          disabled={closeDisabled}
          onClick={onClose}
        >
          <X />
        </button>
      </div>
      {children}
    </dialog>
  );
}

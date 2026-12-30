import { useFeedback } from "./useFeedback";
import { createPortal } from "react-dom";
import { useEffect, useRef } from "react";
import { ArrowRight, CircleCheck, X } from "lucide-react";
import type { components } from "../../api/generated/types";
import { type Kind, type Area, categories, areas, fields } from "./form";
import { Ornaments } from "./Ornaments";
import "./feedback.css";

type Props = {
  me: components["schemas"]["Profile"];
  open: boolean;
  close: () => void;
};
export function FeedbackDialog({ me, open, close }: Props) {
  const dialog = useRef<HTMLDialogElement>(null);
  const {
    kind,
    select,
    rating,
    rate,
    area,
    locate,
    drafts,
    setDrafts,
    busy,
    error,
    setError,
    sent,
    setSent,
    form,
    missingArea,
    submit,
  } = useFeedback(me);
  const { label, placeholder, help } = fields(kind, rating);

  useEffect(() => {
    if (!open) {
      setSent("");
      return;
    }
    const node = dialog.current!;
    node.showModal();
    const viewport = window.visualViewport;
    const resize = () => {
      if (!viewport) return;
      node.style.height = viewport.height + "px";
      node.style.top = viewport.offsetTop + "px";
    };
    resize();
    viewport?.addEventListener("resize", resize);
    viewport?.addEventListener("scroll", resize);
    return () => {
      viewport?.removeEventListener("resize", resize);
      viewport?.removeEventListener("scroll", resize);
      node.close();
    };
  }, [open]);
  useEffect(() => {
    if (sent && !open) setSent("");
    if (sent && open)
      dialog.current
        ?.querySelector<HTMLButtonElement>(".fb-sent button")
        ?.focus();
  }, [sent, open]);

  if (!open) return null;
  return createPortal(
    <dialog
      id="fb-feedback-dialog"
      ref={dialog}
      className="feedback-ui"
      aria-labelledby="fb-modal-title"
      onCancel={(e) => {
        e.preventDefault();
        close();
      }}
      onClick={(e) => {
        if (e.target === e.currentTarget) close();
      }}
    >
      <div className="fb-pop">
        <div className="fb-section-head">
          <h2 id="fb-modal-title">Обратна връзка</h2>
          <button
            className="fb-x"
            type="button"
            aria-label="Затвори прозореца"
            onClick={close}
          >
            <X aria-hidden="true" />
          </button>
        </div>
        {sent ? (
          <div className="fb-sent">
            <div role="status">
              <CircleCheck aria-hidden="true" />
              <h3>{sent}</h3>
              <p>Ще получиш потвърждение на имейла от профила си.</p>
            </div>
            <button className="fb-go" type="button" onClick={close}>
              Готово
            </button>
          </div>
        ) : (
          <form noValidate onSubmit={submit} aria-busy={busy}>
            <fieldset disabled={busy}>
              <div
                className="fb-choices"
                role="group"
                aria-label="Какво искаш да споделиш?"
              >
                {(Object.keys(categories) as Kind[]).map((k) => {
                  const { icon: Icon, name } = categories[k];
                  return (
                    <button
                      type="button"
                      key={k}
                      aria-pressed={k === kind}
                      onClick={() => {
                        select(k);
                        setError("");
                      }}
                    >
                      <Icon aria-hidden="true" />
                      {name}
                    </button>
                  );
                })}
              </div>
              {kind === "opinion" && (
                <Ornaments
                  rating={rating}
                  choose={(n) => {
                    rate(n);
                    setError("");
                  }}
                />
              )}
              {kind === "problem" && (
                <>
                  <label className="fb-field" htmlFor="fb-area">
                    Къде се случи?
                  </label>
                  <select
                    id="fb-area"
                    required
                    value={area}
                    aria-describedby="fb-error"
                    onChange={(e) => {
                      locate(e.target.value as Area | "");
                      setError("");
                    }}
                  >
                    <option value="" disabled>
                      Избери категория
                    </option>
                    {Object.entries(areas).map(([v, name]) => (
                      <option key={v} value={v}>
                        {name}
                      </option>
                    ))}
                  </select>
                </>
              )}
              <label className="fb-field" htmlFor="fb-message">
                {label}
                {kind === "opinion" && (
                  <>
                    {" "}
                    <small>(по желание)</small>
                  </>
                )}
              </label>
              <textarea
                id="fb-message"
                key={kind}
                value={drafts[kind]}
                onChange={(e) => {
                  setDrafts({ ...drafts, [kind]: e.target.value });
                  setError("");
                }}
                required={kind !== "opinion"}
                maxLength={800}
                rows={kind === "idea" ? 5 : 3}
                placeholder={placeholder}
                aria-describedby={help ? "fb-tip fb-error" : "fb-error"}
              />
              {help && (
                <p className="fb-help" id="fb-tip">
                  {help}
                </p>
              )}
              <p role="alert" className="fb-err" id="fb-error">
                {error}
              </p>
              <button
                className="fb-go"
                type="submit"
                disabled={busy || missingArea}
              >
                {busy ? "Изпращане…" : form.send}
                <ArrowRight aria-hidden="true" />
              </button>
            </fieldset>
          </form>
        )}
      </div>
    </dialog>,
    document.body,
  );
}

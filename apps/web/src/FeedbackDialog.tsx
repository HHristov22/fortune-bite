import { createPortal } from "react-dom";
import { useEffect, useRef, useState, type FormEvent } from "react";
import {
  ArrowRight,
  CircleCheck,
  Heart,
  Lightbulb,
  Wrench,
  X,
} from "lucide-react";
import { api, ApiError } from "./api";
import type { components } from "./api/generated/types";
import "./feedback.css";

type Input = components["schemas"]["FeedbackInput"];
type Kind = Input["kind"];
type Area = NonNullable<Input["area"]>;
const categories = {
  opinion: {
    name: "Мнение",
    icon: Heart,
    send: "Изпрати мнение",
    success: "Благодарим за мнението!",
    empty: "Избери оценка или напиши няколко думи.",
  },
  idea: {
    name: "Идея",
    icon: Lightbulb,
    send: "Изпрати идея",
    success: "Благодарим за идеята!",
    empty: "Опиши идеята си с няколко думи.",
  },
  problem: {
    name: "Проблем",
    icon: Wrench,
    send: "Съобщи за проблема",
    success: "Благодарим, че ни съобщи!",
    empty: "Опиши какво се случи, за да можем да проверим.",
  },
};
const ratings = [
  "Загоря баницата!",
  "Нещо ми липсваше",
  "Горе-долу",
  "Хареса ми!",
  "Искам още едно парче!",
];
const areas: Record<Area, string> = {
  login: "Вход или регистрация",
  table: "Създаване на трапеза",
  invite: "Покани и кодове",
  add: "Добавяне на късмет",
  draw: "Теглене на късмет",
  voice: "Четене на глас",
  profile: "Моят профил",
  other: "Друго",
};
const blank = { opinion: "", idea: "", problem: "" };

function fields(kind: Kind, rating: number) {
  if (kind === "problem")
    return {
      label: "Какво се обърка?",
      placeholder: "Опиши какво се случи и какво очакваше да стане.",
      help: "Не включвай пароли или кодове за покани.",
    };
  if (kind === "idea")
    return {
      label: "Какво да добавим?",
      placeholder: "Би било хубаво да мога да…",
      help: "",
    };
  return {
    label: !rating
      ? "Коментар за баницата"
      : rating < 3
        ? "Какво те затрудни?"
        : rating === 3
          ? "Какво да подобрим?"
          : "Какво ти хареса най-много?",
    placeholder: !rating
      ? "Какво ти хареса или какво да подобрим?"
      : rating < 4
        ? "Разкажи ни с няколко думи…"
        : "Усмихна ме…",
    help: "Можеш да оставиш оценка, коментар или и двете.",
  };
}
function Ornaments({
  rating,
  choose,
}: {
  rating: number;
  choose: (n: number) => void;
}) {
  return (
    <>
      <h3 className="fb-question">Как беше баницата?</h3>
      <div className="fb-faces" role="group" aria-label="Оценка по желание">
        {ratings.map((label, i) => (
          <button
            type="button"
            key={label}
            className="fb-face"
            aria-label={label}
            aria-pressed={rating === i + 1}
            onClick={() => choose(rating === i + 1 ? 0 : i + 1)}
          >
            <span className="fb-ball" aria-hidden="true">
              <i />
              <b />
              <em />
            </span>
          </button>
        ))}
      </div>
      <div className="fb-scale" aria-live="polite">
        {rating ? ratings[rating - 1] : ""}
      </div>
    </>
  );
}

type Props = {
  me: components["schemas"]["Profile"];
  open: boolean;
  close: () => void;
};
export function FeedbackDialog({ me, open, close }: Props) {
  const [kind, select] = useState<Kind>("opinion");
  const [rating, rate] = useState(0);
  const [area, locate] = useState<Area | "">("");
  const [drafts, setDrafts] = useState(blank);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const [sent, setSent] = useState("");
  const submitting = useRef(false);
  const attempts = useRef<Partial<Record<Kind, Input>>>({});
  const dialog = useRef<HTMLDialogElement>(null);
  const form = categories[kind];
  const missingArea = kind === "problem" && !area;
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

  async function submit(event: FormEvent) {
    event.preventDefault();
    if (submitting.current) return;
    if (missingArea) {
      setError("Избери категория за проблема.");
      dialog.current?.querySelector("select")?.focus();
      return;
    }
    const message = drafts[kind].trim();
    if (!message && !(kind === "opinion" && rating)) {
      setError(form.empty);
      dialog.current?.querySelector("textarea")?.focus();
      return;
    }
    if (!me.email || !me.gender) {
      setError("Попълни профила си, за да изпратиш отзива.");
      return;
    }
    if (!me.email_verified) {
      setError("Потвърди имейла си в „Моят профил“, за да изпратиш отзива.");
      return;
    }
    const previous = attempts.current[kind];
    const input: Input = {
      kind,
      message,
      request_id: previous?.request_id ?? crypto.randomUUID(),
      ...(kind === "opinion" && rating ? { rating } : {}),
      ...(kind === "problem" && area ? { area } : {}),
    };
    if (
      previous &&
      (previous.message !== input.message ||
        previous.area !== input.area ||
        previous.rating !== input.rating)
    )
      input.request_id = crypto.randomUUID();
    attempts.current[kind] = input;
    submitting.current = true;
    setBusy(true);
    setError("");
    try {
      await api<components["schemas"]["Receipt"]>("/feedback", "POST", input);
      attempts.current = {};
      setDrafts(blank);
      rate(0);
      locate("");
      select("opinion");
      setSent(form.success);
    } catch (e) {
      setError(
        e instanceof ApiError
          ? e.message
          : "Не успяхме да изпратим отзива. Опитай отново.",
      );
    } finally {
      submitting.current = false;
      setBusy(false);
    }
  }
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

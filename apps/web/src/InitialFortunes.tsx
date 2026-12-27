import { useRef, useState } from "react";
import { BookOpen, PencilLine, Plus, Trash2 } from "lucide-react";
import { api, useAction } from "./api";
import type { components } from "./api/generated/types";
import { Feedback } from "./ui";

type Manual = components["schemas"]["ManualFortune"];
type Preview = components["schemas"]["CatalogPreview"];
type Piece = Manual | Preview;
const key = (s: string) =>
  s.normalize("NFC").trim().replace(/\s+/gu, " ").toLowerCase();

export function useInitialFortunes() {
  const [pieces, setPieces] = useState<Piece[]>([]);
  const [display, setDisplay] = useState("");
  const [error, setError] = useState("");
  const editor = useRef<HTMLTextAreaElement>(null);
  const full = pieces.length >= 200;
  const duplicate = (value: string) =>
    pieces.some((p) => key(p.display_text) === key(value));
  const pending: Manual = { display_text: display.trim() };

  function checkText() {
    if (!pending.display_text || !duplicate(pending.display_text)) return true;
    setError("Вече добави този късмет.");
    editor.current?.focus();
    return false;
  }

  function add() {
    if (!pending.display_text || full || !checkText()) return;
    setPieces([...pieces, pending]);
    setDisplay("");
    setError("");
    editor.current?.focus();
  }

  const suggest = useAction(
    () =>
      api<Preview>("/catalog/suggestion", "POST", {
        exclude: pieces.flatMap((p) =>
          "builtin_id" in p ? [p.builtin_id] : [],
        ),
      }),
    (item) => {
      if (
        duplicate(item.display_text) ||
        key(item.display_text) === key(display)
      ) {
        setError("Този късмет вече е в списъка. Опитай пак.");
        return;
      }
      setError("");
      setPieces([...pieces, item]);
    },
  );

  function payload() {
    if (suggest.isPending || !checkText()) return;
    const entries = pending.display_text ? [...pieces, pending] : pieces;
    return entries.map((item) =>
      "builtin_id" in item
        ? { builtin_id: item.builtin_id }
        : { display_text: item.display_text },
    );
  }

  function remove(index: number) {
    setError("");
    setPieces(pieces.filter((_, i) => i !== index));
  }

  const field = (
    <fieldset className="initial-fortunes stack" disabled={suggest.isPending}>
      <legend>
        Късмети в баницата <span aria-live="polite">{pieces.length}</span>
      </legend>
      {pieces.length > 0 && (
        <ol className="piece-list">
          {pieces.map((piece, i) => (
            <li key={piece.display_text}>
              <div>
                <p>{piece.display_text}</p>
                {"builtin_id" in piece && <small>От FortuneBite</small>}
              </div>
              {!("builtin_id" in piece) && !display && (
                <button
                  type="button"
                  className="quiet"
                  aria-label={"Редактирай късмет " + (i + 1)}
                  onClick={() => {
                    setDisplay(piece.display_text);
                    remove(i);
                    editor.current?.focus();
                  }}
                >
                  <PencilLine />
                </button>
              )}
              <button
                type="button"
                className="quiet remove-piece"
                aria-label={"Премахни късмет " + (i + 1)}
                onClick={() => remove(i)}
              >
                <Trash2 />
              </button>
            </li>
          ))}
        </ol>
      )}
      {full ? (
        <p>Баницата е пълна.</p>
      ) : (
        <>
          <label>
            Текст на късмета
            <textarea
              ref={editor}
              rows={3}
              maxLength={400}
              value={display}
              onChange={(e) => {
                setDisplay(e.target.value);
                setError("");
              }}
              placeholder="Например Тази година ще обиколиш света!"
            />
          </label>
          <div className="piece-actions">
            <button type="button" disabled={!display.trim()} onClick={add}>
              <Plus />
              Добави късмет
            </button>
            <button
              type="button"
              className="secondary"
              disabled={pieces.length === 199 && !!pending.display_text}
              onClick={() => suggest.mutate(undefined)}
            >
              <BookOpen />
              Добави от каталога
            </button>
          </div>
        </>
      )}
      {error && (
        <p role="alert" className="error">
          {error}
        </p>
      )}
      <Feedback busy={suggest.isPending} error={suggest.error} />
    </fieldset>
  );
  return { field, payload, busy: suggest.isPending };
}

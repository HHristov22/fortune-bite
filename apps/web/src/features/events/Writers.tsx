import { useQueryClient } from "@tanstack/react-query";
import { useChange } from "../changes";
import { changeWriters, management } from "./api";
import { useState } from "react";
import type { Management } from "../../shared/api/events";
import { Feedback, Modal } from "../../shared/components/ui";

type Rules = Pick<Management, "writer_mode" | "is_owner">;

export function useWriters(e: Rules, stale = false) {
  const [selected, setMode] = useState(e.writer_mode);
  const mode = stale ? e.writer_mode : selected;
  const rules = { writer_mode: mode };
  const field = (
    <fieldset className="stack" disabled={stale}>
      {e.is_owner ? (
        <label>
          Как да добавяме късмети?
          <select
            value={mode}
            onChange={(ev) => setMode(ev.target.value as typeof mode)}
          >
            <option value="review">С моето одобрение</option>
            <option value="all">Свободно</option>
          </select>
        </label>
      ) : (
        <h2>Късмети {mode === "review" ? "с одобрение" : "за всеки"}</h2>
      )}
      <p>
        {mode === "all"
          ? "Всеки на трапезата добавя късмети направо в баницата."
          : e.is_owner
            ? "Ти решаваш кои предложения от гостите да влязат в баницата."
            : "Всеки може да предложи късмет. След одобрение той влиза в баницата."}
      </p>
    </fieldset>
  );
  return { rules, field, reset: () => setMode(e.writer_mode) };
}

export function ChangeWriters({
  event: e,
  close,
}: {
  event: Management;
  close: () => void;
}) {
  const client = useQueryClient();
  // A poll is not consent to apply an older choice to a newer version.
  const [version, setVersion] = useState(e.version);
  const stale = version !== e.version;
  const { rules, field, reset } = useWriters(e, stale);
  const save = useChange(
    (_, refresh) =>
      changeWriters(
        e.id,
        {
          expected_version: version,
          ...rules,
        },
        refresh,
      ),
    (saved) => {
      const queryKey = [management(e.id).path];
      void client.cancelQueries({ queryKey });
      client.setQueryData<Management>(queryKey, (current) =>
        current && saved.version >= current.version
          ? { ...current, ...saved }
          : current,
      );
      close();
    },
  );
  return (
    <Modal title="Късмети в баницата" onClose={close}>
      <div className="stack">
        {field}
        {e.proposals.length > 0 && rules.writer_mode === "all" && (
          <p>Вече изпратените предложения ще изчакат решението ти.</p>
        )}
        {stale ? (
          <>
            <p role="alert">
              Настройките се промениха. В момента е избрано „
              {e.writer_mode === "review" ? "С моето одобрение" : "Свободно"}“.
            </p>
            <button
              type="button"
              disabled={save.isPending}
              onClick={() => {
                save.reset();
                reset();
                setVersion(e.version);
              }}
            >
              Разбрах
            </button>
          </>
        ) : (
          <Feedback error={save.error} />
        )}
        <button
          disabled={save.isPending || stale}
          onClick={() => save.mutate(undefined)}
        >
          Запази избора
        </button>
      </div>
    </Modal>
  );
}

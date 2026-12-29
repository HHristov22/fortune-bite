import { changeWriters } from "./api";
import { useState } from "react";
import { client, useAction } from "../../shared/api/client";
import type { Management } from "../../shared/api/events";
import { Feedback, Modal } from "../../shared/components/ui";

type Rules = Pick<Management, "writer_mode" | "is_owner">;

export function useWriters(e: Rules) {
  const [mode, setMode] = useState(e.writer_mode);
  const rules = { writer_mode: mode };
  const field = (
    <fieldset className="stack">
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
  return { rules, field };
}

export function ChangeWriters({
  event: e,
  close,
}: {
  event: Management;
  close: () => void;
}) {
  const { rules, field } = useWriters(e);
  const save = useAction(
    () =>
      changeWriters(e.id, {
        expected_version: e.version,
        ...rules,
      }),
    (saved) => {
      const queryKey = ["/events/" + e.id + "/manage"];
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
        <Feedback error={save.error} />
        <button
          disabled={save.isPending}
          onClick={() => save.mutate(undefined)}
        >
          Запази избора
        </button>
      </div>
    </Modal>
  );
}

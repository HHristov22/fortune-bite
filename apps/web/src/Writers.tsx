import { useState } from "react";
import { Check, X } from "lucide-react";
import { api, client, useAction } from "./api";
import type { Management, Celebration } from "./Events";
import { Feedback, Modal } from "./ui";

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
      api<Celebration>("/events/" + e.id + "/writers", "PUT", {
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

type Review = Pick<
  Management,
  "id" | "is_owner" | "proposals" | "status" | "count"
>;
type Decision = { id: string; action: "approve" | "reject" | "withdraw" };

export function Proposals({ event: e }: { event: Review }) {
  const review = useAction(({ id, action }: Decision) => {
    const base = "/events/" + e.id + "/proposals/" + id;
    return action === "withdraw"
      ? api(base, "DELETE")
      : api(base + "/" + action, "POST");
  });
  const [expanded, setExpanded] = useState(false);
  if (!e.proposals.length) return null;
  const shown = expanded ? e.proposals : e.proposals.slice(0, 3);
  const full = e.count >= 200;
  const preparing = e.status === "preparing";
  return (
    <section className="card stack">
      <h2>
        {e.is_owner ? "За одобрение" : "Чакат одобрение"} · {e.proposals.length}
      </h2>
      {e.is_owner && (full || preparing) && (
        <p>
          {full
            ? "Баницата е пълна."
            : "Ще можеш да одобриш предложенията след подготовката."}
        </p>
      )}
      <Feedback error={review.error} />
      {shown.map(({ id, display_text, spoken_text, author_username }) => (
        <div className="entry grid gap-2" key={id}>
          <p>{display_text}</p>
          {spoken_text && <p>За прочит · {spoken_text}</p>}
          {e.is_owner && <b>От @{author_username}</b>}
          <div className="row">
            {e.is_owner ? (
              <>
                <button
                  disabled={review.isPending || full || preparing}
                  onClick={() => review.mutate({ id, action: "approve" })}
                >
                  <Check />
                  Одобри
                </button>
                <button
                  className="quiet"
                  disabled={review.isPending}
                  onClick={() => review.mutate({ id, action: "reject" })}
                >
                  <X />
                  Откажи
                </button>
              </>
            ) : (
              <button
                className="quiet"
                disabled={review.isPending}
                onClick={() => review.mutate({ id, action: "withdraw" })}
              >
                Оттегли
              </button>
            )}
          </div>
        </div>
      ))}
      {e.proposals.length > 3 && (
        <button
          className="secondary"
          aria-expanded={expanded}
          onClick={() => setExpanded(!expanded)}
        >
          {expanded ? "Покажи по-малко" : "Виж всички предложения"}
        </button>
      )}
    </section>
  );
}

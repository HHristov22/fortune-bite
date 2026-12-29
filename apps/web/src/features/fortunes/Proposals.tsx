import { useChange } from "../changes";
import { MAX_FORTUNES } from "../../api/generated/limits";
import { reviewProposal } from "./api";
import { useState } from "react";
import { Check, X } from "lucide-react";
import type { Management } from "../../shared/api/events";
import { Feedback } from "../../shared/components/ui";

type Review = Pick<
  Management,
  "id" | "is_owner" | "proposals" | "status" | "count"
>;
type Decision = { id: string; action: "approve" | "reject" | "withdraw" };

export function Proposals({ event: e }: { event: Review }) {
  const review = useChange(({ id, action }: Decision, refresh) => {
    return reviewProposal(e.id, id, action, refresh);
  });
  const [expanded, setExpanded] = useState(false);
  if (!e.proposals.length) return null;
  const shown = expanded ? e.proposals : e.proposals.slice(0, 3);
  const full = e.count >= MAX_FORTUNES;
  return (
    <section className="card stack">
      <h2>
        {e.is_owner ? "За одобрение" : "Чакат одобрение"} · {e.proposals.length}
      </h2>
      {e.is_owner && full && <p>Баницата е пълна.</p>}
      <Feedback error={review.error} />
      {shown.map(({ id, display_text, author_name, source }) => (
        <div className="entry fortune-sheet grid gap-2" key={id}>
          <p>{display_text}</p>
          {source === "builtin" ? (
            <>
              <b>От FortuneBite</b>
              {e.is_owner && <small>Предложено от {author_name}</small>}
            </>
          ) : (
            e.is_owner && <b>От {author_name}</b>
          )}
          <div className="row">
            {e.is_owner ? (
              <>
                <button
                  disabled={review.isPending || full}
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

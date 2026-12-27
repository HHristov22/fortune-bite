import { useState } from "react";
import { useNavigate } from "react-router-dom";
import { api, useAction } from "./api";
import type { components } from "./api/generated/types";
import { Clipboard, Feedback, Modal } from "./ui";

export function DraftCleanup({
  event: e,
}: {
  event: components["schemas"]["Management"];
}) {
  const [confirming, setConfirming] = useState(false);
  const navigate = useNavigate();
  const discard = useAction(
    () =>
      api(
        "/events/" + e.id + "/draft",
        "DELETE",
        undefined,
        undefined,
        e.version,
      ),
    () => navigate("/groups/" + e.group_id, { replace: true }),
  );
  if (!e.is_owner || (e.ends_at && !e.read_only) || e.status === "closed")
    return null;
  return (
    <section className="card stack">
      <h2>Чернова</h2>
      {e.fortunes.map((f) => (
        <div key={f.id} className="row spread">
          <blockquote>{f.display_text}</blockquote>
          <Clipboard value={f.display_text} />
        </div>
      ))}
      {e.proposals.length > 0 && <h3>Предложения ({e.proposals.length})</h3>}
      {e.proposals.map((p) => (
        <div key={p.id} className="row spread">
          <blockquote>{p.display_text}</blockquote>
          <Clipboard value={p.display_text} />
        </div>
      ))}
      <button onClick={() => setConfirming(true)}>Изтрий черновата</button>
      {confirming && (
        <Modal
          title="Да изтрия ли черновата?"
          onClose={() => setConfirming(false)}
        >
          <p>
            „{e.title}“ ще изчезне за всички. Късметите и предложенията в нея ще
            бъдат изтрити завинаги.
          </p>
          <Feedback error={discard.error} />
          <button
            disabled={discard.isPending}
            onClick={() => discard.mutate(undefined)}
          >
            Изтрий завинаги
          </button>
          <button
            disabled={discard.isPending}
            className="secondary"
            onClick={() => setConfirming(false)}
          >
            Отказ
          </button>
        </Modal>
      )}
    </section>
  );
}

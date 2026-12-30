import { useChange } from "../changes";
import { MAX_FORTUNES } from "../../api/generated/limits";
import { removeFortune } from "./api";
import { usePreparation } from "../audio/usePreparation";
import { Recording } from "../audio/Recording";
import { AddFortunes, Editor } from "./FortuneEditor";
import { authorLabel } from "../../shared/authorLabel";
import { useState } from "react";
import { Feedback } from "../../shared/components/ui";
import type { Celebration, Management, Fortune } from "../../shared/api/events";

function Counter({ event: e }: { event: Celebration }) {
  return (
    <div className="stack" aria-live="polite">
      <b>Добавени късмети · {e.count}</b>
      {e.count >= MAX_FORTUNES && (
        <p>Баницата е пълна. В нея има {MAX_FORTUNES} късмета.</p>
      )}
    </div>
  );
}

export function Writings({
  event: e,
  userId,
}: {
  event: Management;
  userId: string;
}) {
  const eventId = e.id;
  const recordings = usePreparation(e);
  const byFortune = new Map(
    recordings.data?.items.map((item) => [item.fortune_id, item]),
  );
  const [edit, set] = useState<Fortune>();
  const remove = useChange((f: Fortune, refresh) =>
    removeFortune(e.id, f.id, f.content_version, refresh),
  );
  return (
    <section className="card stack fortune-box">
      <h2>{e.is_owner ? "Всички късмети" : "Моите текстове"}</h2>
      <Counter event={e} />
      <Feedback error={remove.error || recordings.error} />
      {e.audio_mode === "required" &&
        e.count > 0 &&
        !recordings.isPlaceholderData &&
        recordings.data && (
          <p role="status">
            {recordings.data.total === 1
              ? recordings.data.ready === 1
                ? "Записът е готов"
                : "Записът още не е готов"
              : `Готови ${recordings.data.ready} от ${recordings.data.total} записа`}
            {recordings.data.failed > 0 &&
              ` · Неуспешни записи ${recordings.data.failed}`}
          </p>
        )}
      {!e.fortunes.length && (
        <p>
          {e.is_owner
            ? "Все още няма добавени късмети."
            : "Още нямаш свои късмети в баницата."}
        </p>
      )}
      {!!e.fortunes.length && (
        <div
          className="fortune-sheets"
          role="region"
          aria-label={e.is_owner ? "Всички късмети" : "Моите текстове"}
          tabIndex={0}
        >
          {e.fortunes.map((f) => {
            const recording = byFortune.get(f.id);
            const canEdit =
              f.source === "manual" &&
              f.author_id === userId &&
              (e.is_owner || e.writer_mode === "all");
            return (
              <article key={f.id} className="entry fortune-sheet">
                <p>{f.display_text}</p>
                <strong>{authorLabel(f)}</strong>
                {e.audio_mode === "required" && recording && (
                  <Recording
                    key={f.content_version}
                    item={recording}
                    eventId={eventId}
                  />
                )}
                {!f.drawn && e.can_write && (e.is_owner || canEdit) && (
                  <div className="row sheet-actions">
                    {canEdit && (
                      <button className="quiet" onClick={() => set(f)}>
                        Редактирай
                      </button>
                    )}
                    {e.is_owner && (
                      <button
                        className="quiet remove-fortune"
                        disabled={remove.isPending}
                        onClick={() => {
                          if (confirm("Да премахна ли късмета?"))
                            remove.mutate(f);
                        }}
                      >
                        Премахни
                      </button>
                    )}
                  </div>
                )}
              </article>
            );
          })}
        </div>
      )}
      <AddFortunes event={e} />
      {edit && e.can_write && (e.is_owner || e.writer_mode === "all") && (
        <Editor
          withAudio={e.audio_mode === "required"}
          eventId={eventId}
          item={edit}
          onDone={() => set(undefined)}
        />
      )}
    </section>
  );
}

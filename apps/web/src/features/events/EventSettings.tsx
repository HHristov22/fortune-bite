import { useChange } from "../changes";
import { editEvent, closeEvent, resumeDraft } from "./api";
import { Schedule } from "./EventHeading";
import { Deadline, Reading } from "./TableFields";
import { useState } from "react";
import { Settings2 } from "lucide-react";
import { Feedback } from "../../shared/components/ui";
import { ChangeWriters } from "./Writers";
import type { Management } from "../../shared/api/events";

export function WriterPolicy({ event: e }: { event: Management }) {
  const [open, show] = useState(false);
  return (
    <>
      <button className="secondary" onClick={() => show(true)}>
        <Settings2 />
        {e.writer_mode === "review" ? "С моето одобрение" : "Свободно добавяне"}
      </button>
      {open && <ChangeWriters event={e} close={() => show(false)} />}
    </>
  );
}

export function EventSettings({ event: e }: { event: Management }) {
  const save = useChange((data: FormData, refresh) =>
    editEvent(
      e.id,
      {
        expected_version: e.version,
        ends_on: data.has("ends_on") ? String(data.get("ends_on")) : undefined,
        audio_mode: data.has("audio_mode")
          ? data.get("audio_mode") === "text_only"
            ? "text_only"
            : "required"
          : undefined,
        voice_id: data.has("voice_id")
          ? String(data.get("voice_id"))
          : undefined,
      },
      refresh,
    ),
  );
  const undated = e.status === "draft" && !e.ends_at;
  const resume = useChange((_, refresh) =>
    resumeDraft(e.id, e.version, refresh),
  );

  return (
    <section className="card stack">
      <h2>Настройки на баницата</h2>
      <Schedule event={e} />
      {(undated || e.count === 0) && (
        <form
          key={[e.ends_at, e.voice_id, e.audio_mode].join(":")}
          className="stack"
          onChange={() => save.reset()}
          onSubmit={(ev) => {
            ev.preventDefault();
            if (!save.isPending) save.mutate(new FormData(ev.currentTarget));
          }}
        >
          {undated && <Deadline />}
          {e.count === 0 && <Reading event={e} />}
          <Feedback
            error={save.error}
            success={save.isSuccess ? "Промените са запазени." : ""}
          />
          <button disabled={save.isPending}>Запази настройките</button>
        </form>
      )}
      {e.status === "draft" && e.ends_at && (
        <>
          <Feedback error={resume.error} />
          <button
            disabled={resume.isPending || save.isPending}
            onClick={() => resume.mutate(undefined)}
          >
            Продължи с тази дата
          </button>
        </>
      )}
      <WriterPolicy event={e} />
      <p>
        Опитаха баницата · {e.drawn_count} от {e.member_count}
      </p>
      <CloseEvent event={e} />
    </section>
  );
}

export function CloseEvent({ event: e }: { event: Management }) {
  const close = useChange((_, refresh) => closeEvent(e.id, e.version, refresh));
  return (
    <>
      <Feedback error={close.error} />
      {(e.status === "open" || e.status === "scheduled") && (
        <button
          className="secondary"
          disabled={close.isPending}
          onClick={() => {
            if (
              confirm(
                `Да прибера ли „${e.title}“ за всички? Остават ${e.remaining} готови парчета. След това никой няма да може да взема парчета.`,
              )
            )
              close.mutate(undefined);
          }}
        >
          Прибери баницата
        </button>
      )}
    </>
  );
}

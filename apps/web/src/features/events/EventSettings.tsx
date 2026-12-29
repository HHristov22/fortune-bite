import { editEvent, closeEvent } from "./api";
import { Deadline, Reading } from "./TableFields";
import { useState } from "react";
import { Settings2 } from "lucide-react";
import { useAction } from "../../shared/api/client";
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
  const save = useAction((data: FormData) =>
    editEvent(e.id, {
      expected_version: e.version,
      ends_on: String(data.get("ends_on")),
      audio_mode:
        data.get("audio_mode") === "text_only" ? "text_only" : "required",
      voice_id: data.has("voice_id") ? String(data.get("voice_id")) : undefined,
    }),
  );
  const close = useAction(() => closeEvent(e.id, e.version));
  return (
    <section className="card stack">
      <h2>Настройки на баницата</h2>
      <form
        key={[e.ends_at, e.voice_id, e.audio_mode].join(":")}
        className="stack"
        onChange={() => save.reset()}
        onSubmit={(ev) => {
          ev.preventDefault();
          if (!save.isPending) save.mutate(new FormData(ev.currentTarget));
        }}
      >
        <Deadline endsAt={e.ends_at} />
        {e.count === 0 && <Reading event={e} />}
        <Feedback
          error={save.error}
          success={save.isSuccess ? "Промените са запазени." : ""}
        />
        <button disabled={save.isPending}>Запази настройките</button>
      </form>
      <WriterPolicy event={e} />
      <p>
        Опитаха баницата · {e.drawn_count} от {e.member_count}
      </p>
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
    </section>
  );
}

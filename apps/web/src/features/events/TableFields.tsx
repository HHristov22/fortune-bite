import { useState } from "react";
import { VoicePicker } from "../audio/VoicePicker";
import { calendarDay, lastDay } from "../../shared/time";
import type { Management } from "../../shared/api/events";

export function Deadline({ endsAt }: { endsAt?: string | null }) {
  return (
    <label>
      Кога ще вдигнем трапезата?
      <input
        type="date"
        name="ends_on"
        min={calendarDay()}
        required
        defaultValue={endsAt ? lastDay(endsAt) : calendarDay(new Date(), 7)}
      />
    </label>
  );
}

export function Reading({ event }: { event?: Management }) {
  const [withAudio, setWithAudio] = useState(event?.audio_mode !== "text_only");
  const privateText =
    event?.audio_mode === "text_only" &&
    (event.proposals.length > 0 ||
      event.fortunes.some((f) => f.source === "manual"));
  return (
    <>
      <label>
        Как да поднесем късметите?
        <select
          name="audio_mode"
          defaultValue={event?.audio_mode ?? "required"}
          onChange={(ev) => setWithAudio(ev.target.value === "required")}
        >
          <option value="required" disabled={privateText}>
            С текст и глас
          </option>
          <option value="text_only">Само текст</option>
        </select>
      </label>
      {privateText && <p>Тези късмети са добавени без озвучаване.</p>}
      {withAudio && (
        <VoicePicker
          initial={event?.voice_id ?? "lora"}
          existing={event?.audio_mode === "required"}
        />
      )}
    </>
  );
}

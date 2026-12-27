import { useState } from "react";
import { AudioNotice, VoicePicker } from "./Voice";
import { calendarDay, lastDay } from "./time";
import type { Management } from "./Events";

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
        aria-describedby="deadline-note"
      />
      <span className="field-note" id="deadline-note">
        До края на избрания ден по българско време.
      </span>
    </label>
  );
}

export function Reading({
  event,
  onAudioChange,
}: {
  event?: Management;
  onAudioChange?: (enabled: boolean) => void;
}) {
  const [withAudio, setWithAudio] = useState(event?.audio_mode !== "text_only");
  const privateText =
    event?.audio_mode === "text_only" &&
    event.fortunes.some((f) => f.source === "manual");
  return (
    <>
      <label>
        Как да поднесем късметите?
        <select
          name="audio_mode"
          defaultValue={event?.audio_mode ?? "required"}
          onChange={(ev) => {
            const enabled = ev.target.value === "required";
            setWithAudio(enabled);
            onAudioChange?.(enabled);
          }}
        >
          <option value="required" disabled={privateText}>
            С текст и глас
          </option>
          <option value="text_only">Само текст</option>
        </select>
      </label>
      {privateText && <p>Тези късмети са добавени без озвучаване.</p>}
      {withAudio && (
        <>
          <VoicePicker initial={event?.voice_id ?? "lora"} />
          <AudioNotice />
        </>
      )}
    </>
  );
}

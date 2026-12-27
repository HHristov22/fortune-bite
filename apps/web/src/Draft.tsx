import { useState } from "react";
import { api, useAction } from "./api";
import { Feedback } from "./ui";
import { AudioNotice } from "./Voice";
import { Defaults } from "./Defaults";
import type { Celebration, Management } from "./Events";
import { useNavigate } from "react-router-dom";
import { calendarDay, lastDay } from "./time";
import { useWriters } from "./Writers";

type DraftData = Pick<
  Management,
  | "group_id"
  | "writer_mode"
  | "is_owner"
  | "title"
  | "ends_at"
  | "audio_mode"
  | "voice_id"
  | "fortunes"
> &
  Partial<Pick<Management, "id" | "version">>;
export default function Draft({ event: e }: { event: DraftData }) {
  const nav = useNavigate();
  const { rules, field } = useWriters(e);
  const privateText =
    e.audio_mode === "text_only" &&
    e.fortunes.some((f) => f.source === "manual");
  const [withAudio, setWithAudio] = useState(e.audio_mode === "required");
  const save = useAction(async (f: FormData) => {
    const collect = f.has("collect");
    f.delete("collect");
    const settings = {
      ...Object.fromEntries(f),
      writers: e.is_owner ? rules : undefined,
    };
    if (!e.id) {
      const created = await api<Celebration>(
        "/groups/" + e.group_id + "/events",
        "POST",
        { ...settings, collect },
      );
      nav("/events/" + created.id + "/manage", { replace: true });
      return;
    }
    const draft = await api<Celebration>("/events/" + e.id, "PATCH", {
      ...settings,
      expected_version: e.version,
    });
    if (collect)
      await api("/events/" + e.id + "/collect", "POST", {
        expected_version: draft.version,
      });
  });
  const blocked = save.isPending;
  return (
    <form
      className="columns"
      onSubmit={(ev) => {
        ev.preventDefault();
        save.mutate(
          new FormData(
            ev.currentTarget,
            (ev.nativeEvent as SubmitEvent).submitter,
          ),
        );
      }}
    >
      <div className="card stack">
        <h2>За баницата</h2>
        <label>
          За какъв повод?
          <input
            name="title"
            placeholder="Например Нова година"
            defaultValue={e.title}
            required
            maxLength={100}
          />
        </label>
        <label>
          Кога ще вдигнем трапезата?
          <input
            type="date"
            name="ends_on"
            min={calendarDay()}
            required
            defaultValue={
              e.ends_at ? lastDay(e.ends_at) : calendarDay(new Date(), 7)
            }
            aria-describedby="deadline-note"
          />
        </label>
        <p id="deadline-note">
          Поднеси баницата до края на избрания ден по българско време. След
          полунощ неподнесената баница остава заключена като чернова.
        </p>
        <label>
          Как да поднесем късметите?
          <select
            name="audio_mode"
            defaultValue={e.audio_mode}
            onChange={(ev) => setWithAudio(ev.target.value === "required")}
          >
            <option value="required" disabled={privateText}>
              С текст и глас
            </option>
            <option value="text_only">Само текст</option>
          </select>
        </label>
        {privateText && (
          <p>
            Тези късмети са добавени без озвучаване. За да има запис, започни
            нова баница.
          </p>
        )}
        {withAudio && (
          <>
            <Defaults voice={e.voice_id} />
            <AudioNotice />
          </>
        )}
      </div>
      <div className="card stack">
        {field}
        <p>Всеки на трапезата може да си вземе парче, докато има баница.</p>
        <Feedback
          error={save.error}
          success={save.isSuccess ? "Черновата е запазена." : ""}
        />
        <button name="collect" value="yes" disabled={blocked}>
          Започни да събираш късмети
        </button>
        <button className="secondary" disabled={blocked}>
          Запази чернова
        </button>
      </div>
    </form>
  );
}

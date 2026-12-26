import { useState } from "react";
import { api, useAction } from "./api";
import { Feedback } from "./ui";
import { AudioNotice } from "./Voice";
import { Defaults } from "./Defaults";
import type { Celebration, Management } from "./Events";
import { instant, local } from "./time";
import { useWriters } from "./Writers";

export default function Draft({
  event: e,
  userId,
}: {
  event: Management;
  userId: string;
}) {
  const { rules, field, valid } = useWriters(e, userId);
  const privateText =
    e.audio_mode === "text_only" &&
    e.fortunes.some((f) => f.source === "manual");
  const [withAudio, setWithAudio] = useState(e.audio_mode === "required");
  const save = useAction(async (f: FormData) => {
    const zone = String(f.get("timezone"));
    const collect = f.has("collect");
    f.delete("collect");
    const draft = await api<Celebration>("/events/" + e.id, "PATCH", {
      ...Object.fromEntries(f),
      starts_at: instant(String(f.get("starts_at")), zone),
      ends_at: instant(String(f.get("ends_at")), zone),
      writers: rules,
      expected_version: e.version,
    });
    if (collect)
      await api("/events/" + e.id + "/collect", "POST", {
        expected_version: draft.version,
      });
  });
  const blocked = !valid || save.isPending;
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
        <h2>Настройки</h2>
        <label>
          Заглавие
          <input name="title" defaultValue={e.title} required maxLength={100} />
        </label>
        <label>
          Докога сервираме?
          <input
            name="ends_at"
            type="datetime-local"
            required
            defaultValue={local(
              e.ends_at ?? new Date(Date.now() + 7 * 86400000).toISOString(),
              e.timezone,
            )}
          />
        </label>
        <label>
          Звук
          <select
            name="audio_mode"
            defaultValue={e.audio_mode}
            onChange={(ev) => setWithAudio(ev.target.value === "required")}
          >
            <option value="required" disabled={privateText}>
              Със запис
            </option>
            <option value="text_only">Само текст</option>
          </select>
        </label>
        {privateText && (
          <p>
            Ръчно добавените късмети са събрани без звук. За озвучаване създай
            нов повод.
          </p>
        )}
        {withAudio && (
          <>
            <Defaults voice={e.voice_id} />
            <AudioNotice />
          </>
        )}
        <details open={!!e.starts_at}>
          <summary className="cursor-pointer font-bold">
            Насрочване и часова зона
          </summary>
          <div className="stack mt-3">
            <label>
              Начало при насрочване
              <input
                name="starts_at"
                type="datetime-local"
                defaultValue={local(e.starts_at, e.timezone)}
              />
            </label>
            <label>
              Часова зона
              <input
                name="timezone"
                list="zones"
                defaultValue={e.timezone}
                required
              />
            </label>
            <datalist id="zones">
              {Intl.supportedValuesOf("timeZone").map((z) => (
                <option key={z}>{z}</option>
              ))}
            </datalist>
          </div>
        </details>
      </div>
      <div className="card stack">
        {field}
        <p>Всеки в групата може да тегли, докато има парчета.</p>
        <Feedback
          error={save.error}
          success={save.isSuccess ? "Черновата е запазена." : ""}
        />
        <button name="collect" value="yes" disabled={blocked}>
          Отвори събирането
        </button>
        <button className="secondary" disabled={blocked}>
          Запази чернова
        </button>
      </div>
    </form>
  );
}

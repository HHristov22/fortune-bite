import { useState } from "react";
import { api, useAction } from "./api";
import { Feedback } from "./ui";
import { AudioNotice } from "./Voice";
import { Defaults } from "./Defaults";
import type { Celebration, Management } from "./Events";
import { instant, local } from "./time";
import { Choices, useWriters } from "./Writers";

export default function Draft({
  event: e,
  userId,
}: {
  event: Management;
  userId: string;
}) {
  const { members, rules, field, valid } = useWriters(e, userId);
  const [withAudio, setWithAudio] = useState(e.audio_mode === "required");
  const [chosen, set] = useState<string[] | null>(
    e.participant_ids.length ? e.participant_ids : null,
  );
  const all = members.data?.map((m) => m.id) ?? [];
  const selected =
    chosen === null
      ? all.slice(0, 200)
      : chosen.filter((id) => all.includes(id));
  const save = useAction(async (f: FormData) => {
    const zone = String(f.get("timezone"));
    const collect = f.has("collect");
    f.delete("collect");
    const draft = await api<Celebration>("/events/" + e.id, "PATCH", {
      ...Object.fromEntries(f),
      starts_at: instant(String(f.get("starts_at")), zone),
      ends_at: instant(String(f.get("ends_at")), zone),
      participant_ids: selected,
      writers: rules,
      expected_version: e.version,
    });
    if (collect)
      await api("/events/" + e.id + "/collect", "POST", {
        expected_version: draft.version,
      });
  });
  const blocked =
    !members.data || !valid || save.isPending || selected.length > 200;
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
            <option value="required">Със запис</option>
            <option value="text_only">Само текст</option>
          </select>
        </label>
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
        <h2>Кой тегли? · {selected.length}</h2>
        <Feedback busy={members.isPending} error={members.error} />
        <button
          className="secondary"
          type="button"
          disabled={all.length > 200}
          onClick={() => set(all)}
        >
          Избери всички
        </button>
        {all.length > 200 && <p>Избери до 200 участници.</p>}
        <Choices members={members.data ?? []} selected={selected} set={set} />
        <Feedback
          error={save.error}
          success={save.isSuccess ? "Черновата е запазена." : ""}
        />
        <button
          name="collect"
          value="yes"
          disabled={!selected.length || blocked}
        >
          Отвори събирането
        </button>
        <button className="secondary" disabled={blocked}>
          Запази чернова
        </button>
      </div>
    </form>
  );
}

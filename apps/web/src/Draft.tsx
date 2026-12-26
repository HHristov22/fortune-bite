import { Person } from "./Avatar";
import { useState } from "react";
import { api, useAction, useData } from "./api";
import { Feedback } from "./ui";
import { AudioNotice } from "./Voice";
import { Defaults } from "./Defaults";
import type { Member } from "./Groups";
import type { Celebration, Management } from "./Events";
import { instant, local } from "./time";
export default function Draft({ event: e }: { event: Management }) {
  const members = useData<Member[]>("/groups/" + e.group_id + "/members");
  const [withAudio, setWithAudio] = useState(e.audio_mode === "required");
  const [selected, set] = useState(e.participant_ids);
  const save = useAction(async (f: FormData) => {
    const zone = String(f.get("timezone"));
    const collect = f.has("collect");
    f.delete("collect");
    const draft = await api<Celebration>("/events/" + e.id, "PATCH", {
      ...Object.fromEntries(f),
      target_count: Number(f.get("target_count")),
      starts_at: instant(String(f.get("starts_at")), zone),
      ends_at: instant(String(f.get("ends_at")), zone),
      participant_ids: selected,
      expected_version: e.version,
    });
    if (collect)
      await api("/events/" + e.id + "/collect", "POST", {
        expected_version: draft.version,
      });
  });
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
        <Defaults
          count={e.target_count}
          mode={e.source_mode}
          voice={e.voice_id}
        />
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
        {withAudio && <AudioNotice />}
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
        <label>
          Начало при насрочване
          <input
            name="starts_at"
            type="datetime-local"
            defaultValue={local(e.starts_at, e.timezone)}
          />
        </label>
        <label>
          Докога сервираме?
          <input
            name="ends_at"
            type="datetime-local"
            required
            defaultValue={local(e.ends_at, e.timezone)}
          />
        </label>
      </div>
      <div className="card stack">
        <h2>Участници · {selected.length}</h2>
        <p>
          Покани хората на масата. Всеки от тях може да вземе повече от един
          късмет, докато има налични.
        </p>
        <Feedback busy={members.isPending} error={members.error} />
        <button
          className="secondary"
          type="button"
          onClick={() => set(members.data?.map((m) => m.id) ?? [])}
        >
          Избери всички
        </button>
        {members.data?.map((m) => (
          <label className="row participant" key={m.id}>
            <input
              type="checkbox"
              checked={selected.includes(m.id)}
              onChange={(ev) =>
                set(
                  ev.target.checked
                    ? [...selected, m.id]
                    : selected.filter((id) => id !== m.id),
                )
              }
            />
            <Person person={m} />
          </label>
        ))}
        <Feedback
          error={save.error}
          success={save.isSuccess ? "Черновата е запазена." : ""}
        />
        <button className="secondary" disabled={save.isPending}>
          Запази чернова
        </button>
        <button
          name="collect"
          value="yes"
          disabled={!selected.length || save.isPending}
        >
          Отвори събирането
        </button>
      </div>
    </form>
  );
}

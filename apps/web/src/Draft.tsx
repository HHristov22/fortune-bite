import { api, useAction } from "./api";
import { Feedback } from "./ui";

import { Deadline, Reading } from "./TableFields";
import type { Celebration, Management } from "./Events";

import { useWriters } from "./Writers";

export default function Draft({ event: e }: { event: Management }) {
  const { rules, field } = useWriters(e);
  const save = useAction(async (f: FormData) => {
    const collect = f.has("collect");
    f.delete("collect");
    const settings = {
      ...Object.fromEntries(f),
      writers: e.is_owner ? rules : undefined,
    };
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
        <h2>Настройки</h2>
        <Deadline endsAt={e.ends_at} />
        <Reading event={e} />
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

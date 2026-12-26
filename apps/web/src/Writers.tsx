import { useState } from "react";
import { Person } from "./Avatar";
import { api, client, useAction, useData } from "./api";
import type { Member } from "./Groups";
import type { Management, Celebration } from "./Events";
import { Feedback, Modal } from "./ui";

type Rules = Pick<Management, "writer_mode" | "writer_ids">;

export function useWriters(e: Rules & Pick<Management, "group_id">) {
  const [mode, setMode] = useState(e.writer_mode);
  const needsMembers = mode === "selected";
  const members = useData<Member[]>(
    "/groups/" + e.group_id + "/members",
    undefined,
    needsMembers,
  );
  const [chosen, setChosen] = useState(e.writer_ids);
  const ids =
    members.data?.filter((m) => chosen.includes(m.id)).map((m) => m.id) ?? [];
  const rules: Rules = {
    writer_mode: mode,
    writer_ids: mode === "selected" ? ids : [],
  };
  const valid =
    mode !== "selected" ||
    (ids.length > 0 && ids.length <= 200 && !members.error);
  const field = (
    <fieldset className="stack">
      <label>
        Кой добавя късмети?
        <select
          value={mode}
          onChange={(ev) => setMode(ev.target.value as typeof mode)}
        >
          <option value="self">Само аз</option>
          <option value="all">Всички на трапезата</option>
          <option value="selected">Избрани хора</option>
        </select>
      </label>
      {needsMembers && (
        <Feedback busy={members.isPending} error={members.error} />
      )}
      {mode === "selected" && members.data && (
        <>
          <p>Ако искаш и ти да добавяш късмети, отбележи и своето име.</p>
          <Choices
            members={members.data ?? []}
            selected={ids}
            set={setChosen}
          />
          {!ids.length && <p role="status">Избери поне един човек.</p>}
          {ids.length > 200 && (
            <p role="alert">
              Избери до 200 души или посочи „Всички на трапезата“.
            </p>
          )}
        </>
      )}
    </fieldset>
  );
  return { rules, field, valid };
}

function Choices({
  members,
  selected,
  set,
}: {
  members: Member[];
  selected: string[];
  set: (ids: string[]) => void;
}) {
  return (
    <div className="stack max-h-80 overflow-y-auto p-1">
      {members.map((m) => (
        <label key={m.id} className="row participant">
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
    </div>
  );
}

export function ChangeWriters({
  event: e,
  userId,
  close,
}: {
  event: Management;
  userId: string;
  close: () => void;
}) {
  const { rules, field, valid } = useWriters(e);
  const save = useAction(
    () =>
      api<Celebration>("/events/" + e.id + "/writers", "PUT", {
        expected_version: e.version,
        ...rules,
      }),
    (saved) => {
      const queryKey = ["/events/" + e.id + "/manage"];
      void client.cancelQueries({ queryKey });
      client.setQueryData<Management>(queryKey, (current) =>
        current && saved.version >= current.version
          ? { ...current, ...saved, ...rules, writing_host_id: userId }
          : current,
      );
      close();
    },
  );
  return (
    <Modal title="Автори на късмети" onClose={close}>
      <div className="stack">
        {field}
        <Feedback error={save.error} />
        <button
          disabled={!valid || save.isPending}
          onClick={() => save.mutate(undefined)}
        >
          Запази избора
        </button>
      </div>
    </Modal>
  );
}

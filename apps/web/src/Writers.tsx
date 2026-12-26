import { useState } from "react";
import { Person } from "./Avatar";
import { api, client, useAction, useData } from "./api";
import type { Member } from "./Groups";
import type { Management, Celebration } from "./Events";
import { Feedback, Modal } from "./ui";

type Rules = Pick<Management, "writer_mode" | "writer_ids">;

export function useWriters(e: Management, userId: string) {
  const members = useData<Member[]>("/groups/" + e.group_id + "/members");
  const [mode, setMode] = useState<Rules["writer_mode"] | "current">(
    e.writer_mode === "self" && e.writing_host_id !== userId
      ? "current"
      : e.writer_mode,
  );
  const [chosen, setChosen] = useState(e.writer_ids);
  const ids =
    members.data?.filter((m) => chosen.includes(m.id)).map((m) => m.id) ?? [];
  const rules: Rules | undefined =
    mode === "current"
      ? undefined
      : { writer_mode: mode, writer_ids: mode === "selected" ? ids : [] };
  const valid = mode !== "selected" || ids.length > 0;
  const host = members.data?.find((m) => m.id === e.writing_host_id);
  const field = (
    <fieldset className="stack">
      <label>
        Кой добавя късмети?
        <select
          value={mode}
          onChange={(ev) => setMode(ev.target.value as typeof mode)}
        >
          {e.writer_mode === "self" && e.writing_host_id !== userId && (
            <option value="current">
              {host && host.role !== "member"
                ? "Само @" + host.username
                : "Избери домакин"}
            </option>
          )}
          <option value="self">Само аз</option>
          <option value="all">Всички в групата</option>
          <option value="selected">Избрани хора</option>
        </select>
      </label>
      {mode === "selected" && (
        <>
          <p>
            Само отбелязаните хора могат да добавят. Избери и себе си, ако искаш
            да участваш.
          </p>
          <Choices
            members={members.data ?? []}
            selected={ids}
            set={setChosen}
          />
          {!valid && <p role="status">Избери поне един човек.</p>}
        </>
      )}
      {mode === "all" && (
        <p>
          Всички активни членове могат да добавят, включително хората извън
          списъка за теглене.
        </p>
      )}
    </fieldset>
  );
  return { members, rules, field, valid };
}

export function Choices({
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
  const { members, rules, field, valid } = useWriters(e, userId);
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
        current && rules && saved.version >= current.version
          ? { ...current, ...saved, ...rules, writing_host_id: userId }
          : current,
      );
      close();
    },
  );
  return (
    <Modal title="Права за добавяне" onClose={close}>
      <div className="stack">
        {field}
        <Feedback
          busy={members.isPending}
          error={members.error || save.error}
        />
        <button
          disabled={!rules || !valid || save.isPending}
          onClick={() => save.mutate(undefined)}
        >
          Запази правата
        </button>
      </div>
    </Modal>
  );
}

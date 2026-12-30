import { useFallback } from "../../shared/api/live";
import { countsFor } from "./api";
import { useState } from "react";
import { Person } from "../../shared/components/Avatar";
import { UsersRound } from "lucide-react";
import { Feedback } from "../../shared/components/ui";
import { useData } from "../../shared/api/client";
import type { components } from "../../api/generated/types";

type Occasion = components["schemas"]["Event"];
function occasionLabel(e: Occasion) {
  const status = e.read_only
    ? "Приключила"
    : e.status === "open"
      ? "На трапезата"
      : e.status === "scheduled"
        ? "Насрочена"
        : "В подготовка";
  const start =
    e.starts_at &&
    new Date(e.starts_at).toLocaleString("bg-BG", {
      dateStyle: "short",
      timeStyle: "short",
      timeZone: "Europe/Sofia",
    });
  return [e.title, status, start].filter(Boolean).join(" · ");
}

export function GroupCounts({
  groupId,
  events,
  rows,
}: {
  groupId: string;
  events: Occasion[];
  rows?: components["schemas"]["DrawCount"][];
}) {
  const [choice, select] = useState("");
  const event =
    events.find((e) => e.id === choice) ??
    events.find((e) => e.status === "open") ??
    events[0];
  if (!event) return null;
  const seen = new Map<string, number>();
  const labels = new Map(
    events.map((e) => {
      const label = occasionLabel(e);
      const n = (seen.get(label) ?? 0) + 1;
      seen.set(label, n);
      return [e.id, n === 1 ? label : label + " · №" + n] as const;
    }),
  );
  return (
    <section className="card stack counts">
      <h2>
        <UsersRound />
        Кой колко парчета е изял?
      </h2>
      {events.length > 1 ? (
        <label>
          Баница
          <select value={event.id} onChange={(e) => select(e.target.value)}>
            {events.map((e) => (
              <option key={e.id} value={e.id}>
                {labels.get(e.id)}
              </option>
            ))}
          </select>
        </label>
      ) : null}
      <p className="sr-only" role="status" aria-atomic="true">
        Показваме парчетата от баницата „{labels.get(event.id)}“.
      </p>
      {rows ? (
        <CountsTable rows={rows} title={event.title} />
      ) : (
        <PortionCounts groupId={groupId} event={event} />
      )}
    </section>
  );
}

function PortionCounts({
  groupId,
  event,
}: {
  groupId: string;
  event: Occasion;
}) {
  const interval = useFallback(5000);
  const counts = useData(
    countsFor(groupId, event.id),
    event.read_only ? undefined : interval,
  );
  return (
    <>
      <Feedback error={counts.error} busy={counts.isPending} />
      {counts.data && <CountsTable rows={counts.data} title={event.title} />}
    </>
  );
}

function CountsTable({
  rows,
  title,
}: {
  rows: components["schemas"]["DrawCount"][];
  title: string;
}) {
  return (
    <table aria-label={"Парчета от „" + title + "“"}>
      <thead>
        <tr>
          <th scope="col">На трапезата</th>
          <th scope="col">Парчета</th>
        </tr>
      </thead>
      <tbody>
        {rows.map((row) => (
          <tr key={row.username}>
            <th scope="row">
              <Person person={row} />
            </th>
            <td>
              <strong>{row.draw_count}</strong>
            </td>
          </tr>
        ))}
      </tbody>
    </table>
  );
}

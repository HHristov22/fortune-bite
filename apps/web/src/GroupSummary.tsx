import { useState } from "react";
import { Person } from "./Avatar";
import {
  ArrowRight,
  House,
  HeartHandshake,
  Globe2,
  Crown,
  UserRound,
  UsersRound,
} from "lucide-react";
import { Link } from "react-router-dom";
import { Banitsa } from "./Banitsa";
import { Feedback } from "./ui";
import { useData } from "./api";
import type { components } from "./api/generated/types";

type Group = components["schemas"]["Group"];
export const kinds = {
  family: "Семейство",
  friends: "Приятели",
  community: "Общност",
};
const symbols = { family: House, friends: HeartHandshake, community: Globe2 };
export function Role({
  role,
  label,
}: {
  role: Group["role"];
  label: Group["role_label"];
}) {
  const Symbol = role === "member" ? UserRound : Crown;
  return (
    <span className={"role-label " + role}>
      <Symbol />
      {label}
    </span>
  );
}
// A piece waiting for its recording is still physically on the tray.
export function trayCount(
  event: Pick<Occasion, "total" | "remaining" | "pending" | "failed">,
) {
  const waiting = event.pending + event.failed;
  return { total: event.total + waiting, remaining: event.remaining + waiting };
}
export function Pastry({
  total,
  remaining,
}: {
  total: number;
  remaining: number;
}) {
  return (
    <div className="pastry">
      <Banitsa total={total} remaining={remaining} />
    </div>
  );
}
export function GroupSummary({ group: g }: { group: Group }) {
  const Kind = symbols[g.kind];
  const event = g.nearest_event;
  const tray = event ? trayCount(event) : { total: 0, remaining: 0 };
  return (
    <Link className={"card group-summary " + g.kind} to={"/groups/" + g.id}>
      <div className="row spread">
        <span className="kind-label">
          <Kind />
          {kinds[g.kind]}
        </span>
        <Role role={g.role} label={g.role_label} />
      </div>
      <h3>{g.name}</h3>
      {event ? (
        <div className="featured-event">
          <Pastry {...tray} />
          <div>
            {event.title !== g.name && <strong>{event.title}</strong>}
            <p>
              {event.status === "open"
                ? event.remaining
                  ? "Баницата е на трапезата!"
                  : event.pending
                    ? null
                    : event.failed
                      ? "Баницата още не е готова."
                      : "Останаха само трохи!"
                : "Баницата още не е поднесена."}
            </p>
            <b>
              {tray.remaining === 1 ? "Остава" : "Остават"} {tray.remaining} от{" "}
              {tray.total}
            </b>
            {event.pending > 0 && (
              <p>
                Подготвяме още {event.pending}{" "}
                {event.pending === 1 ? "парче" : "парчета"}.
              </p>
            )}
          </div>
        </div>
      ) : g.occasion_status && g.occasion_status !== "closed" ? (
        <div className="featured-event">
          <Pastry {...tray} />
          <p>Събираме късмети</p>
        </div>
      ) : (
        <p>Трапезата е вдигната.</p>
      )}
      <div className="summary-footer">
        Към трапезата <ArrowRight />
      </div>
    </Link>
  );
}
type Count = components["schemas"]["DrawCount"];
type Occasion = components["schemas"]["Event"];
function occasionLabel(e: Occasion) {
  const status =
    e.status === "closed"
      ? "Приключила"
      : e.status === "open"
        ? "На трапезата"
        : "Насрочена";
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
  base,
  events,
}: {
  base: string;
  events: Occasion[];
}) {
  const [choice, select] = useState("");
  const visible = events.filter((e) =>
    ["open", "scheduled", "closed"].includes(e.status),
  );
  const event =
    visible.find((e) => e.id === choice) ??
    visible.find((e) => e.status === "open") ??
    visible[0];
  if (!event) return null;
  const seen = new Map<string, number>();
  const labels = new Map(
    visible.map((e) => {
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
      {visible.length > 1 ? (
        <label>
          Баница
          <select value={event.id} onChange={(e) => select(e.target.value)}>
            {visible.map((e) => (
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
      <PortionCounts base={base} event={event} />
    </section>
  );
}

function PortionCounts({ base, event }: { base: string; event: Occasion }) {
  const counts = useData<Count[]>(
    base + "/counts?event_id=" + event.id,
    event.read_only ? undefined : 5000,
  );
  return (
    <>
      <Feedback error={counts.error} busy={counts.isPending} />
      {counts.data && (
        <table aria-label={"Парчета от „" + event.title + "“"}>
          <thead>
            <tr>
              <th scope="col">На трапезата</th>
              <th scope="col">Парчета</th>
            </tr>
          </thead>
          <tbody>
            {counts.data.map((row) => (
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
      )}
    </>
  );
}

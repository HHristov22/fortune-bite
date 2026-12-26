import { useState } from "react";
import { Person } from "./Avatar";
import {
  ArrowRight,
  House,
  HeartHandshake,
  Globe2,
  ShieldCheck,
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
export const roles = {
  owner: "Домакин",
  admin: "Съдомакин",
  member: "Гост",
};
export function Role({ role }: { role: Group["role"] }) {
  const Symbol = role === "member" ? UserRound : ShieldCheck;
  return (
    <span className={"role-label " + role}>
      <Symbol />
      {roles[role]}
    </span>
  );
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
  return (
    <Link className={"card group-summary " + g.kind} to={"/groups/" + g.id}>
      <div className="row spread">
        <span className="kind-label">
          <Kind />
          {kinds[g.kind]}
        </span>
        <Role role={g.role} />
      </div>
      <h2>{g.name}</h2>
      {event ? (
        <div className="featured-event">
          <Pastry total={event.total} remaining={event.remaining} />
          <div>
            <strong>{event.title}</strong>
            <p>
              {event.status === "open"
                ? event.remaining
                  ? "Баницата е на трапезата!"
                  : event.pending
                    ? null
                    : event.failed
                      ? "Още няма готови записи."
                      : "Останаха само трохи!"
                : new Date(event.starts_at).toLocaleString("bg-BG", {
                    dateStyle: "medium",
                    timeStyle: "short",
                  })}
            </p>
            <b>
              {event.remaining === 1 ? "Остава" : "Остават"} {event.remaining}{" "}
              от {event.total}
            </b>
            {event.pending > 0 && (
              <p>
                Подготвяме още {event.pending}{" "}
                {event.pending === 1 ? "парче" : "парчета"}.
              </p>
            )}
            {event.failed > 0 && g.role !== "member" && (
              <p>Късмети без запис · {event.failed}</p>
            )}
          </div>
        </div>
      ) : (
        <p>Чакаме следващия повод.</p>
      )}
      <div className="summary-footer">
        Към трапезата <ArrowRight />
      </div>
    </Link>
  );
}
type Count = components["schemas"]["DrawCount"];
export function GroupCounts({ base }: { base: string }) {
  const events = useData<components["schemas"]["Event"][]>(base + "/events");
  const visible = events.data?.filter((e) =>
    ["open", "scheduled", "closed"].includes(e.status),
  );
  const [choice, select] = useState("");
  const event = visible?.some((e) => e.id === choice) ? choice : "";
  const counts = useData<Count[]>(
    base + "/counts" + (event ? "?event_id=" + event : ""),
    5000,
  );
  return (
    <section className="card stack counts">
      <h2>
        <UsersRound />
        Кой колко парчета взе?
      </h2>
      {!!visible?.length && (
        <label>
          Покажи за
          <select value={event} onChange={(e) => select(e.target.value)}>
            <option value="">Всички поводи</option>
            {visible.map((e) => (
              <option key={e.id} value={e.id}>
                {e.title}
              </option>
            ))}
          </select>
        </label>
      )}
      <Feedback error={counts.error} busy={counts.isPending} />
      {counts.data && (
        <table>
          <thead>
            <tr>
              <th scope="col">Гости</th>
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
    </section>
  );
}

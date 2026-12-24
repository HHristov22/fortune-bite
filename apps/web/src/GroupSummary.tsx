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
  owner: "Главен пекар",
  admin: "Домакин",
  member: "Късметлия",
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
                  ? "Баницата е на масата!"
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
          </div>
        </div>
      ) : (
        <p>Чакаме следващия повод.</p>
      )}
      <div className="summary-footer">
        Към групата <ArrowRight />
      </div>
    </Link>
  );
}
type Count = components["schemas"]["DrawCount"];
export function GroupCounts({ base }: { base: string }) {
  const counts = useData<Count[]>(base + "/counts", 5000);
  return (
    <section className="card stack counts">
      <h2>
        <UsersRound />
        Кой колко парчета взе?
      </h2>
      <Feedback error={counts.error} busy={counts.isPending} />
      {counts.data && (
        <table>
          <thead>
            <tr>
              <th scope="col">На масата</th>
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

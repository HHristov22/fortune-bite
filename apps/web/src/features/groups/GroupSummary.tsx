import {
  ArrowRight,
  House,
  HeartHandshake,
  Globe2,
  Crown,
  UserRound,
} from "lucide-react";
import { Link } from "react-router-dom";
import type { components } from "../../api/generated/types";
import { Pastry, trayCount } from "../../shared/components/Pastry";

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

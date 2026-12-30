import { overview } from "./api";
import { EventList } from "../events/EventList";
import { TableContent } from "../events/TableBanitsa";
import { useTableData } from "../../shared/api/requestPolicy";
import { Link, Navigate, useParams } from "react-router-dom";
import { Settings } from "lucide-react";
import { Back, Feedback } from "../../shared/components/ui";
import { kinds, Role } from "./GroupLabels";
import { Members } from "./Members";
import { SettingsForm } from "./SettingsForm";
import { Inviter } from "../invitations/Inviter";
import { DeleteTable } from "./DeleteTable";
import { LeaveTable } from "./LeaveTable";

export function GroupPage({
  manage = false,
  userId,
}: {
  manage?: boolean;
  userId: string;
}) {
  const { groupId = "" } = useParams();
  const base = "/groups/" + groupId;
  const { data, error } = useTableData(overview(groupId), 4000);
  const g = data?.group;
  if (!data || !g)
    return (
      <>
        <Back to="/groups">Моите трапези</Back>
        <Feedback busy={!error} error={error} />
      </>
    );
  const host = g.role === "owner";
  if (manage && !host) return <Navigate to={base} replace />;
  if (manage)
    return (
      <>
        <Back to={base}>{g.name}</Back>
        <h1>Настройки на трапезата</h1>
        <Feedback error={error} />
        <div className="columns">
          <div className="stack">
            <SettingsForm group={g} />
            <DeleteTable group={g} />
          </div>
          <div className="stack">
            <Members groupId={g.id} />
          </div>
        </div>
      </>
    );
  return (
    <>
      <Back to="/groups">Моите трапези</Back>
      <Feedback error={error} />
      <div className="page-title">
        <div>
          <h1>{g.name}</h1>
          <div className="row group-meta">
            <Role role={g.role} label={g.role_label} />
            <span>{kinds[g.kind]}</span>
          </div>
        </div>
        <div className="page-actions">
          <Inviter groupId={g.id} />
          {host && (
            <Link className="btn secondary" to={base + "/manage"}>
              <Settings />
              Настройки
            </Link>
          )}
        </div>
      </div>
      {g.has_legacy ? (
        <EventList groupId={g.id} host={host} />
      ) : data.event ? (
        <TableContent
          key={data.event.id}
          event={data.event}
          userId={userId}
          counts={data.counts}
          canDraw={data.can_draw}
        />
      ) : (
        <p>Трапезата е вдигната.</p>
      )}
      <LeaveTable key={base} groupId={g.id} name={g.name} host={host} />
    </>
  );
}

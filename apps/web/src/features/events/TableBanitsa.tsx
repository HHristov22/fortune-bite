import { management } from "./api";
import { useTableData } from "../../shared/api/requestPolicy";
import { Link } from "react-router-dom";
import { GroupCounts } from "./GroupCounts";
import { Settings2 } from "lucide-react";
import { Feedback } from "../../shared/components/ui";
import { Proposals } from "../fortunes/Proposals";
import type { Management } from "../../shared/api/events";
import { labels, Schedule } from "./EventHeading";
import { PastEvent } from "./PastEvent";
import { Plate } from "./Plate";
import { WriterPolicy } from "./EventSettings";
import { requiresManualClose } from "./legacy";
import { Writings } from "../fortunes/Writings";

export function TableBanitsa({
  eventId,
  userId,
}: {
  eventId: string;
  userId: string;
}) {
  const { data: e, error } = useTableData(management(eventId), 4000);
  if (!e) return <Feedback busy={!error} error={error} />;
  return (
    <>
      <Feedback error={error} />
      <TableContent event={e} userId={userId} />
    </>
  );
}

export function TableContent({
  event: e,
  userId,
}: {
  event: Management;
  userId: string;
}) {
  const counts = <GroupCounts groupId={e.group_id} events={[e]} />;
  if (e.read_only)
    return (
      <>
        <PastEvent event={e} embedded />
        {counts}
      </>
    );
  return (
    <>
      <div className="row spread">
        <div className="row">
          <span className={"status-tag " + e.status}>{labels[e.status]}</span>
          <Schedule event={e} />
        </div>
        {e.is_owner && (
          <Link className="btn secondary" to={"/events/" + e.id + "/manage"}>
            <Settings2 /> Управление
          </Link>
        )}
      </div>
      {!requiresManualClose(e) && (
        <div className="banitsa-layout">
          <Plate event={e} userId={userId} />
          <div className="stack">
            <Writings event={e} userId={userId} />
            <Proposals event={e} />
            {e.is_owner && <WriterPolicy event={e} />}
          </div>
        </div>
      )}
      {counts}
    </>
  );
}

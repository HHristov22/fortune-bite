import type { components } from "../../api/generated/types";
import { Link } from "react-router-dom";
import { GroupCounts } from "./GroupCounts";
import { Settings2 } from "lucide-react";

import { Proposals } from "../fortunes/Proposals";
import type { Management } from "../../shared/api/events";
import { labels, Schedule } from "./EventHeading";
import { PastEvent } from "./PastEvent";
import { Plate } from "./Plate";
import { WriterPolicy } from "./EventSettings";
import { requiresManualClose } from "./legacy";
import { Writings } from "../fortunes/Writings";

export function TableContent({
  event: e,
  userId,
  counts: people,
  canDraw,
}: {
  event: Management;
  userId: string;
  counts?: components["schemas"]["DrawCount"][];
  canDraw?: boolean;
}) {
  const counts = (
    <GroupCounts groupId={e.group_id} events={[e]} rows={people} />
  );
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
      {e.ends_at && (e.status === "open" || e.status === "scheduled") && (
        <p>
          В полунощ след последния ден всички на трапезата ще видят тук и по
          имейл кой какъв късмет е изтеглил и от кого е.
        </p>
      )}
      {!requiresManualClose(e) && (
        <div className="banitsa-layout">
          <Plate event={e} userId={userId} canDraw={canDraw} />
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

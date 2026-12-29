import { management } from "./api";
import { useTableData } from "../../shared/api/requestPolicy";
import { Navigate, useParams } from "react-router-dom";
import { Feedback } from "../../shared/components/ui";
import { Proposals } from "../fortunes/Proposals";
import { Heading } from "./EventHeading";
import { PastEvent } from "./PastEvent";
import { TableContent } from "./TableBanitsa";
import { Plate } from "./Plate";
import { CloseEvent, EventSettings } from "./EventSettings";
import { requiresManualClose } from "./legacy";
import { Writings } from "../fortunes/Writings";

export function Manage({ userId }: { userId: string }) {
  const { data: e, error } = useTableData(
    management(useParams().eventId ?? ""),
    4000,
  );
  if (!e) return <Feedback busy={!error} error={error} />;
  if (!e.is_owner) return <Navigate to={"/groups/" + e.group_id} replace />;
  if (e.read_only) return <PastEvent event={e} />;
  if (requiresManualClose(e))
    return (
      <>
        <Heading event={e} />
        <CloseEvent event={e} />
      </>
    );
  return (
    <>
      <Feedback error={error} />
      <Heading event={e} />
      <div className="banitsa-layout">
        <div className="stack">
          <Plate event={e} userId={userId} />
          <EventSettings key={e.id} event={e} />
        </div>
        <div className="stack">
          <Writings event={e} userId={userId} />
          <Proposals event={e} />
        </div>
      </div>
    </>
  );
}

export function EventPage({ userId }: { userId: string }) {
  const { data: e, error } = useTableData(
    management(useParams().eventId ?? ""),
    4000,
  );
  if (!e) return <Feedback busy={!error} error={error} />;
  if (!e.has_legacy) return <Navigate to={"/groups/" + e.group_id} replace />;
  return (
    <>
      <Feedback error={error} />
      <Heading event={e} />
      <TableContent event={e} userId={userId} />
    </>
  );
}

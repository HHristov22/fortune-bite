import { Banitsa } from "../../shared/components/Banitsa";
import { Draw } from "../draws/Draw";
import { trayCount } from "../../shared/components/Pastry";
import type { Management } from "../../shared/api/events";

export function Plate({
  event: e,
  userId,
  canDraw,
}: {
  event: Management;
  userId?: string;
  canDraw?: boolean;
}) {
  if (
    userId &&
    !e.read_only &&
    (e.status === "open" || e.status === "scheduled")
  )
    return (
      <Draw
        key={e.id}
        eventId={e.id}
        userId={userId}
        tray={canDraw === undefined ? undefined : { ...e, can_draw: canDraw }}
      />
    );
  return (
    <section className="draw-stage stack" aria-label="Баница с късмети">
      <div className="tray">
        <Banitsa {...trayCount(e)} />
      </div>
    </section>
  );
}

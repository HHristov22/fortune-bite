import { Banitsa } from "./Banitsa";
import type { components } from "../../api/generated/types";

type Occasion = components["schemas"]["Event"];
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

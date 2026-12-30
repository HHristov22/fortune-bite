import { useDraw, type Tray } from "./useDraw";
import { Feedback, Modal } from "../../shared/components/ui";
import { Banitsa } from "../../shared/components/Banitsa";
import { trayCount } from "../../shared/components/Pastry";
import { Strip } from "./Strip";

export function Draw({
  eventId,
  userId,
  tray,
}: {
  eventId: string;
  userId: string;
  tray?: Tray;
}) {
  const { me, draw, isPending, result, dismiss, error } = useDraw(
    eventId,
    userId,
    tray,
  );
  if (!me.data) return <Feedback error={me.error} busy={me.isPending} />;
  return (
    <>
      <section className="draw-stage stack" aria-label="Баница с късмети">
        <div className="tray">
          <Banitsa {...trayCount(me.data)} />
        </div>
        {me.data.can_draw && (
          <button disabled={isPending || !!me.error} onClick={draw}>
            {isPending ? "Режем парче…" : "Нов късмет"}
          </button>
        )}
        <Feedback error={error ?? me.error} />
      </section>
      {result && (
        <Modal title="Твоят късмет" onClose={dismiss}>
          <div className="draw-result reveal">
            <Strip result={result} opening />
          </div>
        </Modal>
      )}
    </>
  );
}

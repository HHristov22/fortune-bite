import { archivedFortunes } from "./api";
import { authorLabel } from "../../shared/authorLabel";
import { useData } from "../../shared/api/client";
import { Feedback } from "../../shared/components/ui";
import type { Management } from "../../shared/api/events";
import { Heading } from "./EventHeading";
import { Plate } from "./Plate";

export function PastEvent({
  event: e,
  embedded = false,
}: {
  event: Management;
  embedded?: boolean;
}) {
  const archive = useData(
    archivedFortunes(e.id),
    undefined,
    e.status === "closed",
  );
  const items = e.status === "closed" ? archive.data : e.fortunes;
  return (
    <>
      {!embedded && <Heading event={e} />}
      <div className="banitsa-layout">
        <Plate event={e} />
        <section className="card stack fortune-box">
          <h2>Късметите от баницата</h2>
          {e.status === "closed" && (
            <Feedback error={archive.error} busy={archive.isPending} />
          )}
          {items?.length === 0 && <p>Няма късмети за показване.</p>}
          {!!items?.length && (
            <div
              className="fortune-sheets"
              role="region"
              aria-label="Късметите от баницата"
              tabIndex={0}
            >
              {items.map((f, i) => (
                <article className="fortune-sheet" key={i}>
                  <blockquote>{f.display_text}</blockquote>
                  <strong>{authorLabel(f)}</strong>
                </article>
              ))}
            </div>
          )}
        </section>
      </div>
    </>
  );
}

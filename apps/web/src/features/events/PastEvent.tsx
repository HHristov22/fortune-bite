import { archivedFortunes } from "./api";
import { authorLabel } from "../../shared/authorLabel";
import { useData } from "../../shared/api/client";
import { useReadableData } from "../../shared/api/requestPolicy";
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
    archivedFortunes(e.id, e.ends_at),
    undefined,
    e.status === "closed",
  );
  const results = useReadableData(archive);
  const items = e.status === "closed" ? results : e.fortunes;
  const hasResults = results?.some((f) => f.recipient_name);
  const title = hasResults
    ? "На кого какво се падна?"
    : "Късметите от баницата";
  return (
    <>
      {!embedded && <Heading event={e} />}
      <div className="banitsa-layout">
        <Plate event={e} />
        <section className="card stack fortune-box">
          <h2>{title}</h2>
          {e.status === "closed" && (
            <Feedback error={archive.error} busy={archive.isPending} />
          )}
          {items?.length === 0 && <p>Няма късмети за показване.</p>}
          {!!items?.length && (
            <div
              className="fortune-sheets recap-list"
              role="region"
              aria-label={title}
              tabIndex={0}
            >
              {items.map((f, i) => {
                const recipient = "recipient_name" in f && f.recipient_name;
                return (
                  <article className="fortune-sheet recap-slip" key={i}>
                    {recipient ? (
                      <div className="recap-recipient">
                        <b>{recipient}</b>
                        <span>№ {i + 1}</span>
                      </div>
                    ) : hasResults ? (
                      <div className="recap-recipient">Без получател</div>
                    ) : null}
                    <blockquote>{f.display_text}</blockquote>
                    <footer>{authorLabel(f)}</footer>
                  </article>
                );
              })}
            </div>
          )}
        </section>
      </div>
    </>
  );
}

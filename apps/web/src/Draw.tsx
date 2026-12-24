import type { components } from "./api/generated/types";
import { Listen } from "./Voice";
import { useRef } from "react";
import { Link, useSearchParams } from "react-router-dom";
import { api, ApiError, client, useAction, useData } from "./api";
import { Back, Feedback } from "./ui";
import { Banitsa } from "./Banitsa";
import "./draw.css";

type Result = components["schemas"]["Result"];
type Personal = components["schemas"]["Personal"];
type Previous = components["schemas"]["History"];
const date = (s: string) =>
  new Date(s).toLocaleString("bg-BG", {
    dateStyle: "long",
    timeStyle: "short",
  });
function Strip({ result: r }: { result: Result }) {
  return (
    <div className="strip stack">
      <blockquote>{r.display_text}</blockquote>
      <b>От {r.author_username ? "@" + r.author_username : "FortuneBite"}</b>
      {r.audio_url && (
        <>
          <Listen key={r.audio_url} url={r.audio_url} label="Чуй късмета" />
          <p>Синтетичен глас</p>
        </>
      )}
    </div>
  );
}
export function Draw({ base }: { base: string }) {
  const path = base + "/me";
  const me = useData<Personal>(path, 10000);
  // Keep the action key through an uncertain network response.
  const pending = useRef<string | null>(null);
  const draw = useAction(
    async () => {
      const request_id = (pending.current ??= crypto.randomUUID());
      try {
        return await api<Result>(base + "/draw", "POST", { request_id });
      } catch (error) {
        if (
          error instanceof ApiError &&
          error.status > 0 &&
          error.status < 500
        ) {
          pending.current = null;
          throw error;
        }
        return await api<Result>(base + "/draw", "POST", { request_id });
      }
    },
    (result) => {
      pending.current = null;
      client.setQueryData<Personal>([path], (old) => {
        if (!old || old.results.some((r) => r.draw_id === result.draw_id))
          return old;
        const remaining = Math.max(0, old.remaining - 1);
        return {
          ...old,
          result,
          results: [result, ...old.results],
          remaining,
          can_draw: remaining > 0,
        };
      });
    },
  );
  if (me.error || !me.data)
    return <Feedback error={me.error} busy={me.isPending} />;
  const { result, results, remaining, total, can_draw, status } = me.data;
  const revealed = !!result && result.draw_id === draw.data?.draw_id;
  return (
    <section
      className={"draw-stage stack" + (revealed ? " reveal" : "")}
      aria-label="Теглене"
    >
      <div className="tray" key={"tray-" + result?.draw_id}>
        <Banitsa total={total} remaining={remaining} />
      </div>
      <div className="tray-count" aria-live="polite">
        Остават{" "}
        <strong>
          {remaining} от {total}
        </strong>
      </div>
      {can_draw ? (
        <button
          disabled={draw.isPending || me.isFetching}
          onClick={() => draw.mutate(undefined)}
        >
          {draw.isPending
            ? "Теглене…"
            : result
              ? "Изтегли още един"
              : "Изтегли късмет"}
        </button>
      ) : (
        <p>
          {status === "open"
            ? "Няма готови късмети."
            : "В момента тегленето не е отворено."}
        </p>
      )}
      <Feedback error={draw.error} />
      {result && (
        <div key={result.draw_id} role="status">
          <Strip result={result} />
        </div>
      )}
      {result && (
        <Link className="text" to={"/history?event=" + result.event_id}>
          Моите късмети от този празник · {results.length} →
        </Link>
      )}
    </section>
  );
}
export function History() {
  const [params] = useSearchParams();
  const event = params.get("event");
  const history = useData<Previous[]>("/history");
  const items = history.data?.filter((r) => !event || r.event_id === event);
  return (
    <>
      <Back to="/groups">Моите групи</Back>
      <h1>Моите късмети</h1>
      {event && (
        <Link className="text" to="/history">
          Виж всички празници
        </Link>
      )}
      <p>Само ти виждаш своите резултати до 90 дни след края на празника.</p>
      <Feedback busy={history.isPending} error={history.error} />
      {items?.length === 0 && <p>Все още нямаш изтеглени късмети.</p>}
      <div className="tiles">
        {items?.map((r) => (
          <article key={r.draw_id} className="stack card">
            <h2>
              <Link to={"/events/" + r.event_id}>{r.title}</Link>
            </h2>
            <p>
              {r.group_name} · {date(r.drawn_at)}
            </p>
            <Strip result={r} />
            <p>Достъпен до {date(r.available_until)}</p>
          </article>
        ))}
      </div>
    </>
  );
}

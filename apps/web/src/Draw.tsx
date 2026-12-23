import { Listen } from "./Voice";
import { useState } from "react";
import { Link } from "react-router-dom";
import { api, ApiError, client, useAction, useData } from "./api";
import { Back, Feedback } from "./ui";
import { Cookie } from "./Cookie";

type Result = {
  event_id: string;
  display_text: string;
  author_username: string | null;
  drawn_at: string;
  audio_url: string | null;
};
type Personal = {
  can_draw: boolean;
  result: Result | null;
  available_until: string | null;
};
type Previous = Result & {
  title: string;
  group_name: string;
  available_until: string;
};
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
  const [checking, setChecking] = useState(false);
  const draw = useAction(
    async () => {
      try {
        return await api<Result>(base + "/draw", "POST", {});
      } catch (error) {
        if (error instanceof ApiError && error.status > 0 && error.status < 500)
          throw error;
        setChecking(true);
        try {
          const latest = await me.refetch();
          if (latest.data?.result) return latest.data.result;
          throw error;
        } finally {
          setChecking(false);
        }
      }
    },
    (result) =>
      client.setQueryData<Personal>([path], (old) =>
        old ? { ...old, result, can_draw: false } : undefined,
      ),
  );
  if (me.error || !me.data)
    return <Feedback error={me.error} busy={me.isPending} />;
  const { result, can_draw, available_until } = me.data;
  return (
    <section
      className={"draw stack " + (draw.isSuccess && result ? "reveal" : "")}
      aria-live="polite"
    >
      <Cookie open={!!result && draw.isSuccess} />
      {result ? (
        <>
          <Strip result={result} />
          {available_until && (
            <p>В личната ти история до {date(available_until)}</p>
          )}
        </>
      ) : can_draw ? (
        <>
          <button
            disabled={draw.isPending || me.isFetching}
            onClick={() => draw.mutate(undefined)}
          >
            {draw.isPending ? "Теглене…" : "Изтегли късмет"}
          </button>
          {checking && (
            <p role="status">Проверяваме дали късметът ти е запазен.</p>
          )}
          <Feedback error={draw.error} />
        </>
      ) : (
        <p>В момента тегленето не е отворено.</p>
      )}
    </section>
  );
}
export function History() {
  const history = useData<Previous[]>("/history");
  return (
    <>
      <Back to="/groups">Моите групи</Back>
      <h1>Моите късмети</h1>
      <p>Само ти виждаш своите резултати до 90 дни след края на празника.</p>
      <Feedback busy={history.isPending} error={history.error} />
      {history.data?.length === 0 && <p>Все още нямаш изтеглени късмети.</p>}
      <div className="tiles">
        {history.data?.map((r) => (
          <article key={r.event_id} className="stack card">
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

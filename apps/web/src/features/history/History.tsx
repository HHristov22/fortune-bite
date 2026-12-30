import { useFallback } from "../../shared/api/live";
import { minute } from "../../shared/api/client";
import { historyPage, pageSize } from "./api";
import { historyPollInterval } from "./queries";
import { Link, useSearchParams } from "react-router-dom";
import { useInfiniteQuery } from "@tanstack/react-query";
import { Back, Feedback } from "../../shared/components/ui";
import { Strip } from "../draws/Strip";

const date = (s: string) =>
  new Date(s).toLocaleString("bg-BG", {
    dateStyle: "long",
    timeStyle: "short",
  });
export function History() {
  const [params] = useSearchParams();
  const event = params.get("event");
  const draw = params.get("draw");
  const fallback = useFallback(15000);
  const history = useInfiniteQuery({
    queryKey: ["/history", event, draw],
    initialPageParam: "",
    staleTime: 5 * minute,
    gcTime: 5 * minute,
    queryFn: ({ pageParam, signal }) =>
      historyPage(event, draw, pageParam, signal),
    refetchInterval: (q) =>
      fallback ? historyPollInterval(q.state.data?.pages) : false,
    getNextPageParam: (last) =>
      last.length === pageSize ? last[last.length - 1].draw_id : undefined,
  });
  const items = history.data?.pages.flat();
  return (
    <>
      <Back to="/groups">Моите трапези</Back>
      <h1>Моите късмети</h1>
      {(event || draw) && (
        <Link className="text" to="/history">
          Виж всички мои късмети
        </Link>
      )}
      <Feedback busy={history.isPending} error={history.error} />
      {items?.length === 0 && (
        <p>
          {draw
            ? "Този късмет не е в твоята история."
            : event
              ? "Нямаш запазени късмети от този празник."
              : "Тук ще се появят късметите ти от всяка трапеза."}
        </p>
      )}
      <div className="tiles">
        {items?.map((r) => (
          <article key={r.draw_id} className="stack card">
            <h2>
              {r.accessible ? (
                <Link to={"/events/" + r.event_id}>{r.title}</Link>
              ) : (
                r.title
              )}
            </h2>
            <p>
              {r.group_name && r.group_name !== r.title
                ? r.group_name + " · "
                : null}
              <Link
                className="text"
                to={"/history?draw=" + r.draw_id}
                aria-label={"Отвори късмета от " + date(r.drawn_at)}
              >
                {date(r.drawn_at)}
              </Link>
            </p>
            <Strip result={r} />
          </article>
        ))}
      </div>
      {history.hasNextPage && (
        <button
          className="secondary"
          disabled={history.isFetching}
          onClick={() => void history.fetchNextPage()}
        >
          Още късмети
        </button>
      )}
    </>
  );
}

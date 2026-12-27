import type { components } from "./api/generated/types";
import { Listen } from "./Voice";
import { useEffect, useId, useRef, useState } from "react";
import { Link, useSearchParams } from "react-router-dom";
import { api, ApiError, client, useAction, useData } from "./api";
import { useInfiniteQuery } from "@tanstack/react-query";
import { Back, Feedback, Modal } from "./ui";
import { Banitsa } from "./Banitsa";
import { trayCount } from "./GroupSummary";
import "./draw.css";

type Result = components["schemas"]["Result"];
type Personal = components["schemas"]["Personal"];
type Previous = components["schemas"]["History"];
const date = (s: string) =>
  new Date(s).toLocaleString("bg-BG", {
    dateStyle: "long",
    timeStyle: "short",
  });
function Ribbon() {
  const id = useId();
  return (
    <svg aria-hidden="true" className="silk" viewBox="0 0 220 132">
      <defs>
        <linearGradient id={id + "satin"} x1="0" x2="0.9" y1="0" y2="0.4">
          <stop stopColor="#780e21" />
          <stop offset=".18" stopColor="#ca132e" />
          <stop offset=".38" stopColor="#ff6956" />
          <stop offset=".52" stopColor="#e72536" />
          <stop offset=".8" stopColor="#b80926" />
          <stop offset="1" stopColor="#6d0921" />
        </linearGradient>
        <linearGradient id={id + "fold"} x1="0" x2=".2" y1="0" y2="1">
          <stop stopColor="#ee3648" />
          <stop offset=".55" stopColor="#9a0a22" />
          <stop offset="1" stopColor="#50081a" />
        </linearGradient>
      </defs>
      <rect
        className="tie-band"
        x="96"
        y="46"
        width="28"
        height="40"
        rx="4"
        fill={"url(#" + id + "satin)"}
      />
      {[false, true].map((right) => (
        <g
          key={String(right)}
          transform={right ? "translate(220 0) scale(-1 1)" : undefined}
        >
          <g className="tie-half">
            <path
              className="tie-tail"
              d="M111 64C84 57 74 87 30 88L45 100 35 113C89 106 86 77 113 73Z"
              fill={"url(#" + id + "satin)"}
            />
            <g className="tie-loop">
              <path
                d="M109 65C100 53 73 18 47 28C34 33 33 55 42 70Q56 90 109 70Z"
                fill={"url(#" + id + "satin)"}
              />
              <path
                d="M108 68C79 77 47 81 44 66C41 49 84 54 108 68Z"
                fill={"url(#" + id + "fold)"}
              />
              <path
                d="M44 65Q47 45 104 66M51 30Q68 24 83 40"
                fill="none"
                stroke="#ffafa0"
                strokeWidth="1.5"
                opacity=".65"
              />
            </g>
          </g>
        </g>
      ))}
      <path
        className="tie-knot"
        d="M98 54Q110 50 123 55L121 76Q109 83 97 76Z"
        fill={"url(#" + id + "satin)"}
      />
    </svg>
  );
}

export function authorLabel(item: Pick<Result, "author_name" | "source">) {
  return (
    "От " +
    (item.source === "builtin" ? "FortuneBite" : item.author_name || "гост")
  );
}

function Strip({
  result: r,
  opening = false,
}: {
  result: Result;
  opening?: boolean;
}) {
  const paper = useRef<HTMLDivElement>(null);
  useEffect(() => {
    const container = paper.current?.parentElement;
    if (!opening || !container) return;
    const box = container.getBoundingClientRect();
    if (box.bottom > window.innerHeight && box.top > 0) {
      container.scrollIntoView({
        block: box.height > window.innerHeight ? "start" : "nearest",
        behavior: window.matchMedia("(prefers-reduced-motion: reduce)").matches
          ? "instant"
          : "smooth",
      });
    }
  }, [opening]);
  return (
    <div className="fortune-scroll" ref={paper}>
      <div className="paper-roll roll-head" aria-hidden="true" />
      <div className="strip stack">
        <svg className="gilding" viewBox="0 0 128 20" aria-hidden="true">
          <path d="M0 10H47M81 10H128" stroke="currentColor" />
          <path
            d="M64 0Q65 9 73 10Q65 11 64 20Q63 11 55 10Q63 9 64 0M51 7L54 10 51 13 48 10ZM77 7L80 10 77 13 74 10Z"
            fill="currentColor"
          />
        </svg>
        <blockquote>{r.display_text}</blockquote>
        <b>{authorLabel(r)}</b>
        {r.audio_url && (
          <Listen key={r.audio_url} url={r.audio_url} label="Чуй късмета" />
        )}
      </div>
      <div className="paper-roll roll-foot" aria-hidden="true" />
      {opening && <Ribbon />}
    </div>
  );
}
export function Draw({ base }: { base: string }) {
  const path = base + "/me";
  const me = useData<Personal>(path, 5000);
  // Keep the action key through an uncertain network response.
  const user = client.getQueryData<{ id: string }>(["/me"]);
  const storageKey = "draw:" + user?.id + ":" + base;
  const pending = useRef<string | null>(null);
  function clearPending() {
    pending.current = null;
    try {
      sessionStorage.removeItem(storageKey);
    } catch {
      /* storage disabled */
    }
  }
  useEffect(() => {
    try {
      pending.current = sessionStorage.getItem(storageKey);
      if (
        pending.current &&
        me.data?.results.some((r) => r.request_id === pending.current)
      )
        clearPending();
    } catch {
      /* in-memory fallback */
    }
  }, [storageKey, me.data]);
  const draw = useAction(
    async () => {
      const request_id = (pending.current ??= crypto.randomUUID());
      try {
        sessionStorage.setItem(storageKey, request_id);
      } catch {
        /* in-memory fallback */
      }
      try {
        return await api<Result>(base + "/draw", "POST", { request_id });
      } catch (error) {
        if (
          error instanceof ApiError &&
          error.status > 0 &&
          error.status < 500
        ) {
          clearPending();
          throw error;
        }
        return await api<Result>(base + "/draw", "POST", { request_id });
      }
    },
    (result) => {
      clearPending();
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
  const { result, results, can_draw, status } = me.data;
  const { remaining, total } = trayCount(me.data);
  const revealed = !!result && result.draw_id === draw.data?.draw_id;
  return (
    <section
      className={"draw-stage stack" + (revealed ? " reveal" : "")}
      aria-label="Баница с късмети"
    >
      <div className="tray" key={"tray-" + result?.draw_id}>
        <Banitsa total={total} remaining={remaining} />
      </div>
      <div className="tray-count" aria-live="polite">
        {remaining === 1 ? "Остава" : "Остават"}{" "}
        <strong>
          {remaining} от {total}
        </strong>
      </div>
      {me.data.pending > 0 && (
        <p role="status">
          Подготвяме още {me.data.pending}{" "}
          {me.data.pending === 1 ? "парче" : "парчета"}.
        </p>
      )}
      {me.data.failed > 0 && (
        <p>
          {me.data.failed === 1
            ? "Един късмет остана без запис."
            : `${me.data.failed} късмета останаха без запис.`}{" "}
        </p>
      )}
      {can_draw ? (
        <button
          disabled={draw.isPending || me.isFetching}
          onClick={() => draw.mutate(undefined)}
        >
          {draw.isPending
            ? "Режем парче…"
            : result
              ? "Още едно парче"
              : "Вземи си парче"}
        </button>
      ) : (
        <p>
          {status === "open"
            ? me.data.pending || me.data.failed
              ? "Изчакай следващото парче."
              : "Останаха само трохи!"
            : status === "scheduled"
              ? "Баницата още е във фурната."
              : "Прибрахме тавата."}
        </p>
      )}
      <Feedback error={draw.error} />
      {result && (
        <div className="draw-result" key={result.draw_id} role="status">
          <Strip result={result} opening={revealed} />
        </div>
      )}
      {result && (
        <Link className="text" to={"/history?event=" + result.event_id}>
          Моите късмети от тази трапеза · {results.length} →
        </Link>
      )}
    </section>
  );
}
export function History() {
  const [params] = useSearchParams();
  const event = params.get("event");
  const draw = params.get("draw");
  const [remove, setRemove] = useState<string>();
  const history = useInfiniteQuery({
    queryKey: ["/history", event, draw],
    initialPageParam: "",
    queryFn: ({ pageParam, signal }) => {
      const params = new URLSearchParams({ limit: "20" });
      if (event) params.set("event", event);
      if (draw) params.set("draw", draw);
      if (pageParam) params.set("before", pageParam);
      return api<Previous[]>("/history?" + params, "GET", undefined, signal);
    },
    refetchInterval: (q) =>
      q.state.data?.pages.some((page) => page.some((r) => r.audio_url))
        ? 15000
        : false,
    getNextPageParam: (last) =>
      last.length === 20 ? last[last.length - 1].draw_id : undefined,
  });
  const items = history.data?.pages.flat();
  const forget = useAction(
    (id: string) => api("/history/" + id, "DELETE"),
    () => setRemove(undefined),
  );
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
              : "Вземи си парче и тук ще намериш своя късмет."}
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
            <button className="quiet" onClick={() => setRemove(r.draw_id)}>
              Премахни от историята
            </button>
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
      {remove && (
        <Modal
          title="Да премахна ли късмета?"
          onClose={() => setRemove(undefined)}
        >
          <p>
            Късметът ще изчезне от историята ти завинаги. Парчето няма да се
            върне в тавата.
          </p>
          <Feedback error={forget.error} />
          <div className="row">
            <button className="secondary" onClick={() => setRemove(undefined)}>
              Отказ
            </button>
            <button
              disabled={forget.isPending}
              onClick={() => forget.mutate(remove)}
            >
              Премахни
            </button>
          </div>
        </Modal>
      )}
    </>
  );
}

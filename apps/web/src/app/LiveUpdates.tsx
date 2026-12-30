import { signalBatch } from "./signalBatch";
import { useQueryClient, type Query } from "@tanstack/react-query";
import { useEffect, useState, type ReactNode } from "react";
import { incoming, openInboxStream } from "../features/invitations/api";
import { Live } from "../shared/api/live";

function tableData(query: Query) {
  const [key] = query.queryKey;
  return (
    typeof key === "string" && /^\/(groups|events|history)(\/|$)/.test(key)
  );
}

// Signals carry no account or table data. Only protected reads can refresh
// a screen. Keep a single connection across route changes for this session.
export function LiveUpdates({ children }: { children: ReactNode }) {
  const client = useQueryClient();
  const [live, setLive] = useState(false);
  useEffect(() => {
    const { queue, close } = signalBatch(client);
    let stream: EventSource | undefined;
    let retry: number | undefined;

    function disconnect() {
      window.clearTimeout(retry);
      if (stream) {
        stream.onmessage = null;
        stream.onerror = null;
        stream.close();
        stream = undefined;
      }
    }
    function connect() {
      disconnect();
      setLive(false);
      if (document.hidden || !window.EventSource) return;
      const source = (stream = openInboxStream());
      source.onmessage = ({ data }) => {
        if (data === "sync") {
          queue((q) => q.queryKey[0] === incoming.path);
          return;
        }
        if (data === "ready") {
          // Reconcile changes missed between snapshots and LISTEN, including
          // while backgrounded. A legacy inbox-only stream never sends ready.
          setLive(true);
          window.clearTimeout(retry);
          retry = window.setTimeout(connect, 65_000);
        } else if (data === "access") {
          client.removeQueries({ type: "inactive", predicate: tableData });
        } else if (data !== "tables") return;
        queue(tableData);
      };
      source.onerror = () => {
        setLive(false);
        if (source.readyState === EventSource.CLOSED) {
          window.clearTimeout(retry);
          retry = window.setTimeout(connect, 30000);
        }
      };
    }
    connect();
    window.addEventListener("pagehide", disconnect);
    document.addEventListener("visibilitychange", connect);
    return () => {
      document.removeEventListener("visibilitychange", connect);
      window.removeEventListener("pagehide", disconnect);
      close();
      disconnect();
    };
  }, [client]);
  return <Live.Provider value={live}>{children}</Live.Provider>;
}

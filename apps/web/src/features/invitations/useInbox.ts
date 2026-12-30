import { useQueryClient } from "@tanstack/react-query";
import { useEffect, useState } from "react";
import { useData } from "../../shared/api/client";
import { incoming, openInboxStream } from "./api";

// An opaque SSE signal prompts a fresh, session-scoped inbox read. Fall back
// to periodic reads when streams are unavailable. A reconnect always syncs.
export function useInbox() {
  const client = useQueryClient();
  const [live, setLive] = useState(false);
  const inbox = useData(incoming, live ? undefined : 20000);
  useEffect(() => {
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
      source.onmessage = () => {
        setLive(true);
        void client.invalidateQueries({ queryKey: [incoming.path] });
      };
      source.onerror = () => {
        setLive(false);
        if (source.readyState === EventSource.CLOSED)
          retry = window.setTimeout(connect, 30000);
      };
    }
    connect();
    window.addEventListener("pagehide", disconnect);
    document.addEventListener("visibilitychange", connect);
    return () => {
      document.removeEventListener("visibilitychange", connect);
      window.removeEventListener("pagehide", disconnect);
      disconnect();
    };
  }, [client]);
  return inbox.data;
}

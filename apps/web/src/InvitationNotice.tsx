import { Mail, X } from "lucide-react";
import { useEffect, useRef, useState } from "react";
import { Link } from "react-router-dom";
import { client, useData } from "./api";
import type { components } from "./api/generated/types";
import "./invitation-notice.css";

type Invite = components["schemas"]["Incoming"];

// An opaque SSE signal prompts a fresh, session-scoped inbox read. Fall back
// to periodic reads when streams are unavailable. A reconnect always syncs.
export function useInbox() {
  const [live, setLive] = useState(false);
  const inbox = useData<Invite[]>("/invitations", live ? undefined : 20000);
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
      const source = (stream = new EventSource("/api/v1/invitations/stream"));
      source.onmessage = () => {
        setLive(true);
        void client.invalidateQueries({ queryKey: ["/invitations"] });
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
  }, []);
  return inbox.data;
}

export function InvitationNotice({
  invitations,
}: {
  invitations: Invite[] | undefined;
}) {
  const prior = useRef<Set<string> | null>(null);
  const [notice, show] = useState<Invite | null>(null);
  useEffect(() => {
    if (!invitations) return;
    const previous = prior.current;
    const next = new Set(invitations.map((i) => i.id));
    prior.current = next;
    if (!previous) return;
    const added = invitations.find((i) => !previous.has(i.id));
    if (added && !document.hidden) {
      show(added);
      navigator.vibrate?.([100, 50, 100]);
    } else {
      show((current) => (current && next.has(current.id) ? current : null));
    }
  }, [invitations]);
  useEffect(() => {
    if (!notice) return;
    const id = window.setTimeout(() => show(null), 8000);
    return () => window.clearTimeout(id);
  }, [notice]);
  if (!notice) return null;
  return (
    <aside className="invitation-notice" role="status">
      <Mail aria-hidden="true" />
      <Link to="/invitations" onClick={() => show(null)}>
        <strong>Нова покана</strong>
        <span>
          @{notice.invited_by} те кани на „{notice.group_name}“.
        </span>
      </Link>
      <button
        className="quiet"
        aria-label="Скрий известието"
        onClick={() => show(null)}
      >
        <X />
      </button>
    </aside>
  );
}

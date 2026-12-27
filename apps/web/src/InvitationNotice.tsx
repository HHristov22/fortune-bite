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

// Combine nearby deliveries without announcing old invitations on first load,
// repeating dismissed notices or extending a toast on every inbox refresh.
export function mergeNotice<T extends Pick<Invite, "id">>(
  current: T[],
  pending: Set<string>,
  added: T[],
) {
  const remaining = current.filter((i) => pending.has(i.id));
  if (!added.length && remaining.length === current.length) return current;
  return [...added, ...remaining];
}

export function InvitationNotice({
  invitations,
}: {
  invitations: Invite[] | undefined;
}) {
  const prior = useRef<Set<string> | null>(null);
  const [notice, show] = useState<Invite[]>([]);
  useEffect(() => {
    if (!invitations) return;
    const previous = prior.current;
    const next = new Set(invitations.map((i) => i.id));
    prior.current = next;
    if (!previous) return;
    const added = document.hidden
      ? []
      : invitations.filter((i) => !previous.has(i.id));
    show((current) => mergeNotice(current, next, added));
    if (added.length) navigator.vibrate?.([100, 50, 100]);
  }, [invitations]);
  useEffect(() => {
    if (!notice.length) return;
    const id = window.setTimeout(() => show([]), 8000);
    return () => window.clearTimeout(id);
  }, [notice]);
  if (!notice.length) return null;
  return (
    <aside className="invitation-notice" role="status">
      <Mail aria-hidden="true" />
      <Link to="/invitations" onClick={() => show([])}>
        {notice.length === 1 ? (
          <>
            <strong>Нова покана</strong>
            <span>
              {notice[0].invited_by} те кани на „{notice[0].group_name}“.
            </span>
          </>
        ) : (
          <>
            <strong>{notice.length} нови покани</strong>
            <span>Последната е от {notice[0].invited_by}.</span>
          </>
        )}
      </Link>
      <button
        className="quiet"
        aria-label="Скрий известието"
        onClick={() => show([])}
      >
        <X />
      </button>
    </aside>
  );
}

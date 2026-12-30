import { lazy, Suspense, useEffect, useRef, useState } from "react";
import { Link, NavLink, useLocation } from "react-router-dom";
import {
  History,
  MessageCircleHeart,
  Mail,
  Menu,
  UserRound,
  UsersRound,
  LogOut,
  X,
} from "lucide-react";
import { useInbox } from "../features/invitations/useInbox";
import { InvitationNotice } from "../features/invitations/InvitationNotice";

import { Logo } from "../shared/components/Logo";
import { Avatar } from "../shared/components/Avatar";
import { Feedback } from "../shared/components/ui";
import type { components } from "../api/generated/types";

const FeedbackDialog = lazy(() =>
  import("../features/feedback/FeedbackDialog").then((m) => ({
    default: m.FeedbackDialog,
  })),
);

type Profile = components["schemas"]["Profile"];
type Props = {
  me: Profile;
  signOut: () => void;
  busy: boolean;
  error: Error | null;
};

export function AccountMenu({ me, signOut, busy, error }: Props) {
  const invitations = useInbox();
  const count = invitations?.length;
  const [open, setOpen] = useState(false);
  const [loaded, setLoaded] = useState(false);
  const [feedback, setFeedback] = useState(false);
  const mobile = useRef(false);
  const restore = useRef(false);
  const trigger = useRef<HTMLButtonElement>(null);
  const desktop = useRef<HTMLButtonElement>(null);
  const ref = useRef<HTMLDialogElement>(null);
  const location = useLocation();
  useEffect(() => {
    setOpen(false);
    setFeedback(false);
  }, [location]);
  useEffect(() => {
    const dialog = ref.current!;
    if (!open) return;
    dialog.showModal();
    const wide = matchMedia("(min-width: 64rem)");
    const close = () => setOpen(false);
    wide.addEventListener("change", close);
    return () => {
      wide.removeEventListener("change", close);
      dialog.close();
    };
  }, [open]);
  useEffect(() => {
    if (!restore.current || feedback) return;
    restore.current = false;
    const entry = open
      ? ref.current?.querySelector<HTMLButtonElement>(".fb-entry")
      : desktop.current;
    (entry?.getClientRects().length ? entry : trigger.current)?.focus({
      preventScroll: true,
    });
  }, [feedback, open]);
  function closeFeedback() {
    restore.current = true;
    setFeedback(false);
    if (mobile.current && !matchMedia("(min-width: 64rem)").matches)
      setOpen(true);
  }
  const links = (drawer: boolean) => (
    <nav className="account-nav" aria-label="Меню">
      <div className="account-summary">
        <Avatar id={me.avatar_id} />
        <div>
          <strong>
            {me.first_name} {me.last_name}
          </strong>
          <p>@{me.username}</p>
        </div>
      </div>
      <NavLink to="/groups">
        <UsersRound />
        Моите трапези
      </NavLink>
      <NavLink to="/invitations">
        <Mail />
        Покани
        {count !== undefined && <span className="menu-count">{count}</span>}
      </NavLink>
      <NavLink to="/history">
        <History />
        Моите късмети
      </NavLink>
      <NavLink to="/profile">
        <UserRound />
        Моят профил
      </NavLink>
      <button
        type="button"
        className="fb-entry"
        ref={drawer ? undefined : desktop}
        aria-haspopup="dialog"
        aria-controls="fb-feedback-dialog"
        onClick={() => {
          mobile.current = drawer;
          setOpen(false);
          setLoaded(true);
          setFeedback(true);
        }}
      >
        <MessageCircleHeart aria-hidden="true" />
        Обратна връзка
      </button>
      <hr />
      <button type="button" className="quiet" disabled={busy} onClick={signOut}>
        <LogOut />
        Изход
      </button>
      <Feedback error={error} />
    </nav>
  );
  return (
    <>
      <InvitationNotice invitations={invitations} />
      <header className="masthead">
        <div className="wrap masthead-inner">
          <Link className="brand" to="/groups">
            <Logo compact />
          </Link>
          <button
            type="button"
            ref={trigger}
            className="menu-trigger"
            aria-label="Меню"
            aria-haspopup="dialog"
            aria-expanded={open}
            onClick={() => setOpen(true)}
          >
            <Menu />
            {!!count && <span className="unread-dot" />}
          </button>
        </div>
      </header>
      <aside className="menu-rail">{links(false)}</aside>
      <dialog
        className="menu-sheet"
        ref={ref}
        aria-label="Меню"
        onCancel={() => setOpen(false)}
        onClick={(ev) => {
          if (
            ev.target === ev.currentTarget &&
            ev.clientX < ev.currentTarget.getBoundingClientRect().left
          )
            setOpen(false);
        }}
      >
        <div className="row spread">
          <h2>Меню</h2>
          <button
            className="quiet"
            aria-label="Затвори"
            onClick={() => setOpen(false)}
          >
            <X />
          </button>
        </div>
        {open && links(true)}
      </dialog>
      {loaded && (
        <Suspense fallback={null}>
          <FeedbackDialog
            key={location.key}
            open={feedback}
            me={me}
            close={closeFeedback}
          />
        </Suspense>
      )}
    </>
  );
}

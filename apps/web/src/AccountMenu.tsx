import { useEffect, useRef, useState } from "react";
import { Link, NavLink, useLocation } from "react-router-dom";
import {
  History,
  Mail,
  Menu,
  UserRound,
  UsersRound,
  LogOut,
  X,
} from "lucide-react";
import { Logo } from "./Logo";
import { useData } from "./api";
import { Clipboard, Feedback } from "./ui";
import type { components } from "./api/generated/types";

type Profile = components["schemas"]["Profile"];
type Props = {
  me: Profile;
  signOut: () => void;
  busy: boolean;
  error: Error | null;
};

function Initials({ me }: { me: Profile }) {
  return (
    <span className="initials" aria-hidden="true">
      {me.first_name[0]}
      {me.last_name[0]}
    </span>
  );
}
export function AccountMenu({ me, signOut, busy, error }: Props) {
  const invitations = useData<components["schemas"]["Incoming"][]>(
    "/invitations",
    20000,
  );
  const count = invitations.data?.length;
  const [open, setOpen] = useState(false);
  const ref = useRef<HTMLDialogElement>(null);
  const location = useLocation();
  useEffect(() => setOpen(false), [location]);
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
  const links = (
    <nav className="account-nav" aria-label="Меню">
      <div className="account-summary">
        <Initials me={me} />
        <div>
          <strong>
            {me.first_name} {me.last_name}
          </strong>
          <p>@{me.username}</p>
        </div>
      </div>
      <NavLink to="/groups">
        <UsersRound />
        Моите групи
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
      <button type="button" className="quiet" disabled={busy} onClick={signOut}>
        <LogOut />
        Изход
      </button>
      <Feedback error={error} />
    </nav>
  );
  return (
    <>
      <header className="masthead">
        <div className="wrap masthead-inner">
          <Link className="brand" to="/groups">
            <Logo compact />
          </Link>
          <button
            type="button"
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
      <aside className="menu-rail">{links}</aside>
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
        {open && links}
      </dialog>
    </>
  );
}

export function ProfilePage({ me }: { me: Profile }) {
  return (
    <>
      <h1>Моят профил</h1>
      <section className="card stack profile-card">
        <Initials me={me} />
        <h2>
          {me.first_name} {me.middle_name} {me.last_name}
        </h2>
        <p>{me.email}</p>
        <div className="entry">
          <p>Потребителско име</p>
          <div className="row spread">
            <strong>@{me.username}</strong>
            <Clipboard value={"@" + me.username} />
          </div>
          <p>Приятелите ти могат да те поканят с това име.</p>
        </div>
      </section>
    </>
  );
}

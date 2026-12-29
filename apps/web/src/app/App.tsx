import { Feedback, Clipboard } from "../shared/components/ui";
import { useSession } from "../features/authentication/useSession";
import { History } from "../features/history/History";
import { Manage, EventPage } from "../features/events/EventPage";
import { Dashboard } from "../features/groups/Dashboard";
import { Inbox } from "../features/invitations/Inbox";
import { Join } from "../features/invitations/Join";
import { SettingsForm } from "../features/groups/SettingsForm";
import { GroupPage } from "../features/groups/GroupPage";
import { lazy, useEffect, useState } from "react";
import { Routes, Link, Route, Navigate, useLocation } from "react-router-dom";
import { Home } from "../features/home/Home";
import { AccountMenu } from "./AccountMenu";
import { ProfilePage } from "../features/profile/ProfilePage";

const Auth = lazy(() =>
  import("../features/authentication/Auth").then((m) => ({ default: m.Auth })),
);

export function App() {
  const { pathname } = useLocation();
  const [registered, setRegistered] = useState(false);
  // Keep the invitation in memory only, including during sign in or registration.
  const [invitation, setInvitation] = useState(() =>
    pathname === "/groups/join" && /^#[A-Z2-9]{10}$/.test(location.hash)
      ? location.hash.slice(1)
      : "",
  );

  const { me, logout, error, refetch, isPending } = useSession();
  useEffect(() => {
    if (!["/groups", "/register", "/groups/join"].includes(pathname))
      setRegistered(false);
    window.scrollTo(0, 0);

    document.querySelector<HTMLElement>("main")?.focus();
  }, [pathname]);
  if (isPending || (!me && error))
    return (
      <main className="welcome">
        <div>
          <Feedback busy={isPending} error={error} />
          {error && (
            <button onClick={() => void refetch()}>Опитай отново</button>
          )}
        </div>
      </main>
    );
  if (!me)
    return (
      <Routes>
        <Route path="/" element={<Home />}>
          <Route path="login" element={<Auth key="login" signup={false} />} />
          <Route
            path="register"
            element={
              <Auth
                key="register"
                signup
                onCreated={() => setRegistered(true)}
              />
            }
          />
        </Route>
        <Route path="/groups/join" element={<Navigate to="/login" replace />} />
        <Route path="*" element={<Navigate to="/" replace />} />
      </Routes>
    );
  return (
    <div className="workspace" key={me.id}>
      <AccountMenu
        me={me}
        signOut={() => logout.mutate(undefined)}
        busy={logout.isPending}
        error={logout.error}
      />
      <main key={pathname} className="content stack" tabIndex={-1}>
        <Feedback error={error} />
        {registered &&
          (pathname === "/groups" || pathname === "/groups/join") && (
            <section role="status" className="card new-account">
              <div className="row spread">
                <div>
                  <p>Запомни името си за вход</p>
                  <strong>@{me.username}</strong>
                </div>
                <Clipboard value={"@" + me.username} />
              </div>
              <Link className="link" to="/profile">
                Настройки на профила
              </Link>
            </section>
          )}
        {(!me.email || !me.gender) && pathname !== "/profile" ? (
          <Navigate to="/profile" replace />
        ) : (
          <Routes>
            <Route
              path="/groups"
              element={
                invitation ? (
                  <Navigate to="/groups/join" replace />
                ) : (
                  <Dashboard />
                )
              }
            />
            <Route path="/groups/new" element={<SettingsForm />} />
            <Route
              path="/groups/join"
              element={
                <Join invitation={invitation} clearInvitation={setInvitation} />
              }
            />
            <Route
              path="/groups/:groupId"
              element={<GroupPage userId={me.id} />}
            />
            <Route
              path="/groups/:groupId/manage"
              element={<GroupPage userId={me.id} manage />}
            />
            <Route
              path="/groups/:groupId/events/new"
              element={<Navigate to="../.." relative="path" replace />}
            />
            <Route
              path="/events/:eventId/manage"
              element={<Manage userId={me.id} />}
            />
            <Route
              path="/events/:eventId"
              element={<EventPage userId={me.id} />}
            />
            <Route path="/profile" element={<ProfilePage me={me} />} />
            <Route path="/history" element={<History />} />
            <Route path="/invitations" element={<Inbox />} />
            <Route path="*" element={<Navigate to="/groups" replace />} />
          </Routes>
        )}
      </main>
    </div>
  );
}

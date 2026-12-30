import { LiveUpdates } from "./LiveUpdates";
import { Feedback, Clipboard } from "../shared/components/ui";
import { useSession } from "../features/authentication/useSession";
import { lazy, Suspense, useEffect, useState } from "react";
import { Routes, Link, Route, Navigate, useLocation } from "react-router-dom";
import { Home } from "../features/home/Home";
import { AccountMenu } from "./AccountMenu";

import { useQueryClient } from "@tanstack/react-query";
import { csrfCookie, prefetch } from "../shared/api/client";
import { groups, overview } from "../features/groups/api";
import { voices } from "../features/audio/api";

const History = lazy(() =>
  import("../features/history/History").then((m) => ({ default: m.History })),
);
const Inbox = lazy(() =>
  import("../features/invitations/Inbox").then((m) => ({ default: m.Inbox })),
);
const Join = lazy(() =>
  import("../features/invitations/Join").then((m) => ({ default: m.Join })),
);
const ProfilePage = lazy(() =>
  import("../features/profile/ProfilePage").then((m) => ({
    default: m.ProfilePage,
  })),
);
const GroupPage = lazy(() =>
  import("../features/groups/GroupPage").then((m) => ({
    default: m.GroupPage,
  })),
);
const SettingsForm = lazy(() =>
  import("../features/groups/SettingsForm").then((m) => ({
    default: m.SettingsForm,
  })),
);
const Dashboard = lazy(() =>
  import("../features/groups/Dashboard").then((m) => ({
    default: m.Dashboard,
  })),
);
const Manage = lazy(() =>
  import("../features/events/EventPage").then((m) => ({ default: m.Manage })),
);
const EventPage = lazy(() =>
  import("../features/events/EventPage").then((m) => ({
    default: m.EventPage,
  })),
);

const Auth = lazy(() =>
  import("../features/authentication/Auth").then((m) => ({ default: m.Auth })),
);

export function App() {
  const { pathname } = useLocation();
  const client = useQueryClient();
  const [registered, setRegistered] = useState(false);
  // Keep the invitation in memory only, including during sign in or registration.
  const [invitation, setInvitation] = useState(() =>
    pathname === "/groups/join" && /^#[A-Z2-9]{10}$/.test(location.hash)
      ? location.hash.slice(1)
      : "",
  );

  const { me, logout, error, refetch, isPending } = useSession();
  // Load the target module and its authenticated data alongside /me. The
  // workspace stays hidden until the profile request confirms this session.
  useEffect(() => {
    if (!isPending || !csrfCookie(document.cookie)) return;
    const match = pathname.match(
      /^\/groups\/([0-9a-f-]{36})(?:\/manage)?\/?$/i,
    );
    if (match) {
      void import("../features/groups/GroupPage");
      void prefetch(client, overview(match[1]));
    } else if (pathname === "/groups/new") {
      void import("../features/groups/SettingsForm");
      void prefetch(client, voices);
    } else if (pathname === "/" || pathname === "/groups") {
      void import("../features/groups/Dashboard");
      void prefetch(client, groups);
    }
  }, [client, isPending, pathname]);
  useEffect(() => {
    if (!["/groups", "/register", "/groups/join"].includes(pathname))
      setRegistered(false);
    window.scrollTo(0, 0);

    document.querySelector<HTMLElement>("main")?.focus();
  }, [pathname]);
  // Render the same route tree before and after the anonymous /me response.
  // Remounting Home here drops pointer, motion and focus state on first load.
  const publicHome = pathname === "/" && !csrfCookie(document.cookie);
  if ((isPending && !publicHome) || (!me && error))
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
    <LiveUpdates key={me.id}>
      <div className="workspace">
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
          <Suspense fallback={<Feedback busy />}>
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
                    <Join
                      invitation={invitation}
                      clearInvitation={setInvitation}
                    />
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
          </Suspense>
        </main>
      </div>
    </LiveUpdates>
  );
}

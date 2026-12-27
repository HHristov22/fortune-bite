import { PageAnalytics } from "./PageAnalytics";
import { useActivity } from "./useActivity";
import { History } from "./Draw";
import { Manage, EventPage } from "./Events";
import {
  type TableCode,
  Dashboard,
  Inbox,
  Join,
  SettingsForm,
  GroupPage,
} from "./Groups";
import { createRoot } from "react-dom/client";
import { lazy, Suspense, useEffect, useState } from "react";
import {
  BrowserRouter,
  Routes,
  Link,
  Route,
  Navigate,
  useLocation,
} from "react-router-dom";
import { QueryClientProvider, useQuery } from "@tanstack/react-query";

import { api, ApiError, client, useAction } from "./api";
import { Home } from "./Home";
import { Clipboard, Feedback } from "./ui";
import { AccountMenu, ProfilePage } from "./AccountMenu";
import "@fontsource-variable/bitter";
import "@fontsource-variable/manrope";
import "./styles.css";
import "./workspace.css";
import type { components } from "./api/generated/types";
const Auth = lazy(() => import("./Auth").then((m) => ({ default: m.Auth })));
type Profile = components["schemas"]["Profile"];

function endSession() {
  client.clear();
  window.location.replace("/");
}
function App() {
  const { pathname } = useLocation();
  const [issued, setIssued] = useState<TableCode>();
  const [registered, setRegistered] = useState(false);
  // Keep the invitation in memory only, including during sign in or registration.
  const [invitation, setInvitation] = useState(() =>
    pathname === "/groups/join" && /^#[A-Z2-9]{10}$/.test(location.hash)
      ? location.hash.slice(1)
      : "",
  );

  const {
    data: me,
    isPending,
    error,
    refetch,
  } = useQuery({
    queryKey: ["/me"],
    queryFn: async ({ signal }) => {
      try {
        return await api<Profile>("/me", "GET", undefined, signal);
      } catch (e) {
        if (e instanceof ApiError && e.status === 401) return null;
        throw e;
      }
    },
  });
  useActivity(me?.id);
  const logout = useAction(() => api("/auth/logout", "POST"), endSession);
  useEffect(() => {
    if (
      issued &&
      (!me ||
        (pathname !== "/groups/new" && pathname !== "/groups/" + issued.id))
    )
      setIssued(undefined);
  }, [issued, me, pathname]);
  useEffect(() => {
    function restore(ev: PageTransitionEvent) {
      if (ev.persisted) {
        client.clear();
        window.location.reload();
      }
    }
    window.addEventListener("pageshow", restore);
    window.addEventListener("session-ended", endSession);
    return () => {
      window.removeEventListener("session-ended", endSession);
      window.removeEventListener("pageshow", restore);
    };
  }, []);
  useEffect(() => {
    if (!["/groups", "/register", "/groups/join"].includes(pathname))
      setRegistered(false);
    window.scrollTo(0, 0);

    document.querySelector<HTMLElement>("main")?.focus();
  }, [pathname]);
  if (isPending || error)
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
            <Route
              path="/groups/new"
              element={<SettingsForm onCreated={setIssued} />}
            />
            <Route
              path="/groups/join"
              element={
                <Join invitation={invitation} clearInvitation={setInvitation} />
              }
            />
            <Route
              path="/groups/:groupId"
              element={<GroupPage userId={me.id} issued={issued} />}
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
            <Route path="/events/:eventId" element={<EventPage />} />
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
createRoot(document.getElementById("root")!).render(
  <QueryClientProvider client={client}>
    <BrowserRouter>
      <PageAnalytics />
      <Suspense fallback={<Feedback busy />}>
        <App />
      </Suspense>
    </BrowserRouter>
  </QueryClientProvider>,
);

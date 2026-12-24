import { useActivity } from "./useActivity";
import { History } from "./Draw";
import { NewEvent, Manage, EventPage } from "./Events";
import { Dashboard, Inbox, Join, SettingsForm, GroupPage } from "./Groups";
import { createRoot } from "react-dom/client";
import { useEffect, useState } from "react";
import {
  BrowserRouter,
  Link,
  Routes,
  Route,
  Navigate,
  useLocation,
} from "react-router-dom";
import { QueryClientProvider, useQuery } from "@tanstack/react-query";
import { LogOut, UserRound } from "lucide-react";
import { api, ApiError, client, useAction } from "./api";
import { Auth, Home } from "./Auth";
import { Clipboard, Feedback, Modal } from "./ui";
import { Logo } from "./Logo";
import "@fontsource-variable/bitter";
import "@fontsource-variable/manrope";
import "./styles.css";
import type { components } from "./api/generated/types";
type Profile = components["schemas"]["Profile"];

function endSession() {
  client.clear();
  window.location.replace("/");
}
function App() {
  const { pathname } = useLocation();
  const [profile, setProfile] = useState(false);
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
    window.scrollTo(0, 0);
    setProfile(false);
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
        <Route path="/" element={<Home />} />
        <Route path="/login" element={<Auth key="login" signup={false} />} />
        <Route path="/register" element={<Auth key="register" signup />} />
        <Route path="*" element={<Navigate to="/" replace />} />
      </Routes>
    );
  return (
    <div key={me.id}>
      <header>
        <nav className="wrap row spread">
          <Link className="brand" to="/groups">
            <Logo compact />
          </Link>
          <div className="row">
            <button className="quiet" onClick={() => setProfile(true)}>
              <UserRound />@{me.username}
            </button>
            <button
              className="quiet"
              disabled={logout.isPending}
              onClick={() => logout.mutate(undefined)}
            >
              <LogOut />
              Изход
            </button>
          </div>
        </nav>
      </header>
      {profile && (
        <Modal title="Моят профил" onClose={() => setProfile(false)}>
          <div className="stack">
            <p>
              {me.first_name} {me.middle_name} {me.last_name}
              <br />
              {me.email}
            </p>
            <div className="row">
              <strong>@{me.username}</strong>
              <Clipboard value={"@" + me.username} />
            </div>
            <p>Приятелите ти могат да те поканят с това име.</p>
            <Link
              className="link"
              to="/history"
              onClick={() => setProfile(false)}
            >
              Моите късмети
            </Link>
          </div>
        </Modal>
      )}
      <main key={pathname} className="wrap content stack" tabIndex={-1}>
        <Feedback error={logout.error} />
        <Routes>
          <Route
            path="/groups"
            element={<Dashboard username={me.username} />}
          />
          <Route path="/groups/new" element={<SettingsForm />} />
          <Route path="/groups/join" element={<Join />} />
          <Route path="/groups/:groupId" element={<GroupPage />} />
          <Route
            path="/groups/:groupId/manage"
            element={<GroupPage manage />}
          />
          <Route path="/groups/:groupId/events/new" element={<NewEvent />} />
          <Route path="/events/:eventId/manage" element={<Manage />} />
          <Route path="/events/:eventId" element={<EventPage />} />
          <Route path="/history" element={<History />} />
          <Route path="/invitations" element={<Inbox />} />
          <Route path="*" element={<Navigate to="/groups" replace />} />
        </Routes>
      </main>
    </div>
  );
}
createRoot(document.getElementById("root")!).render(
  <QueryClientProvider client={client}>
    <BrowserRouter>
      <App />
    </BrowserRouter>
  </QueryClientProvider>,
);

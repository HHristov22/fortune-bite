import { useActivity } from "./useActivity";
import { History } from "./Draw";
import { NewEvent, Manage, EventPage } from "./Events";
import { Dashboard, Inbox, Join, SettingsForm, GroupPage } from "./Groups";
import { createRoot } from "react-dom/client";
import { useEffect } from "react";
import {
  BrowserRouter,
  Routes,
  Route,
  Navigate,
  useLocation,
} from "react-router-dom";
import { QueryClientProvider, useQuery } from "@tanstack/react-query";

import { api, ApiError, client, useAction } from "./api";
import { Auth, Home } from "./Auth";
import { Feedback } from "./ui";
import { AccountMenu, ProfilePage } from "./AccountMenu";
import "@fontsource-variable/bitter";
import "@fontsource-variable/manrope";
import "./styles.css";
import "./workspace.css";
import type { components } from "./api/generated/types";
type Profile = components["schemas"]["Profile"];

function endSession() {
  client.clear();
  window.location.replace("/");
}
function App() {
  const { pathname } = useLocation();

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
          <Route path="register" element={<Auth key="register" signup />} />
        </Route>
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
        <Routes>
          <Route path="/groups" element={<Dashboard />} />
          <Route path="/groups/new" element={<SettingsForm />} />
          <Route path="/groups/join" element={<Join />} />
          <Route path="/groups/:groupId" element={<GroupPage />} />
          <Route
            path="/groups/:groupId/manage"
            element={<GroupPage manage />}
          />
          <Route path="/groups/:groupId/events/new" element={<NewEvent />} />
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

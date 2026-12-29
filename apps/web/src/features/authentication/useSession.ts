import { useEffect } from "react";
import { useQuery } from "@tanstack/react-query";
import { client, ApiError, useAction } from "../../shared/api/client";
import { useReadableData } from "../../shared/api/requestPolicy";
import { account as profile, logout as signOut } from "./api";
import { useActivity } from "./useActivity";

function endSession() {
  client.clear();
  window.location.replace("/");
}
export function useSession() {
  const account = useQuery({
    queryKey: [profile.path],
    queryFn: async ({ signal }) => {
      try {
        return await profile.load(signal);
      } catch (e) {
        if (e instanceof ApiError && e.status === 401) return null;
        throw e;
      }
    },
  });
  const { isPending, error, refetch } = account;
  const me = useReadableData(account);
  useActivity(me?.id);
  const logout = useAction(signOut, endSession);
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
  return { me, logout, error, refetch, isPending };
}

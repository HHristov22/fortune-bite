import { useEffect, useCallback } from "react";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import { ApiError, minute, useAction } from "../../shared/api/client";
import { useReadableData } from "../../shared/api/requestPolicy";
import { account as profile, logout as signOut } from "./api";
import { useActivity } from "./useActivity";

export function useSession() {
  const client = useQueryClient();
  const endSession = useCallback(() => {
    client.clear();
    window.location.replace("/");
  }, [client]);
  const account = useQuery({
    queryKey: [profile.path],
    staleTime: 5 * minute,
    refetchOnWindowFocus: "always",
    queryFn: async ({ signal }) => {
      try {
        const user = await profile.load(signal);
        const previous = client.getQueryData<{ id: string } | null>([
          profile.path,
        ]);
        if (previous !== undefined && previous?.id !== user.id)
          client.removeQueries({
            predicate: (q) => q.queryKey[0] !== profile.path,
          });
        return user;
      } catch (e) {
        if (e instanceof ApiError && e.status === 401) {
          client.removeQueries({
            predicate: (q) => q.queryKey[0] !== profile.path,
          });
          return null;
        }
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
    function expired() {
      if (client.getQueryData([profile.path])) endSession();
    }
    window.addEventListener("pageshow", restore);
    window.addEventListener("session-ended", expired);
    return () => {
      window.removeEventListener("session-ended", expired);
      window.removeEventListener("pageshow", restore);
    };
  }, [client, endSession]);
  return { me, logout, error, refetch, isPending };
}

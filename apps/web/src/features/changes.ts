import { createContext, useContext } from "react";
import { useQueryClient, type QueryClient } from "@tanstack/react-query";
import { useAction } from "../shared/api/client";

// Mutations describe what changed. The application composes the readers
// interested in that change. Writers need no knowledge of those readers.
export type Change =
  | {
      kind: "contents" | "settings" | "draw" | "close" | "writers";
      event: string;
    }
  | { kind: "rename" | "delete" | "leave" | "member" | "invite"; group: string }
  | { kind: "create" | "join" | "decline" };

export type Refresh = (change: Change) => (conflict: boolean) => void;
export type QueryReader = Pick<QueryClient, "getQueryData">;
export type QueryRule = (
  change: Change,
  conflict: boolean,
  client: QueryReader,
) => (key: string, data: unknown, filter: unknown) => boolean;
export const QueryRules = createContext<readonly QueryRule[] | null>(null);

export function bindRefresh(
  client: QueryReader & Pick<QueryClient, "invalidateQueries">,
  rules: readonly QueryRule[],
): Refresh {
  return (change) => (conflict) => {
    const matches = rules.map((rule) => rule(change, conflict, client));
    void client.invalidateQueries({
      predicate: ({ queryKey: [key, filter], state: { data } }) =>
        typeof key === "string" &&
        matches.some((match) => match(key, data, filter)),
    });
  };
}

export function useChange<T, R = void>(
  fn: (data: T, refresh: Refresh) => Promise<R>,
  onSuccess?: (result: R) => void,
) {
  const refresh = useRefresh();
  return useAction((data: T) => fn(data, refresh), onSuccess);
}

export function useRefresh() {
  const client = useQueryClient();
  const rules = useContext(QueryRules);
  if (!rules) throw new Error("Missing query rules");
  return bindRefresh(client, rules);
}

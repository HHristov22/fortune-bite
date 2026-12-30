import { useQueryClient } from "@tanstack/react-query";
import { account } from "./api";

type Account = Awaited<ReturnType<typeof account.load>>;

export function useAccountCache() {
  const client = useQueryClient();
  const queryKey = [account.path];
  return {
    reload: () => client.invalidateQueries({ queryKey }),
    replace: (profile: Account) =>
      client.setQueryData<Account>(queryKey, (current) =>
        current?.id === profile.id ? profile : undefined,
      ),
    avatar: (id: string, value: number, expected: number) =>
      client.setQueryData<Account>(queryKey, (current) =>
        current?.id === id && current.avatar_id === expected
          ? { ...current, avatar_id: value }
          : undefined,
      ),
  };
}

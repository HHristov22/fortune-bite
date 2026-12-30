import { useQueryClient } from "@tanstack/react-query";
import { account } from "./api";

type Account = Awaited<ReturnType<typeof account.load>>;

export function useAccountCache() {
  const client = useQueryClient();
  const queryKey = [account.path];
  return {
    reload: () => client.invalidateQueries({ queryKey }),
    replace: (profile: Account) =>
      client.setQueryData<Account>(queryKey, profile),
  };
}

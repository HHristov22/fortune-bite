import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { renderToStaticMarkup } from "react-dom/server";
import { afterEach, expect, test, vi } from "vitest";
import { QueryRules, useChange } from "../features/changes";
import { deleteGroup, groups } from "../features/groups/api";
import { useData } from "../shared/api/client";
import { queryRules } from "./updates";

afterEach(() => vi.unstubAllGlobals());

test("a write invalidates only the provider from which its reader gets data", async () => {
  vi.stubGlobal("document", { cookie: "csrf=token" });
  vi.stubGlobal("fetch", async () => new Response(null, { status: 204 }));
  const first = new QueryClient();
  const second = new QueryClient();
  const key = [groups.path];
  first.setQueryData(key, [{ name: "First" }]);
  second.setQueryData(key, [{ name: "Second" }]);
  let remove!: (id: string) => Promise<unknown>;

  function Workspace() {
    const { data } = useData(groups);
    const action = useChange(deleteGroup);
    remove = action.mutateAsync;
    return <p>{data?.[0].name}</p>;
  }
  function render(client: QueryClient) {
    return renderToStaticMarkup(
      <QueryClientProvider client={client}>
        <QueryRules.Provider value={queryRules}>
          <Workspace />
        </QueryRules.Provider>
      </QueryClientProvider>,
    );
  }
  expect(render(first)).toContain("First");
  expect(render(second)).toContain("Second");
  await remove("g");
  expect(first.getQueryState(key)?.isInvalidated).toBe(false);
  expect(second.getQueryState(key)?.isInvalidated).toBe(true);
  first.clear();
  second.clear();
});

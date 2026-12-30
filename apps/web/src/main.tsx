import { PageAnalytics } from "./app/PageAnalytics";
import { createRoot } from "react-dom/client";
import { Suspense } from "react";
import { BrowserRouter } from "react-router-dom";
import {
  QueryCache,
  QueryClient,
  QueryClientProvider,
} from "@tanstack/react-query";
import { ApiError } from "./shared/api/client";
import { QueryRules } from "./features/changes";
import { queryRules } from "./app/updates";
import { Feedback } from "./shared/components/ui";
import { App } from "./app/App";
import "@fontsource-variable/bitter";
import "@fontsource-variable/manrope";
import "./app/styles.css";
import "./app/workspace.css";

const client = new QueryClient({
  queryCache: new QueryCache({
    onError(error, query) {
      // A retry or remount must never restore data after loss of access.
      if (error instanceof ApiError && [401, 403, 404].includes(error.status))
        query.setState({ data: undefined, dataUpdatedAt: 0 });
    },
  }),
  defaultOptions: { queries: { retry: false, staleTime: 0, gcTime: 0 } },
});

createRoot(document.getElementById("root")!).render(
  <QueryClientProvider client={client}>
    <QueryRules.Provider value={queryRules}>
      <BrowserRouter>
        <PageAnalytics />
        <Suspense fallback={<Feedback busy />}>
          <App />
        </Suspense>
      </BrowserRouter>
    </QueryRules.Provider>
  </QueryClientProvider>,
);

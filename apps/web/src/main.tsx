import { PageAnalytics } from "./app/PageAnalytics";
import { createRoot } from "react-dom/client";
import { Suspense } from "react";
import { BrowserRouter } from "react-router-dom";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { QueryRules } from "./features/changes";
import { queryRules } from "./app/updates";
import { Feedback } from "./shared/components/ui";
import { App } from "./app/App";
import "@fontsource-variable/bitter";
import "@fontsource-variable/manrope";
import "./app/styles.css";
import "./app/workspace.css";

const client = new QueryClient({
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

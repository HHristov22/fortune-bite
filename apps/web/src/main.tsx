import { PageAnalytics } from "./app/PageAnalytics";
import { createRoot } from "react-dom/client";
import { Suspense } from "react";
import { BrowserRouter } from "react-router-dom";
import { QueryClientProvider } from "@tanstack/react-query";
import { client } from "./shared/api/client";
import { Feedback } from "./shared/components/ui";
import { App } from "./app/App";
import "@fontsource-variable/bitter";
import "@fontsource-variable/manrope";
import "./app/styles.css";
import "./app/workspace.css";

createRoot(document.getElementById("root")!).render(
  <QueryClientProvider client={client}>
    <BrowserRouter>
      <PageAnalytics />
      <Suspense fallback={<Feedback busy />}>
        <App />
      </Suspense>
    </BrowserRouter>
  </QueryClientProvider>,
);

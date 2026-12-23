import createClient from "openapi-fetch";
import type { paths } from "./types";

export function createApi(csrf: () => string) {
  const api = createClient<paths>({ credentials: "same-origin" });
  api.use({ onRequest({request}) {
    if (!["GET", "HEAD"].includes(request.method)) request.headers.set("X-CSRF-Token", csrf());
    return request;
  }});
  return api;
}

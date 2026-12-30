import createClient, {
  type Client,
  type ClientPathsWithMethod,
  type FetchOptions,
  type FetchResponse,
  type ParseAs,
} from "openapi-fetch";
import type { paths } from "./types";

type GetPath = ClientPathsWithMethod<Client<paths>, "get">;
type MediaPath = {
  [P in GetPath]: Extract<
    keyof paths[P]["get"]["responses"][200]["content"],
    "text/event-stream" | `audio/${string}`
  > extends never
    ? never
    : P;
}[GetPath];

// Keep the original client for every operation except GETs that cannot use JSON.
type OrdinaryPaths = {
  [P in keyof paths]: P extends MediaPath ? Omit<paths[P], "get"> : paths[P];
};
type MediaOptions<P extends MediaPath> = FetchOptions<paths[P]["get"]> & {
  parseAs: Exclude<ParseAs, "json">;
};
type MediaResult<P extends MediaPath, Init> = Promise<
  FetchResponse<paths[P]["get"], Init, "application/json">
>;
type Api = Client<OrdinaryPaths> & {
  GET<P extends MediaPath, Init extends MediaOptions<P>>(
    path: P,
    options: Init,
  ): MediaResult<P, Init>;
  request<P extends MediaPath, Init extends MediaOptions<P>>(
    method: "get",
    path: P,
    options: Init,
  ): MediaResult<P, Init>;
};

export function createApi(csrf: () => string): Api {
  const api = createClient<paths>({ credentials: "same-origin" });
  api.use({
    onRequest({ request }) {
      if (!["GET", "HEAD"].includes(request.method))
        request.headers.set("X-CSRF-Token", csrf());
      return request;
    },
  });
  return api;
}

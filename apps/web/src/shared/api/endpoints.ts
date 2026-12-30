import type { paths } from "../../api/generated/types";
import { API_BASE, ApiError, request } from "./http";

type Routes = {
  [
    Path in keyof paths as Path extends `${typeof API_BASE}${infer Route}`
      ? Route
      : never
  ]: paths[Path];
};
type Method = "post" | "patch" | "put" | "delete";
type RouteFor<M extends Method | "get"> = {
  [R in keyof Routes]: Routes[R][M] extends { responses: unknown } ? R : never;
}[keyof Routes];
type ReadFor<Media extends string> = {
  [R in RouteFor<"get">]: Routes[R]["get"] extends {
    responses: { 200: { content: infer Content } };
  }
    ? Extract<keyof Content, Media> extends never
      ? never
      : R
    : never;
}[RouteFor<"get">];
type JsonRead = ReadFor<"application/json">;
type StreamRead = ReadFor<"text/event-stream" | `audio/${string}`>;

type Json<T> = T extends { content: { "application/json": infer Data } }
  ? Data
  : void;
type Result<Operation> = Operation extends { responses: infer Responses }
  ? Json<Responses[Extract<keyof Responses, 200 | 201 | 202 | 204>]>
  : never;
type Body<Operation> = Operation extends { requestBody: infer Request }
  ? { body: Json<Request> }
  : "requestBody" extends keyof Operation
    ? { body?: Json<NonNullable<Operation["requestBody"]>> }
    : { body?: never };
type Params<Operation> = Operation extends { parameters: infer P }
  ? Pick<P, Extract<keyof P, "path" | "query">>
  : never;

// Fail closed if the API adds an unsupported required header.
type Version<Operation> = Operation extends {
  parameters: { header: infer Header };
}
  ? Header extends { "if-match": string }
    ? { "if-match": string } extends Header
      ? { version: number }
      : never
    : never
  : { version?: never };

type ReadParams<Operation> = Params<Operation> &
  Version<Operation> & { anonymous?: boolean };
type ArgumentsFor<P> = {} extends P ? [P?] : [P];

type Options = {
  path?: Record<string, string>;
  query?: Record<string, unknown>;
  body?: unknown;
  signal?: AbortSignal;
  version?: number;
  refresh?: (conflict: boolean) => void;
  anonymous?: boolean;
};

function url(route: string, { path, query }: Options) {
  const resolved = route.replace(/\{(\w+)\}/g, (_, key) =>
    encodeURIComponent(path![key]),
  );
  const params = new URLSearchParams();
  for (const [name, value] of Object.entries(query ?? {})) {
    if (value != null) params.set(name, String(value));
  }
  return params.size ? resolved + "?" + params : resolved;
}

async function execute<T>(path: string, method: string, options: Options) {
  const { body, signal, version, refresh } = options;
  try {
    const result = await request<T>(path, method, body, signal, version);
    refresh?.(false);
    return result;
  } catch (error) {
    if (error instanceof ApiError) {
      if (error.status === 401 && !options.anonymous)
        window.dispatchEvent(new Event("session-ended"));
      if (error.status === 409) refresh?.(true);
    }
    throw error;
  }
}

// EventSource and media elements consume a URL directly, without a JSON loader.
export function streamUrl<R extends StreamRead>(
  route: R,
  ...args: ArgumentsFor<Params<Routes[R]["get"]>>
) {
  return API_BASE + url(route, args[0] ?? {});
}

// The same resolved URL identifies a read in the cache and on the wire.
export function read<R extends JsonRead>(
  route: R,
  ...args: ArgumentsFor<ReadParams<Routes[R]["get"]>>
) {
  const path = url(route, args[0] ?? {});
  return {
    path,
    load: (signal?: AbortSignal) =>
      execute<Result<Routes[R]["get"]>>(path, "GET", { ...args[0], signal }),
  };
}

export function write<M extends Method, R extends RouteFor<M>>(
  method: M,
  route: R,
  options: Params<Routes[R][M]> &
    Body<Routes[R][M]> &
    Version<Routes[R][M]> &
    Pick<Options, "signal" | "refresh" | "anonymous">,
) {
  return execute<Result<Routes[R][M]>>(
    url(route, options),
    method.toUpperCase(),
    options,
  );
}

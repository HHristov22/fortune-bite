import type { QueryClient } from "@tanstack/react-query";
import type { paths } from "../../api/generated/types";
import { client } from "./client";
import { ApiError, request } from "./http";

type Routes = {
  [
    Path in keyof paths as Path extends `/api/v1${infer Route}` ? Route : never
  ]: paths[Path];
};
type Method = "post" | "patch" | "put" | "delete";
type RouteFor<M extends Method | "get"> = {
  [R in keyof Routes]: Routes[R][M] extends { responses: unknown } ? R : never;
}[keyof Routes];

type Json<T> = T extends { content: { "application/json": infer Data } }
  ? Data
  : void;
type Result<Operation> = Operation extends { responses: infer Responses }
  ? Json<Responses[Extract<keyof Responses, 200 | 201 | 202 | 204>]>
  : never;
type Body<Operation> = Operation extends { requestBody: infer Request }
  ? { body: Json<Request> }
  : { body?: never };
type Params<Operation> = Operation extends { parameters: infer P }
  ? Pick<P, Extract<keyof P, "path" | "query">>
  : never;

export type Refresh = (cache: QueryClient, conflict: boolean) => void;

type Options = {
  path?: Record<string, string>;
  query?: Record<string, unknown>;
  body?: unknown;
  signal?: AbortSignal;
  version?: number;
  refresh?: Refresh;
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
    refresh?.(client, false);
    return result;
  } catch (error) {
    if (error instanceof ApiError) {
      if (
        error.status === 401 &&
        !["/me", "/auth/login", "/auth/recover"].includes(path)
      )
        window.dispatchEvent(new Event("session-ended"));
      if (error.status === 409) refresh?.(client, true);
    }
    throw error;
  }
}

// The same resolved URL identifies a read in the cache and on the wire.
export function read<R extends RouteFor<"get">>(
  route: R,
  ...args: {} extends Params<Routes[R]["get"]>
    ? [Params<Routes[R]["get"]>?]
    : [Params<Routes[R]["get"]>]
) {
  const path = url(route, args[0] ?? {});
  return {
    path,
    load: (signal?: AbortSignal) =>
      execute<Result<Routes[R]["get"]>>(path, "GET", { signal }),
  };
}

export function write<M extends Method, R extends RouteFor<M>>(
  method: M,
  route: R,
  options: Params<Routes[R][M]> &
    Body<Routes[R][M]> &
    Pick<Options, "signal" | "version" | "refresh">,
) {
  return execute<Result<Routes[R][M]>>(
    url(route, options),
    method.toUpperCase(),
    options,
  );
}

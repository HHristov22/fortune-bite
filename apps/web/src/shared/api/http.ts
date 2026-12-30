import type { components } from "../../api/generated/types";

type ErrorPayload = components["schemas"]["ErrorResponse"];

export const API_BASE = "/api/v1";

export class ApiError extends Error {
  constructor(
    public status: number,
    message: string,
    public code?: string,
    public requestId?: string,
    public version?: number,
  ) {
    super(message);
  }
}
export function csrfCookie(cookies: string) {
  return (
    cookies
      .split(";")
      .map((c) => c.trim())
      .find((c) => /^(__Host-)?csrf=/.test(c))
      ?.split("=")[1] ?? ""
  );
}
export async function request<T = void>(
  path: string,
  method = "GET",
  body?: unknown,
  signal?: AbortSignal,
  version?: number,
): Promise<T> {
  const headers = new Headers({ Accept: "application/json" });
  if (body !== undefined) headers.set("Content-Type", "application/json");
  if (method !== "GET")
    headers.set("X-CSRF-Token", csrfCookie(document.cookie));
  if (version !== undefined) headers.set("If-Match", String(version));
  let res: Response;
  try {
    res = await fetch(API_BASE + path, {
      method,
      headers,
      body: JSON.stringify(body),
      signal,
      cache: "no-store",
    });
  } catch {
    throw new ApiError(
      0,
      "Няма връзка със сървъра. Провери интернет връзката си.",
    );
  }
  if (!res.ok) {
    const payload: ErrorPayload | null = await res.json().catch(() => null);
    const error = payload?.error;
    throw new ApiError(
      res.status,
      typeof error?.message === "string"
        ? error.message
        : "Заявката не успя. Опитай отново.",
      error?.code,
      error?.request_id ?? res.headers?.get("X-Request-ID") ?? undefined,
      error?.version ?? undefined,
    );
  }
  try {
    const result = res.status === 204 ? undefined : await res.json();
    return result;
  } catch {
    // The server may have committed the write before the response was cut off.
    throw new ApiError(0, "Не получихме целия отговор. Провери връзката си.");
  }
}

import { read, write } from "../../shared/api/endpoints";
import type { Refresh } from "../changes";

export const myDraws = (e: string) => read("/events/{e}/me", { path: { e } });

export function drawFortune(e: string, request_id: string, refresh: Refresh) {
  return write("post", "/events/{e}/draw", {
    path: { e },
    body: { request_id },
    refresh: refresh({ kind: "draw", event: e }),
  });
}

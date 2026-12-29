import { read, write } from "../../shared/api/endpoints";
import { refreshEvent } from "../../shared/api/refresh";

export const myDraws = (e: string) => read("/events/{e}/me", { path: { e } });

export function drawFortune(e: string, request_id: string) {
  return write("post", "/events/{e}/draw", {
    path: { e },
    body: { request_id },
    refresh: refreshEvent(e, "draw"),
  });
}

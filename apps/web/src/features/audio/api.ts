import { read, write } from "../../shared/api/endpoints";
import { refreshEvent } from "../../shared/api/refresh";

export const voices = read("/voices");
export const preparation = (e: string) =>
  read("/events/{e}/preparation", { path: { e } });

// Preparation already polls the queue. Waking it must not trigger more reads.
export function processAudio(e: string) {
  return write("post", "/events/{e}/process", { path: { e } });
}

export function retryRecording(e: string, f: string) {
  return write("post", "/events/{e}/fortunes/{f}/retry", {
    path: { e, f },
    body: {},
    refresh: refreshEvent(e, "contents"),
  });
}

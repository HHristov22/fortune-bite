import { day } from "../../shared/api/client";
import { read, write } from "../../shared/api/endpoints";
import type { Refresh } from "../changes";

export const voices = { ...read("/voices"), freshFor: day, keepFor: day };
export const preparation = (e: string) =>
  read("/events/{e}/preparation", { path: { e } });

// Preparation already polls the queue. Waking it must not trigger more reads.
export function processAudio(e: string) {
  return write("post", "/events/{e}/process", { path: { e } });
}

export function retryRecording(e: string, f: string, refresh: Refresh) {
  return write("post", "/events/{e}/fortunes/{f}/retry", {
    path: { e, f },
    body: {},
    refresh: refresh({ kind: "contents", event: e }),
  });
}

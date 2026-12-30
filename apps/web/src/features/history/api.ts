import { read } from "../../shared/api/endpoints";

export const pageSize = 20;
export function historyPage(
  event: string | null,
  draw: string | null,
  before: string,
  signal: AbortSignal,
) {
  return read("/history", {
    query: {
      limit: pageSize,
      event: event || undefined,
      draw: draw || undefined,
      before: before || undefined,
    },
  }).load(signal);
}

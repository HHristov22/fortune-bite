import type { Query, QueryClient } from "@tanstack/react-query";

// Bound work to one follow-up per stale read, even during a burst of draws.
// Cancelling and restarting on every hint can starve a slow connection.
export function signalBatch(client: QueryClient) {
  const cache = client.getQueryCache();
  const dirty = new Set<Query>();
  let timer: ReturnType<typeof setTimeout> | undefined;
  function schedule() {
    if (timer !== undefined || !dirty.size) return;
    timer = setTimeout(() => {
      timer = undefined;
      const ready = new Set<Query>();
      for (const q of dirty) {
        if (q.state.fetchStatus === "fetching") continue;
        dirty.delete(q);
        ready.add(q);
      }
      if (ready.size)
        void client.invalidateQueries({ predicate: (q) => ready.has(q) });
    }, 100);
  }
  const unsubscribe = cache.subscribe((event) => {
    const q = event.query;
    if (!dirty.has(q)) return;
    // A GET started after this hint (e.g. by a mutation) already covers it.
    if (
      event.type === "removed" ||
      (event.type === "updated" && event.action.type === "fetch")
    )
      dirty.delete(q);
    else if (event.type === "updated" && q.state.fetchStatus === "idle")
      schedule();
  });
  return {
    queue(predicate: (query: Query) => boolean) {
      for (const query of cache.findAll({ predicate })) dirty.add(query);
      schedule();
    },
    close() {
      clearTimeout(timer);
      unsubscribe();
      dirty.clear();
    },
  };
}
